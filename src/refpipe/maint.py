"""Maintenance: status, promote, audit, doctor, outdated, upgrade, diff, attach, gc, render.

Library functions only: they return data for the CLI to print or dump as JSON and never print. Callers hold the
project and store locks and commit the store.
"""

from __future__ import annotations

import difflib
import filecmp
import hashlib
import importlib.metadata
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import uuid
from dataclasses import replace
from pathlib import Path
from urllib.parse import unquote

from lxml import etree

from . import convert, net, notes
from .ids import ARXIV_RE, SHA_RE, Ref, parse
from .index import KEY_RE
from .project import (
    MANIFEST,
    REPOS,
    Entry,
    Project,
    in_store,
    read_ledger,
    registry,
    write_ledger,
)
from .store import Config, Store, atomic_write

REPO_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_BATCH = 100
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
SYMLINK_AGENTS = ("Claude Code, Codex, Gemini CLI and omp skip symlinked files when they search a folder; only Cursor "
                  "follows them. Agents then find references only through INDEX.md links or `rg -L`; prefer "
                  "materialize = \"clone\"")
RENDER_DPI = "110"


class PromoteConflict(ValueError):
    """Both the project copy and the store copy of a shared NOTES.md changed since materialization."""

    def __init__(self, diff_text: str):
        self.diff = diff_text
        super().__init__("the store's NOTES.md also changed since this project materialized it; merge by hand "
                         "(diff store -> project below), then `refpipe sync`\n" + diff_text)


# --- status / promote / audit ---


def status(project: Project, store: Store) -> list[dict]:
    """What needs attention: items {slug, what, detail}; `what` in missing, edited, stub, todo, newer, symlink,
    unmanaged."""
    items: list[dict] = []

    def item(slug: str, what: str, detail: str) -> None:
        items.append({"slug": slug, "what": what, "detail": detail})

    ledger = read_ledger(project)
    entries = project.entries()
    for e in entries:
        if not in_store(store, e):
            item(e.slug, "missing", f"{e.ref} is not in the store; run `refpipe sync`")
            continue
        key, here, shared = _notes_paths(project, store, e)
        if _edited(here, shared, ledger.get(key)):
            item(e.slug, "edited", f"{key} differs from the store; `refpipe promote {e.slug}` or discard the edit")
        try:
            if not shared.exists():
                item(e.slug, "stub", f"no shared notes at {shared}")
            elif notes.is_stub(notes.read(shared)[0]):
                item(e.slug, "stub", "shared NOTES.md is a stub (summary or key missing)")
        except ValueError as err:
            item(e.slug, "stub", str(err))
        if _consult_todo(project.refs / e.project_notes):
            item(e.slug, "todo", f"{e.project_notes}: consult_for is TODO")
        if e.ref.kind == "arxiv" and (latest := _latest_known(store, e.ref)) > e.ref.version:
            item(e.slug, "newer", f"pinned v{e.ref.version}, arXiv lists v{latest}; `refpipe upgrade {e.slug}`")
    if project.doc.get("refpipe", {}).get("materialize") == "symlink":
        item("", "symlink", "materialize = \"symlink\": " + SYMLINK_AGENTS)
    used = {e.rel for e in entries}
    for group in sorted(p for p in project.refs.iterdir() if p.is_dir() and not p.name.startswith(".")):
        for d in sorted(p for p in group.iterdir() if p.is_dir() and not p.name.startswith(".")):
            rel = d.relative_to(project.refs)
            owned = (group / f"{d.name}.md").exists() if group.name == REPOS else (d / "PROJECT.md").exists()
            if rel not in used and not owned:
                item(d.name, "unmanaged", f"references/{rel.as_posix()}/ is not in {MANIFEST}")
    return items


def promote(project: Project, store: Store, slug: str) -> str:
    """Write the project's edited shared NOTES.md back to the store (three-way: ledger hash, project, store)."""
    e = project.entry(slug)
    key, here, shared = _notes_paths(project, store, e)
    if here.is_symlink():
        return f"{key} is a symlink into the store; edits already land there"
    if not here.is_file():
        raise ValueError(f"references/{key} does not exist; run `refpipe sync` first")
    ours = here.read_bytes()
    theirs = shared.read_bytes() if shared.exists() else b""
    if ours == theirs:
        return f"{key}: the store already has this version; nothing to promote"
    ledger = read_ledger(project)
    if not (base := ledger.get(key)):
        raise ValueError(f"references/{key}: no hash recorded at materialization; run `refpipe sync` first")
    if _sha(theirs) != base:
        raise PromoteConflict("".join(difflib.unified_diff(
            theirs.decode(errors="replace").splitlines(keepends=True), ours.decode(errors="replace").splitlines(
                keepends=True), f"store/{e.ref.entry_path()}/NOTES.md", f"references/{key}")))
    atomic_write(shared, ours)
    ledger[key] = _sha(ours)
    write_ledger(project, ledger)
    return f"promoted references/{key} to {shared}"


def audit(project: Project, store: Store) -> list[str]:
    """Problems that block a clean reference set; empty when all is well."""
    problems: list[str] = []
    entries = project.entries()
    for e in entries:
        where = f"{e.rel.as_posix()}"
        stored = in_store(store, e)
        if not stored:
            problems.append(f"{where}: {e.ref} is not in the store; run `refpipe sync`")
        shared = store.entry(e.ref) / "NOTES.md"
        if not shared.exists():
            if stored:
                problems.append(f"{where}: no shared NOTES.md in the store")
        else:
            try:
                front = notes.read(shared)[0]
            except ValueError as err:
                problems.append(f"{where}: {err}")
            else:
                problems += [f"{where}: {p}" for p in _notes_problems(e, front)]
        if stored and (p := _layer_problem(store, e)):
            problems.append(f"{where}: {p}")
        project_notes = project.refs / e.project_notes
        if not project_notes.exists():
            problems.append(f"{e.project_notes}: missing; run `refpipe sync`")
        else:
            try:
                if _consult_todo(project_notes):
                    problems.append(f"{e.project_notes}: consult_for is TODO")
            except ValueError as err:
                problems.append(str(err))
        problems += [f"{where}: leftover {p} in the store" for p in _partials(store.entry(e.ref))]
    problems += _key_clashes(store, entries)
    index = project.refs / "INDEX.md"
    if not index.exists():
        if entries:
            problems.append("references/INDEX.md is missing; run `refpipe index`")
    else:
        for target in LINK_RE.findall(index.read_text()):
            if SCHEME_RE.match(target) or target.startswith("#"):
                continue
            path = unquote(target.split("#", 1)[0])
            if path and not (project.refs / path).exists():
                problems.append(f"references/INDEX.md: broken link {target}")
    return problems


def _key_clashes(store: Store, entries: list[Entry]) -> list[str]:
    """Citation keys that two store entries share, when one of them is in this project. Keys belong to the store,
    so a clash with a paper another project uses still breaks a merged bibliography."""
    by_key: dict[str, list[Path]] = {}
    for path in sorted([*store.home.glob("papers/*/*/NOTES.md"), *store.home.glob("repos/*/*/*/NOTES.md")]):
        try:
            key = notes.read(path)[0].get("key")
        except ValueError:
            continue  # reported for this project's entries; other projects audit their own
        if key:
            by_key.setdefault(str(key), []).append(path.parent)
    mine = {store.entry(e.ref) for e in entries}
    return [f"citation key {key!r} is used by {len(dirs)} store entries: " + ", ".join(_store_id(d) for d in dirs)
            for key, dirs in by_key.items() if len(dirs) > 1 and mine & set(dirs)]


def _store_id(entry: Path) -> str:
    """An entry's id from its meta.toml, else its store path."""
    meta = entry / "meta.toml"
    if meta.exists() and (ident := tomllib.loads(meta.read_text()).get("id")):
        return str(ident)
    return entry.as_posix()


def _notes_problems(e: Entry, front: dict) -> list[str]:
    out = []
    if notes.is_stub(front):
        out.append("shared NOTES.md is a stub (summary TODO or key missing)")
    required = ("key", "summary") if e.is_repo else ("key", "summary", "title", "authors", "year")
    if missing := [k for k in required if not front.get(k)]:
        out.append(f"NOTES.md lacks {', '.join(missing)}")
    key = front.get("key")
    if key and not (REPO_KEY_RE if e.is_repo else KEY_RE).match(str(key)):
        form = "lowercase letters, digits, '.', '_', '-'" if e.is_repo else "<surname>-<year>-<word>, lowercase"
        out.append(f"NOTES.md key {key!r} is not {form}")
    arxiv = front.get("arxiv")
    if e.ref.kind == "arxiv":
        m = ARXIV_RE.match(str(arxiv or ""))
        if not m or m["id"] != e.ref.key:
            out.append(f"NOTES.md arxiv {arxiv!r} does not match the manifest id {e.ref}")
    elif arxiv:
        out.append(f"NOTES.md names arXiv {arxiv} but the manifest id is {e.ref}")
    return out


def _layer_problem(store: Store, e: Entry) -> str | None:
    d = store.layers(e.ref)
    if e.ref.kind == "arxiv" and not ((d / "src").is_dir() or (d / "paper.md").exists()):
        return f"{e.ref}: neither src/ nor paper.md in the store; run `refpipe sync`"
    if e.ref.kind == "file" and not (d / "paper.md").exists():
        return f"{e.ref}: no paper.md in the store"
    return None


def _notes_paths(project: Project, store: Store, e: Entry) -> tuple[str, Path, Path]:
    """(ledger key, materialized path, store path) of an entry's shared notes. A repo whose upstream tree has its
    own root NOTES.md gets the shared notes as NOTES.refpipe.md."""
    name = "NOTES.md"
    if e.is_repo and (store.layers(e.ref) / "NOTES.md").exists():
        name = "NOTES.refpipe.md"
    key = (e.rel / name).as_posix()
    return key, project.refs / key, store.entry(e.ref) / "NOTES.md"


def _edited(here: Path, shared: Path, base: str | None) -> bool:
    if not base or here.is_symlink() or not here.is_file():
        return False
    return _sha(here.read_bytes()) not in (base, _sha(shared.read_bytes()) if shared.exists() else "")


def _consult_todo(path: Path) -> bool:
    """True when project notes are missing or `consult_for` is empty or TODO. Raises ValueError on bad YAML."""
    if not path.exists():
        return True
    consult = notes.read(path)[0].get("consult_for")
    return not consult or str(consult).strip() == "TODO"


def _latest_known(store: Store, ref: Ref) -> int:
    """Newest arXiv version listed in meta.toml (as of the last metadata fetch)."""
    path = store.entry(ref) / "meta.toml"
    versions = tomllib.loads(path.read_text()).get("arxiv", {}).get("versions", []) if path.exists() else []
    return max((v["v"] for v in versions), default=0)


def _partials(root: Path) -> list[Path]:
    """`*.partial` files and dirs under root, without descending into repo checkouts or `.git`."""
    found = []
    for d, dirs, files in os.walk(root):
        found += [Path(d, n) for n in (*dirs, *files) if n.endswith(".partial")]
        dirs[:] = [n for n in dirs if not (n.endswith(".partial") or n == ".git" or SHA_RE.match(n))]
    return sorted(found)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- doctor ---


def doctor(cfg: Config, store: Store, project: Project | None = None) -> list[tuple[str, str]]:
    """Environment checks: (level, message), level in ok | warn | error."""
    out: list[tuple[str, str]] = []
    git = shutil.which("git")
    out.append(("ok", f"git: {git}") if git else ("error", "git is not on PATH; the store and repos need it"))
    try:
        have = importlib.metadata.version("xberg")
    except importlib.metadata.PackageNotFoundError:
        have = None
    out.append(("ok", f"xberg {have}") if have == convert.XBERG_VERSION else
               ("error", f"xberg {have or 'not installed'}; refpipe needs exactly {convert.XBERG_VERSION}"))
    out.append(("ok", "pdftoppm found") if shutil.which("pdftoppm") else
               ("warn", "pdftoppm not found (poppler); `refpipe render` needs it"))
    out.append(("ok", f"email: {cfg.email}") if cfg.email else
               ("warn", "no email configured (REFPIPE_EMAIL, config.toml `email` or git user.email); Crossref, "
                        + "DataCite and OpenAlex lookups need it"))
    if project is not None:
        mode = project.mode(cfg)
        if os.stat(store.home).st_dev != os.stat(project.root).st_dev:
            if mode == "hardlink":
                out.append(("error", f"store {store.home} and project {project.root} are on different filesystems: "
                                     + "hardlinks cannot cross them; choose materialize = \"clone\" or \"copy\""))
            else:
                out.append(("warn", f"store {store.home} and project {project.root} are on different filesystems: "
                                    + "clone falls back to full copies"))
        else:
            out.append(("ok", "store and project share a filesystem"))
        if mode == "symlink":
            out.append(("warn", "materialize = \"symlink\": " + SYMLINK_AGENTS))
    partials = _partials(store.home)
    out.append(("warn", f"{len(partials)} leftover .partial path(s) in the store (an interrupted write; safe to "
                        "delete when no refpipe runs): " + ", ".join(str(p) for p in partials))
               if partials else ("ok", "no leftover .partial in the store"))
    if git:
        res = subprocess.run(["git", "status", "--porcelain"], cwd=store.home, capture_output=True, text=True,
                             check=False)
        if res.returncode:
            out.append(("error", f"store {store.home} is not a git repository: {res.stderr.strip()}"))
        elif changed := res.stdout.splitlines():
            out.append(("warn", f"store has {len(changed)} uncommitted change(s): "
                                + ", ".join(line[3:] for line in changed)))
        else:
            out.append(("ok", "store git is clean"))
    return out


# --- outdated / upgrade / diff ---


def outdated(project: Project, store: Store, *, email: str | None) -> list[dict]:
    """Entries with a newer upstream: {slug, id, pinned, latest}. Asks arXiv (batched) and the git remotes."""
    from . import fetch

    out = []
    arxiv = [e for e in project.entries() if e.ref.kind == "arxiv"]
    latest: dict[str, int] = {}
    for i in range(0, len(arxiv), ARXIV_BATCH):
        ids = [e.ref.key for e in arxiv[i:i + ARXIV_BATCH]]
        url = f"https://export.arxiv.org/api/query?id_list={','.join(ids)}&max_results={len(ids)}"
        resp = net.get(url, "arxiv", email=email)
        if resp.status_code != 200:
            raise fetch.FetchError(f"{url}: HTTP {resp.status_code}")
        try:
            feed = etree.fromstring(resp.content, fetch.XML)
        except etree.XMLSyntaxError as err:
            raise fetch.FetchError(f"{url}: unreadable API response: {err}") from err
        for entry in feed.iter(f"{ATOM}entry"):
            m = ARXIV_RE.match((entry.findtext(f"{ATOM}id") or "").strip().split("/abs/", 1)[-1])
            if m and m["v"]:
                latest[m["id"]] = int(m["v"])
        if missing := [k for k in ids if k not in latest]:
            raise fetch.FetchError(f"{url}: no entry for {', '.join(missing)}")
    for e in arxiv:
        if latest[e.ref.key] > e.ref.version:
            out.append({"slug": e.slug, "id": f"arxiv:{e.ref.key}", "pinned": f"v{e.ref.version}",
                        "latest": f"v{latest[e.ref.key]}"})
    repo_entries = [e for e in project.entries() if e.is_repo]
    if repo_entries:
        from . import repos

        for e in repo_entries:
            if (sha := repos.latest_sha(e.ref)) != e.ref.version:
                out.append({"slug": e.slug, "id": f"git:{e.ref.key}" + (f"@{e.ref.want}" if e.ref.want else ""),
                            "pinned": e.ref.version, "latest": sha})
    return out


def upgrade(project: Project, store: Store, cfg: Config, slug: str, to: str | None = None) -> Ref:
    """Fetch a newer version (or `to`) and re-pin `slug` in the manifest; the caller saves, materializes and
    commits. Old versions stay in the store."""
    e = project.entry(slug)
    if e.ref.kind == "arxiv":
        from . import fetch

        ref = replace(e.ref, version=_arxiv_version(to) if to else None)
        new = fetch.fetch_arxiv(store, ref, layers=project.layers(cfg), email=cfg.email)
        project.add(slug, new, e.group)
        return new
    if e.is_repo:
        from . import repos

        want = to or e.ref.want
        new = repos.fetch_git(store, replace(e.ref, version=None, want=want), paths=e.paths)
        if not new.want and want:
            new = replace(new, want=want)
        license = repos.repo_meta(store, new).get("license")
        project.add(slug, new, license=license, paths=e.paths, note=e.note or None)
        return new
    raise ValueError(f"{slug}: {e.ref.kind} entries have no versions to upgrade")


def diff(store: Store, ref: Ref, a: str, b: str, *, email: str | None = None) -> str:
    """`git diff --stat` then the patch between two arXiv versions' src/ or two repo commits."""
    if ref.kind == "arxiv":
        from . import fetch

        dirs = []
        for v in (_arxiv_version(a), _arxiv_version(b)):
            r = ref.at(v)
            if not (store.layers(r) / "src").is_dir():
                fetch.fetch_arxiv(store, r, layers=("src",), email=email)
            if not (store.layers(r) / "src").is_dir():
                raise ValueError(f"{r}: arXiv has no LaTeX source for this version (PDF-only)")
            dirs.append(f"v{v}/src")
        return _git_diff(store.entry(ref), *dirs)
    if ref.kind == "git":
        from . import repos

        checkouts = []
        for want in (a, b):
            r = replace(ref, version=want, want=None) if SHA_RE.match(want) else None
            if r is None or not store.layers(r).is_dir():
                r = repos.fetch_git(store, replace(ref, version=None, want=want), paths=())
            checkouts.append(store.layers(r))
        with tempfile.TemporaryDirectory(prefix="refpipe-diff-") as tmp:
            names = []
            for c in checkouts:
                names.append(c.name[:12])
                shutil.copytree(c, Path(tmp, names[-1]), symlinks=True, ignore=shutil.ignore_patterns(".git"),
                                copy_function=_link_or_copy)
            if names[0] == names[1]:
                return ""
            return _git_diff(Path(tmp), *names)
    raise ValueError(f"{ref}: only arXiv versions and repo commits can be diffed")


def _arxiv_version(text: str) -> int:
    v = text.strip().removeprefix("v")
    if not v.isdigit() or int(v) < 1:
        raise ValueError(f"arXiv version {text!r}: use vN or N, e.g. v2")
    return int(v)


def _git_diff(cwd: Path, a: str, b: str) -> str:
    res = subprocess.run(["git", "diff", "--no-index", "--no-color", "--no-ext-diff", "--stat", "-p", a, b],
                         cwd=cwd, capture_output=True, check=False)
    if res.returncode not in (0, 1):
        raise ValueError(f"git diff {a} {b}: {res.stderr.decode(errors='replace').strip()}")
    return res.stdout.decode(errors="replace")


def _link_or_copy(src: str, dest: str) -> None:
    try:
        os.link(src, dest)
    except OSError:
        shutil.copy2(src, dest)


# --- attach / gc / render ---


def attach(project: Project, store: Store, slug: str, file: Path, *, shared: bool) -> Path:
    """Copy `file` into the store entry's extra/ (shared; materialized as <entry>/extra/<name>) or into the
    project's entry dir (project-owned). Returns the destination; refuses to overwrite a different file."""
    e = project.entry(slug)
    if not file.is_file():
        raise ValueError(f"{file}: not a file")
    if shared:
        if e.is_repo:
            raise ValueError(f"{slug}: repos take no shared attachments; attach without --shared")
        if not in_store(store, e):
            raise ValueError(f"{slug}: {e.ref} is not in the store; run `refpipe sync` first")
        dest = store.entry(e.ref) / "extra" / file.name
    else:
        dest = project.refs / e.rel / file.name
        if (e.rel / file.name).as_posix() in read_ledger(project):
            raise ValueError(f"references/{e.rel / file.name} is managed by refpipe; rename the file")
    if dest.exists() or dest.is_symlink():
        if dest.is_file() and filecmp.cmp(file, dest, shallow=False):
            return dest
        raise ValueError(f"{dest} exists with other content; rename the file or remove the old one")
    atomic_write(dest, file.read_bytes())
    return dest


GC_KEEP = ("SOURCE.md", ".fetch.json")  # provenance and the per-version state stay; fetched layers go


def gc(store: Store, *, yes: bool) -> dict:
    """Fetched layers no registered project pins: {delete, bytes, missing_projects}. Deletes only when `yes`.
    Notes, metadata, provenance, entry-level PDFs and attachments are never candidates."""
    used_ids: set[str] = set()
    missing = []
    for root, slugs in registry(store).items():
        used_ids.update(slugs.values())
        if not (Path(root) / MANIFEST).is_file():
            missing.append(root)
            continue
        used_ids.update(str(e.ref) for e in Project(Path(root)).entries())  # newer than the registry, if anything
    used = {store.layers(r) for r in map(parse, used_ids) if r.kind in ("arxiv", "git") and r.version}
    delete: list[Path] = []
    for entry in sorted((store.home / "papers" / "arxiv").glob("*")):
        for v in sorted(entry.glob("v*")):
            if re.fullmatch(r"v\d+", v.name) and v.is_dir() and v not in used:
                delete += sorted(p for p in v.iterdir() if p.name not in GC_KEEP and not p.name.endswith(".partial"))
    for sha in sorted((store.home / "repos").glob("*/*/*/*")):
        if SHA_RE.match(sha.name) and sha.is_dir() and sha not in used:
            delete.append(sha)
    delete += sorted(p for pattern in ("papers/*/*/renders", "papers/*/*/v*/renders")
                     for p in store.home.glob(pattern) if p.is_dir())
    size = sum(_size(p) for p in delete)
    if yes:
        for p in delete:
            shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
    return {"delete": [str(p) for p in delete], "bytes": size, "missing_projects": missing}


def _size(p: Path) -> int:
    if p.is_symlink() or not p.is_dir():
        return p.lstat().st_size
    return sum(f.lstat().st_size for f in p.rglob("*") if f.is_symlink() or f.is_file())


def render(store: Store, ref: Ref, page: int, *, email: str | None = None) -> Path:
    """PNG of one PDF page (`pdftoppm -r 110`), cached in `<layers>/renders/p<page>.png`."""
    if ref.kind == "git":
        raise ValueError(f"{ref}: repos have no PDF to render")
    if page < 1:
        raise ValueError(f"page {page}: pages count from 1")
    if not (pdftoppm := shutil.which("pdftoppm")):
        raise ValueError("pdftoppm not found; install poppler (`brew install poppler`, `apt install poppler-utils`)")
    d = store.layers(ref)
    out = d / "renders" / f"p{page}.png"
    if out.exists():
        return out
    pdf = d / "paper.pdf"
    if ref.kind == "arxiv" and not pdf.exists():
        from . import fetch

        fetch.fetch_arxiv(store, ref, layers=("pdf",), email=email)
    if not pdf.exists():
        raise ValueError(f"{ref}: no paper.pdf in the store to render")
    out.parent.mkdir(parents=True, exist_ok=True)
    prefix = out.with_name(f".{out.stem}.{uuid.uuid4().hex[:8]}.partial")
    tmp = prefix.with_name(prefix.name + ".png")
    try:
        res = subprocess.run([pdftoppm, "-r", RENDER_DPI, "-png", "-f", str(page), "-l", str(page), "-singlefile",
                              str(pdf), str(prefix)], capture_output=True, text=True, check=False)
        if res.returncode or not tmp.exists():
            raise ValueError(f"pdftoppm page {page} of {pdf}: {res.stderr.strip() or f'exit {res.returncode}'}")
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    return out
