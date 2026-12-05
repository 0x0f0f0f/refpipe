"""`refpipe` command line: init, add, sync, path, index."""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

import click
import httpx

from . import notes
from .convert import ConvertError
from .fetch import FetchError, add_file, fetch_arxiv
from .ids import Ref, parse
from .index import BibError, Row, render_bib, render_index
from .project import Project, known_slug, materialize, register
from .store import MATERIALIZE_MODES, Config, Store, atomic_write, load_config

FAILURES = (ValueError, OSError, FetchError, ConvertError, httpx.HTTPError)
LARGE_PDF = 20 * 1024 * 1024  # owner PDFs are tracked in the store's git; above this, ask first


@click.group()
@click.version_option(package_name="refpipe")
def main() -> None:
    """Fetch papers once per machine and give each project real files under references/."""


def _setup() -> tuple[Config, Store]:
    cfg = load_config()
    store = Store(cfg.home)
    store.init()
    return cfg, store


@main.command()
@click.option("--mode", type=click.Choice(MATERIALIZE_MODES), help="How files reach references/ (default: config).")
def init(mode: str | None) -> None:
    """Create references/refpipe.toml and the .gitignore and AGENTS.md blocks here."""
    cfg, store = _setup()
    project = Project.init(Path.cwd(), mode or cfg.materialize)
    with store.lock("git"):
        register(store, project)
        store.commit(f"init {project.root}")
    click.echo(f"initialized {project.root / 'references'} (materialize = {project.mode(cfg)})")


@main.command()
@click.argument("inputs", nargs=-1)
@click.option("--as", "slug", help="Directory name under references/<group>/ (one input only).")
@click.option("--group", help="references/<group>/ (default: papers).")
@click.option("--meta", "meta_kv", multiple=True, metavar="KEY=VALUE",
              help="For a PDF: title, authors (';'-separated full names), year, type, venue, doi, url, isbn, publisher.")
@click.option("--batch", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="File of lines '<input> <slug> [group]'; fetched one after another.")
@click.option("--status-json", type=click.Path(dir_okay=False, path_type=Path),
              help="Write per-input status here after each input (for orchestrators).")
@click.option("--allow-large", is_flag=True, help=f"Accept owner PDFs over {LARGE_PDF // 2**20} MB into the store's git.")
def add(inputs: tuple[str, ...], slug: str | None, group: str | None, meta_kv: tuple[str, ...],
        batch: Path | None, status_json: Path | None, allow_large: bool) -> None:
    """Fetch papers into the store and add them to this project."""
    cfg, store = _setup()
    project = Project.find(Path.cwd())
    if slug and len(inputs) + bool(batch) > 1:
        raise click.UsageError("--as names one input")
    jobs = [(i, slug, group) for i in inputs]
    if batch:
        for line in batch.read_text().splitlines():
            if (parts := line.split("#", 1)[0].split()):
                jobs.append((parts[0], parts[1] if len(parts) > 1 else None, parts[2] if len(parts) > 2 else group))
    if not jobs:
        raise click.UsageError("nothing to add")
    status: dict[str, dict] = {}
    added: list[str] = []
    for text, want_slug, want_group in jobs:
        try:
            ref = _ingest(cfg, store, project, text, _manual(meta_kv), allow_large)
            name = want_slug or known_slug(store, ref)
            if not name:
                raise ValueError(f"{ref}: no slug; pass --as SLUG (or a slug column in --batch)")
            with project.locked():
                project.add(name, ref, want_group)
                project.save()
            status[text] = {"status": "ok", "ref": str(ref), "slug": name}
            added.append(name)
            click.echo(f"added {ref} as {name}")
        except FAILURES as exc:
            status[text] = {"status": "error", "error": str(exc)}
            click.echo(f"error {text}: {exc}", err=True)
        if status_json:
            atomic_write(status_json, json.dumps(status, indent=1))
    _finish(cfg, store, project, f"add {', '.join(added)}" if added else "add")
    if len(added) < len(jobs):
        sys.exit(1)


def _ingest(cfg: Config, store: Store, project: Project, text: str, manual: dict, allow_large: bool) -> Ref:
    """Resolve, fetch into the store, and make sure the shared NOTES.md exists (a stub if new)."""
    ref = parse(text)
    pinned = {(e.ref.kind, e.ref.key): e.ref for e in project.entries()}
    ref = pinned.get((ref.kind, ref.key), ref) if ref.version is None else ref
    with _entry_lock(store, ref):
        if ref.kind == "arxiv":
            ref = fetch_arxiv(store, ref, layers=project.layers(cfg), email=cfg.email)
        elif not store.entry(ref).exists() or manual:
            path = Path(text).expanduser()
            if not path.is_file():
                raise FileNotFoundError(f"{ref} is not in the store; add it from its PDF path")
            if path.stat().st_size > LARGE_PDF and not allow_large:
                raise ValueError(f"{path}: {path.stat().st_size // 2**20} MB; owner PDFs go into the store's git, "
                                 "pass --allow-large to accept")
            ref = add_file(store, path, manual)
        notes_md = store.entry(ref) / "NOTES.md"
        if not notes_md.exists():
            atomic_write(notes_md, notes.stub(_meta(store, ref), f"v{ref.version}" if ref.version else None))
    return ref


def _entry_lock(store: Store, ref: Ref):
    """One process at a time per entry, so a paper is never fetched twice at once."""
    return store.lock("entry-" + ref.entry_path().as_posix().replace("/", "_"))


def _manual(meta_kv: tuple[str, ...]) -> dict:
    out: dict = {}
    for kv in meta_kv:
        key, sep, value = kv.partition("=")
        if not sep:
            raise click.UsageError(f"--meta takes KEY=VALUE, got {kv!r}")
        out[key] = [a.strip() for a in value.split(";") if a.strip()] if key == "authors" else value
    if "year" in out:
        out["year"] = int(out["year"])
    return out


def _meta(store: Store, ref: Ref) -> dict:
    return tomllib.loads((store.entry(ref) / "meta.toml").read_text())


@main.command()
@click.option("--offline", is_flag=True, help="Use only what the store has.")
def sync(offline: bool) -> None:
    """Fetch what the manifest names and the store lacks, refresh NOTES.md metadata, materialize, index."""
    cfg, store = _setup()
    project = Project.find(Path.cwd())
    failed = 0
    for e in project.entries():
        try:
            if e.ref.kind == "arxiv" and not offline:
                with _entry_lock(store, e.ref):
                    ref = fetch_arxiv(store, e.ref, layers=project.layers(cfg), email=cfg.email)
                if e.ref.version is None:  # pin the version just resolved
                    with project.locked():
                        project.add(e.slug, ref, e.group)
                        project.save()
                    e.ref = ref
            if not (store.entry(e.ref) / "meta.toml").exists():
                raise FileNotFoundError(f"{e.slug}: {e.ref} is not in the store")
            notes_md = store.entry(e.ref) / "NOTES.md"
            if notes_md.exists():
                notes.sync_fields(notes_md, _meta(store, e.ref))
            else:
                atomic_write(notes_md, notes.stub(_meta(store, e.ref), f"v{e.ref.version}" if e.ref.version else None))
        except FAILURES as exc:
            failed += 1
            click.echo(f"error {e.slug}: {exc}", err=True)
    _finish(cfg, store, project, f"sync {project.root.name}")
    if failed:
        sys.exit(1)


def _finish(cfg: Config, store: Store, project: Project, message: str) -> None:
    """Materialize, register, regenerate INDEX.md (and the .bib when it is valid), commit the store."""
    with project.locked():
        for problem in materialize(project, store, project.mode(cfg), project.layers(cfg)):
            click.echo(f"warning {problem}", err=True)
        index_md, bib, errors = _render(store, project)
        if index_md is not None:
            atomic_write(project.refs / "INDEX.md", index_md)
        if bib is not None:
            atomic_write(project.refs / "references.bib", bib)
    for err in errors:
        click.echo(f"index: {err}", err=True)
    with store.lock("git"):
        register(store, project)
        store.commit(f"{message} ({project.root})")


def _render(store: Store, project: Project) -> tuple[str | None, str | None, list[str]]:
    """(INDEX.md, references.bib, problems). Neither file is produced while an entry is missing from the store,
    so an index never silently drops rows."""
    entries = project.entries()
    missing = [f"{e.rel}: {e.ref} is not in the store; run `refpipe sync`" for e in entries
               if not (store.entry(e.ref) / "meta.toml").exists()]
    if missing:
        return None, None, missing
    rows = []
    for e in entries:
        entry = store.entry(e.ref)
        project_md = project.refs / e.rel / "PROJECT.md"
        rows.append(Row(
            slug=e.slug, group=e.group, ref=str(e.ref), meta=_meta(store, e.ref),
            notes=notes.read(entry / "NOTES.md")[0] if (entry / "NOTES.md").exists() else {},
            project=notes.read(project_md)[0] if project_md.exists() else {},
            bib=e.bib, notes_path=(e.rel / "NOTES.md").as_posix(),
        ))
    index_md = render_index(rows)
    try:
        return index_md, render_bib(rows), []
    except BibError as exc:
        return index_md, None, exc.problems


@main.command()
@click.argument("name")
def path(name: str) -> None:
    """Print the store directory of a slug or id, for `rg PATTERN $(refpipe path SLUG)`."""
    _, store = _setup()
    try:
        ref = next(e.ref for e in Project.find(Path.cwd()).entries() if e.slug == name)
    except (FileNotFoundError, StopIteration):
        ref = parse(name)
    if ref.kind == "arxiv" and ref.version is None:
        versions = sorted(int(p.name[1:]) for p in store.entry(ref).glob("v[0-9]*"))
        if not versions:
            raise click.ClickException(f"{ref} is not in the store")
        ref = ref.at(versions[-1])
    click.echo(store.layers(ref))


@main.command()
@click.option("--check", is_flag=True, help="Exit 1 if INDEX.md or references.bib is stale or the bib is invalid.")
def index(check: bool) -> None:
    """Write references/INDEX.md and references/references.bib from the manifest, store and notes."""
    _, store = _setup()
    project = Project.find(Path.cwd())
    index_md, bib, errors = _render(store, project)
    for err in errors:
        click.echo(f"index: {err}", err=True)
    if check:
        stale = [p.name for p, text in ((project.refs / "INDEX.md", index_md), (project.refs / "references.bib", bib))
                 if text is not None and (not p.exists() or p.read_text() != text)]
        for name in stale:
            click.echo(f"stale: references/{name}; run `refpipe index`", err=True)
        sys.exit(1 if stale or errors else 0)
    if index_md is not None:
        atomic_write(project.refs / "INDEX.md", index_md)
    if bib is not None:
        atomic_write(project.refs / "references.bib", bib)
    if errors:
        sys.exit(1)
