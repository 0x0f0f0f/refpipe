"""`refpipe` command line. Every command takes `--json` (machine-readable result on stdout; warnings go to stderr)."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from dataclasses import replace
from pathlib import Path

import click
import httpx

from . import maint, notes, published, repos, search
from .bibimport import inputs_from_bib, parse_bib
from .convert import ConvertError
from .fetch import FetchError, add_file, fetch_arxiv
from .ids import Ref, parse
from .index import BibError, Row, render_bib, render_index
from .project import (
    Entry,
    Project,
    in_store,
    install_hook,
    known_slug,
    materialize,
    register,
)
from .store import MATERIALIZE_MODES, Config, Store, atomic_write, load_config

FAILURES = (ValueError, OSError, FetchError, ConvertError, httpx.HTTPError)
LARGE_PDF = 20 * 1024 * 1024  # owner PDFs are tracked in the store's git; above this, ask first
_STATE = {"json": False}


def _json_flag(f):
    def set_json(ctx, param, value):
        if value:
            _STATE["json"] = True
    return click.option("--json", is_flag=True, expose_value=False, is_eager=True, callback=set_json,
                        help="Machine-readable output.")(f)


def _emit(data, lines: list[str]) -> None:
    if _STATE["json"]:
        click.echo(json.dumps(data, indent=1, default=str))
    else:
        for line in lines:
            click.echo(line)


def _warn(msg: str) -> None:
    click.echo(msg, err=True)


@click.group()
@click.version_option(package_name="refpipe")
@_json_flag
def main() -> None:
    """Fetch papers and repos once per machine; give each project real files under references/."""


def _setup() -> tuple[Config, Store]:
    cfg = load_config()
    store = Store(cfg.home)
    store.init()
    return cfg, store


def _project() -> Project:
    return Project.find(Path.cwd())


# --- init, add, rm, sync -----------------------------------------------------------------------------------------


@main.command()
@click.option("--mode", type=click.Choice(MATERIALIZE_MODES), help="How files reach references/ (default: config).")
@click.option("--hook", is_flag=True, help="Add `refpipe index --check` to the git pre-commit hook.")
@_json_flag
def init(mode: str | None, hook: bool) -> None:
    """Create references/refpipe.toml and the .gitignore and AGENTS.md blocks here."""
    cfg, store = _setup()
    project = Project.init(Path.cwd(), mode or cfg.materialize)
    hook_path = None
    if hook:
        try:
            hook_path = install_hook(project.root)
        except subprocess.CalledProcessError as exc:
            raise click.ClickException(f"--hook needs a git repository at {project.root}") from exc
    with store.lock("git"):
        register(store, project)
        store.commit(f"init {project.root}")
    _emit({"root": str(project.root), "mode": project.mode(cfg), "hook": str(hook_path) if hook_path else None},
          [f"initialized {project.refs} (materialize = {project.mode(cfg)})"]
          + ([f"pre-commit hook: {hook_path}"] if hook_path else []))


@main.command()
@click.argument("inputs", nargs=-1)
@click.option("--as", "slug", help="Name under references/<group>/ (papers) or references/repos/ (one input only).")
@click.option("--group", help="references/<group>/ for papers (default: papers).")
@click.option("--meta", "meta_kv", multiple=True, metavar="KEY=VALUE",
              help="Metadata for a PDF or landing page: title, authors (';'-separated), year, type, venue, doi, url, "
                   "isbn, publisher. Overrides fetched values.")
@click.option("--pdf", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="The paper's PDF, for DOI/SSRN/URL entries that cannot be downloaded (one input only).")
@click.option("--paths", help="Repos: comma-separated paths for a sparse checkout.")
@click.option("--allow-large", is_flag=True, help=f"Accept PDFs over {LARGE_PDF // 2**20} MB into the store's git.")
@click.option("--batch", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="File of lines '<input> <slug> [group]'; fetched one after another.")
@click.option("--status-json", type=click.Path(dir_okay=False, path_type=Path),
              help="Write per-input status here after each input (for orchestrators).")
@click.option("--from-bib", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Add every entry of a BibTeX file that names an arXiv id, DOI, SSRN id or URL.")
@_json_flag
def add(inputs: tuple[str, ...], slug: str | None, group: str | None, meta_kv: tuple[str, ...], pdf: Path | None,
        paths: str | None, allow_large: bool, batch: Path | None, status_json: Path | None,
        from_bib: Path | None) -> None:
    """Fetch papers or repos into the store and add them to this project."""
    cfg, store = _setup()
    project = _project()
    jobs = [(i, slug, group) for i in inputs]
    if batch:
        for line in batch.read_text().splitlines():
            if (parts := line.split("#", 1)[0].split()):
                jobs.append((parts[0], parts[1] if len(parts) > 1 else None, parts[2] if len(parts) > 2 else group))
    unresolved: list[tuple[str, str]] = []
    if from_bib:
        found, unresolved = inputs_from_bib(parse_bib(from_bib.read_text()))
        jobs += [(text, name, group) for text, name in found]
        for key, reason in unresolved:
            _warn(f"bib {key}: {reason}")
    if not jobs:
        raise click.UsageError("nothing to add")
    if (slug or pdf) and len(jobs) > 1:
        raise click.UsageError("--as and --pdf name one input")
    manual = _manual(meta_kv)
    status: dict[str, dict] = {}
    added: list[str] = []
    for text, want_slug, want_group in jobs:
        try:
            if _is_free_text(text):
                cands = published.arxiv_title_candidates(text, email=cfg.email)
                status[text] = {"status": "candidates", "candidates": cands}
                _emit(cands, [f"no id given; arXiv candidates for {text!r}:"]
                      + [f"  arxiv:{c['id']}v{c.get('version', '')}  {c.get('year', '')}  {c['title']}" for c in cands]
                      + ["re-run with the id you mean"])
                continue
            ref = _ingest(cfg, store, project, text, manual, pdf, _paths(paths), allow_large)
            name = want_slug or known_slug(store, ref) or (ref.key.rsplit("/", 1)[-1] if ref.kind == "git" else None)
            if not name:
                raise ValueError(f"{ref}: no slug; pass --as SLUG (or a slug column in --batch)")
            license = repos.repo_meta(store, ref).get("license") if ref.kind == "git" else None
            with project.locked():
                project.add(name, ref, want_group, license=license, paths=_paths(paths), note=None)
                project.save()
                # visible to note writers now, not only after the whole batch
                for problem in materialize(project, store, project.mode(cfg), project.layers(cfg), only=name):
                    _warn(f"warning {problem}")
            for other, title, ratio in _similar(store, ref):
                _warn(f"warning {name}: {other} has a similar title ({ratio:.2f}): {title}")
            status[text] = {"status": "ok", "ref": str(ref), "slug": name}
            added.append(name)
            if not _STATE["json"]:
                click.echo(f"added {ref} as {name}")
        except FAILURES as exc:
            status[text] = {"status": "error", "error": str(exc)}
            _warn(f"error {text}: {exc}")
        if status_json:
            atomic_write(status_json, json.dumps(status, indent=1, default=str))
    if added:
        _finish(cfg, store, project, f"add {', '.join(added)}")
    if _STATE["json"]:
        _emit({"inputs": status, "unresolved_bib": unresolved}, [])
    if len(added) < len(jobs) or unresolved:
        sys.exit(1)


def _is_free_text(text: str) -> bool:
    if Path(text).expanduser().exists():
        return False
    try:
        parse(text)
        return False
    except ValueError:
        return " " in text.strip()


def _paths(paths: str | None) -> tuple[str, ...]:
    return tuple(p.strip() for p in paths.split(",") if p.strip()) if paths else ()


def _ingest(cfg: Config, store: Store, project: Project, text: str, manual: dict, pdf: Path | None,
            paths: tuple[str, ...], allow_large: bool) -> Ref:
    """Resolve, fetch into the store, and make sure the shared NOTES.md exists (a stub if new)."""
    ref = parse(text)
    pinned = {(e.ref.kind, e.ref.key): e.ref for e in project.entries()}
    if ref.version is None and not ref.want and (ref.kind, ref.key) in pinned:
        ref = pinned[(ref.kind, ref.key)]
    for big in (pdf, Path(text).expanduser() if ref.kind == "file" else None):
        if big and big.is_file() and big.stat().st_size > LARGE_PDF and not allow_large:
            raise ValueError(f"{big}: {big.stat().st_size // 2**20} MB; PDFs go into the store's git, "
                             "pass --allow-large to accept")
    with _entry_lock(store, ref):
        if ref.kind == "arxiv":
            ref = fetch_arxiv(store, ref, layers=project.layers(cfg), email=cfg.email)
        elif ref.kind == "git":
            ref = repos.fetch_git(store, ref, paths=paths)
        elif ref.kind in ("doi", "ssrn"):
            ref = published.fetch_doi(store, ref, email=cfg.email, pdf=pdf, manual=manual or None)
        elif ref.kind == "url":
            ref = published.fetch_url(store, ref, email=cfg.email, pdf=pdf, manual=manual or None)
        elif not store.entry(ref).exists() or manual:
            path = Path(text).expanduser()
            if not path.is_file():
                raise FileNotFoundError(f"{ref} is not in the store; add it from its PDF path")
            ref = add_file(store, path, manual)
        _ensure_notes(store, ref)
    return ref


def _ensure_notes(store: Store, ref: Ref) -> None:
    notes_md = store.entry(ref) / "NOTES.md"
    if notes_md.exists():
        return
    if ref.kind == "git":
        meta = repos.repo_meta(store, ref)
        front = {"type": "repo", "title": meta["name"], "url": meta["url"], "key": "", "authors": [],
                 "summary": "TODO", "tags": [], "written_by": "", "notes_for": str(ref.version)[:12]}
        body = "\n".join(f"## {s}\n" for s in ("Entry points", "What it implements", "How to read it", "Pitfalls"))
        atomic_write(notes_md, notes.dump(front, "\n" + body))
    else:
        atomic_write(notes_md, notes.stub(_meta(store, ref), f"v{ref.version}" if ref.version else None))


def _entry_lock(store: Store, ref: Ref):
    """One process at a time per entry, so a paper is never fetched twice at once."""
    return store.lock("entry-" + ref.entry_path().as_posix().replace("/", "_"))


def _similar(store: Store, ref: Ref) -> list[tuple[str, str, float]]:
    if ref.kind == "git":
        return []
    title = _meta(store, ref).get("title") or ""
    return search.similar_titles(store, title, exclude_key=(ref.kind, ref.key)) if title else []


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
    if ref.kind == "git":
        return repos.repo_meta(store, ref)
    return tomllib.loads((store.entry(ref) / "meta.toml").read_text())


@main.command()
@click.argument("slug")
@_json_flag
def rm(slug: str) -> None:
    """Drop an entry from this project (the store keeps it; project notes stay)."""
    cfg, store = _setup()
    project = _project()
    with project.locked():
        e = project.remove(slug)
        project.save()
    _finish(cfg, store, project, f"rm {slug}")
    _emit({"removed": slug, "id": str(e.ref)}, [f"removed {slug} ({e.ref}); {e.project_notes} kept"])


@main.command()
@click.option("--offline", is_flag=True, help="Use only what the store has.")
@click.option("--refresh", is_flag=True, help="Re-fetch metadata and re-derive paper.md for this project's entries.")
@_json_flag
def sync(offline: bool, refresh: bool) -> None:
    """Fetch what the manifest names and the store lacks, refresh NOTES.md metadata, materialize, index."""
    cfg, store = _setup()
    project = _project()
    failed = []
    for e in project.entries():
        try:
            with _entry_lock(store, e.ref):
                if refresh and not offline:
                    _forget(store, e.ref)
                ref = e.ref if offline else _fetch_again(cfg, store, project, e)
            if e.ref.version is None and ref.version is not None:  # pin the version just resolved
                with project.locked():
                    project.add(e.slug, replace(ref, want=e.ref.want), None if e.is_repo else e.group)
                    project.save()
                e.ref = ref
            if not in_store(store, e):
                raise FileNotFoundError(f"{e.slug}: {e.ref} is not in the store")
            if not e.is_repo and (store.entry(e.ref) / "NOTES.md").exists():
                notes.sync_fields(store.entry(e.ref) / "NOTES.md", _meta(store, e.ref))
            _ensure_notes(store, e.ref)
        except FAILURES as exc:
            failed.append({"slug": e.slug, "error": str(exc)})
            _warn(f"error {e.slug}: {exc}")
    _finish(cfg, store, project, f"sync {project.root.name}")
    _emit({"errors": failed}, [] if failed else [f"synced {len(project.entries())} entries"])
    if failed:
        sys.exit(1)


def _fetch_again(cfg: Config, store: Store, project: Project, e: Entry) -> Ref:
    if e.ref.kind == "arxiv":
        return fetch_arxiv(store, e.ref, layers=project.layers(cfg), email=cfg.email)
    if e.ref.kind == "git":
        return repos.fetch_git(store, e.ref, paths=e.paths)
    if e.ref.kind in ("doi", "ssrn") and not (store.entry(e.ref) / "meta.toml").exists():
        return published.fetch_doi(store, e.ref, email=cfg.email)
    if e.ref.kind == "url" and not (store.entry(e.ref) / "meta.toml").exists():
        return published.fetch_url(store, e.ref, email=cfg.email)
    return e.ref


def _forget(store: Store, ref: Ref) -> None:
    """--refresh: drop fetched metadata and derived files so the next fetch rebuilds them (layers stay)."""
    entry = store.entry(ref)
    for name in ("metadata.atom", "oai-arxivraw.xml", "crossref.json", "datacite.json", "landing-meta.json"):
        (entry / "meta" / name).unlink(missing_ok=True)
    if ref.kind == "arxiv" and ref.version:
        for name in ("paper.md", ".fetch.json"):
            (store.layers(ref) / name).unlink(missing_ok=True)


def _finish(cfg: Config, store: Store, project: Project, message: str) -> None:
    """Materialize, register, regenerate INDEX.md (and the .bib when it is valid), commit the store."""
    with project.locked():
        for problem in materialize(project, store, project.mode(cfg), project.layers(cfg)):
            _warn(f"warning {problem}")
        index_md, bib, errors = _render(store, project)
        if index_md is not None:
            atomic_write(project.refs / "INDEX.md", index_md)
        if bib is not None:
            atomic_write(project.refs / "references.bib", bib)
    for err in errors:
        _warn(f"index: {err}")
    with store.lock("git"):
        register(store, project)
        store.commit(f"{message} ({project.root})")


def _render(store: Store, project: Project) -> tuple[str | None, str | None, list[str]]:
    """(INDEX.md, references.bib, problems). Neither file is produced while an entry is missing from the store,
    so an index never silently drops rows."""
    entries = project.entries()
    missing = [f"{e.rel}: {e.ref} is not in the store; run `refpipe sync`" for e in entries if not in_store(store, e)]
    if missing:
        return None, None, missing
    rows = []
    for e in entries:
        entry = store.entry(e.ref)
        project_md = project.refs / e.project_notes
        rows.append(Row(
            slug=e.slug, group=e.group, ref=str(e.ref), meta=_meta(store, e.ref),
            notes=notes.read(entry / "NOTES.md")[0] if (entry / "NOTES.md").exists() else {},
            project=notes.read(project_md)[0] if project_md.exists() else {},
            bib=e.bib, notes_path=(e.rel / "NOTES.md").as_posix(),
        ))
    index_md = render_index(rows)
    try:
        bib = render_bib(rows)
    except BibError as exc:
        return index_md, None, exc.problems
    return index_md, *_with_manual_bib(project, bib)


def _with_manual_bib(project: Project, bib: str) -> tuple[str | None, list[str]]:
    """Append `[refpipe] manual_bib` (works the project cites without keeping them as references) verbatim,
    refusing keys that collide with generated entries."""
    name = project.doc.get("refpipe", {}).get("manual_bib")
    if not name:
        return bib, []
    text = (project.refs / name).read_text()
    generated = {e["key"] for e in parse_bib(bib)}
    clashes = sorted({e["key"] for e in parse_bib(text)} & generated)
    if clashes:
        return None, [f"{name}: keys also generated from references: {', '.join(clashes)}"]
    return bib.rstrip("\n") + f"\n\n% --- {name}: hand-maintained entries, appended verbatim ---\n\n" + text, []


# --- inspection and maintenance --------------------------------------------------------------------------------


@main.command()
@_json_flag
def status() -> None:
    """What needs attention: missing entries, edited or stub notes, TODO consult_for, newer versions."""
    _, store = _setup()
    items = maint.status(_project(), store)
    _emit(items, [f"{i['slug'] or '(project)'}: {i['what']} {i.get('detail', '')}".rstrip() for i in items]
          or ["all clear"])


@main.command()
@click.argument("slug")
@_json_flag
def promote(slug: str) -> None:
    """Write a NOTES.md edited in this project back to the store (aborts with a diff if the store changed too)."""
    _, store = _setup()
    project = _project()
    try:
        with project.locked():
            msg = maint.promote(project, store, slug)
    except maint.PromoteConflict as exc:
        _warn(str(exc))
        sys.exit(1)
    with store.lock("git"):
        store.commit(f"promote {slug} ({project.root})")
    _emit({"slug": slug, "message": msg}, [msg])


@main.command()
@_json_flag
def audit() -> None:
    """Check notes, ids, layers and INDEX.md links; exit 1 on any problem."""
    _, store = _setup()
    problems = maint.audit(_project(), store)
    _emit(problems, problems or ["audit clean"])
    sys.exit(1 if problems else 0)


@main.command()
@_json_flag
def doctor() -> None:
    """Check the machine: git, xberg, pdftoppm, email, volumes, symlink mode, leftovers."""
    cfg, store = _setup()
    try:
        project = _project()
    except FileNotFoundError:
        project = None
    checks = maint.doctor(cfg, store, project)
    _emit([{"level": lvl, "message": m} for lvl, m in checks], [f"{lvl:5} {m}" for lvl, m in checks])
    sys.exit(1 if any(lvl == "error" for lvl, _ in checks) else 0)


@main.command()
@_json_flag
def outdated() -> None:
    """List newer arXiv versions and repos whose ref has moved."""
    cfg, store = _setup()
    rows = maint.outdated(_project(), store, email=cfg.email)
    _emit(rows, [f"{r['slug']}: {r['pinned']} -> {r['latest']}" for r in rows] or ["everything is current"])


@main.command()
@click.argument("slug")
@click.option("--to", help="arXiv version (v3) or git ref; default: latest / the pinned ref's head.")
@_json_flag
def upgrade(slug: str, to: str | None) -> None:
    """Re-pin an entry to a newer version or commit; the old one stays in the store."""
    cfg, store = _setup()
    project = _project()
    e = project.entry(slug)
    with _entry_lock(store, e.ref), project.locked():
        new = maint.upgrade(project, store, cfg, slug, to)
        project.save()
    _ensure_notes(store, new)
    _finish(cfg, store, project, f"upgrade {slug} to {new}")
    _emit({"slug": slug, "from": str(e.ref), "to": str(new)}, [f"{slug}: {e.ref} -> {new}"])


@main.command()
@click.argument("slug")
@click.argument("a")
@click.argument("b")
def diff(slug: str, a: str, b: str) -> None:
    """Diff two versions' LaTeX source (arXiv vN vM) or two commits of a repo."""
    cfg, store = _setup()
    click.echo(maint.diff(store, _project().entry(slug).ref, a, b, email=cfg.email))


@main.command()
@click.argument("slug")
@click.argument("file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--shared", is_flag=True, help="Keep it in the store with the paper (every project sees it).")
@_json_flag
def attach(slug: str, file: Path, shared: bool) -> None:
    """Keep an extra file (appendix, companion README) with an entry."""
    cfg, store = _setup()
    project = _project()
    dest = maint.attach(project, store, slug, file, shared=shared)
    if shared:
        _finish(cfg, store, project, f"attach {file.name} to {slug}")
    _emit({"slug": slug, "path": str(dest), "shared": shared}, [f"attached {dest}"])


@main.command()
@click.argument("slug")
@click.option("--page", type=int, required=True)
@_json_flag
def render(slug: str, page: int) -> None:
    """Render one PDF page to PNG (equations and tables that text extraction garbles)."""
    cfg, store = _setup()
    png = maint.render(store, _project().entry(slug).ref, page, email=cfg.email)
    _emit({"slug": slug, "page": page, "png": str(png)}, [str(png)])


@main.command()
@click.argument("name")
@_json_flag
def path(name: str) -> None:
    """Print the store directory of a slug or id, for `rg PATTERN $(refpipe path SLUG)`."""
    _, store = _setup()
    try:
        ref = _project().entry(name).ref
    except (FileNotFoundError, ValueError):
        ref = parse(name)
    if ref.kind == "arxiv" and ref.version is None:
        versions = sorted(int(p.name[1:]) for p in store.entry(ref).glob("v[0-9]*"))
        if not versions:
            raise click.ClickException(f"{ref} is not in the store")
        ref = ref.at(versions[-1])
    if ref.kind == "git" and ref.version is None:
        raise click.ClickException(f"{ref}: give the commit (git:<repo>@<sha>) or a slug of this project")
    _emit({"path": str(store.layers(ref))}, [str(store.layers(ref))])


@main.command()
@click.option("--check", is_flag=True, help="Exit 1 if INDEX.md or references.bib is stale or the bib is invalid.")
@_json_flag
def index(check: bool) -> None:
    """Write references/INDEX.md and references/references.bib from the manifest, store and notes."""
    _, store = _setup()
    project = _project()
    index_md, bib, errors = _render(store, project)
    for err in errors:
        _warn(f"index: {err}")
    stale = [p.name for p, text in ((project.refs / "INDEX.md", index_md), (project.refs / "references.bib", bib))
             if text is not None and (not p.exists() or p.read_text() != text)]
    if check:
        for name in stale:
            _warn(f"stale: references/{name}; run `refpipe index`")
        _emit({"stale": stale, "errors": errors}, [] if stale or errors else ["index current"])
        sys.exit(1 if stale or errors else 0)
    if index_md is not None:
        atomic_write(project.refs / "INDEX.md", index_md)
    if bib is not None:
        atomic_write(project.refs / "references.bib", bib)
    _emit({"written": stale, "errors": errors}, [f"wrote references/{n}" for n in stale])
    if errors:
        sys.exit(1)


@main.command("search")
@click.argument("query", nargs=-1, required=True)
@click.option("--here", is_flag=True, help="Only entries this project has.")
@_json_flag
def search_cmd(query: tuple[str, ...], here: bool) -> None:
    """Search notes, consult_for and metadata across the whole store."""
    _, store = _setup()
    try:
        project = _project()
    except FileNotFoundError:
        project = None
    hits = search.search(store, " ".join(query), here=project)
    if here:
        hits = [h for h in hits if h["here"]]
    _emit(hits, [f"{'*' if h['here'] else ' '} {h['id']}  {h.get('year', '')}  {h['title']}"
                 + (f"  [{', '.join(sorted(set(h['projects'].values())))}]" if h["projects"] else "")
                 for h in hits] or ["no match"])


@main.command()
@click.option("--audit", "do_audit", is_flag=True, help="Flag near-duplicate tags.")
@_json_flag
def tags(do_audit: bool) -> None:
    """List tags with counts (this project's when run inside one)."""
    _, store = _setup()
    try:
        project = _project()
    except FileNotFoundError:
        project = None
    counts = search.tags(store, project)
    if do_audit:
        pairs = search.tag_audit(counts)
        _emit([{"a": a, "b": b, "reason": r} for a, b, r in pairs], [f"{a} ~ {b}: {r}" for a, b, r in pairs]
              or ["no near-duplicates"])
        return
    _emit(counts, [f"{n:4} {t}" for t, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))])


@main.group()
def meta() -> None:
    """Metadata helpers."""


@meta.command()
@click.argument("slug")
@click.option("--dblp", is_flag=True, help="Also ask dblp (bot-checked; may refuse).")
@_json_flag
def suggest(slug: str, dblp: bool) -> None:
    """Print candidate DOIs for an entry from OpenAlex and Crossref; writes nothing."""
    cfg, store = _setup()
    e = _project().entry(slug)
    cands = published.suggest(_meta(store, e.ref), email=cfg.email, dblp=dblp)
    _emit(cands, [f"{c.get('score', 0):.2f}  {c.get('doi') or '-'}  {c.get('year', '')}  {c['title']}  "
                  f"({c['source']})" for c in cands] or ["no candidates"])


@main.command()
@click.option("--yes", is_flag=True, help="Delete; without it, only report.")
@_json_flag
def gc(yes: bool) -> None:
    """Delete fetched layers no registered project pins (notes, metadata and owner PDFs always stay)."""
    _, store = _setup()
    report = maint.gc(store, yes=yes)
    verb = "deleted" if yes else "would delete"
    _emit(report, [f"{verb} {len(report['delete'])} paths, {report['bytes'] / 2**20:.1f} MB"]
          + [f"missing project: {r}" for r in report["missing_projects"]])
