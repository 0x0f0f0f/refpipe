"""`refpipe search` over notes and metadata across the store, `refpipe tags`, and the duplicate-title check."""

from __future__ import annotations

import difflib
import re
import tomllib
import unicodedata
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

from . import notes
from .ids import parse
from .project import MANIFEST, Project, registry
from .store import Store

WEIGHTS = {"title": 5, "key": 4, "tags": 4, "summary": 3, "consult_for": 2, "body": 1}
TAG_RATIO = 0.88


@dataclass
class _Doc:
    """One store entry with everything search looks at."""
    path: Path  # entry directory
    id: str
    title: str
    year: int | None
    key: str
    fields: dict[str, list[str]] = field(default_factory=lambda: {f: [] for f in WEIGHTS})
    projects: dict[str, str] = field(default_factory=dict)  # project root -> slug


def search(store: Store, query: str, *, here: Project | None = None, limit: int = 30) -> list[dict]:
    """Entries whose metadata or notes match every query term (case- and accent-insensitive), best first.

    Fields score title 5, key/tags 4, summary 3, consult_for 2, body 1 for each term they contain; ties go to
    the newer entry. Project notes (`consult_for`, project tags) come from every registered project still on disk.
    """
    terms = [_fold(t) for t in query.split()]
    if not terms:
        raise ValueError("empty search query")
    docs = {d.path: d for d in _docs(store)}
    here_paths = set()
    roots = list(registry(store))
    if here is not None and str(here.root) not in roots:
        roots.append(str(here.root))
    for root in roots:
        if not (Path(root) / MANIFEST).is_file():  # project moved or deleted
            continue
        project = here if here is not None and str(here.root) == root else Project(Path(root))
        for e in project.entries():
            path = store.entry(e.ref)
            if project is here:
                here_paths.add(path)
            if (doc := docs.get(path)) is None:
                continue
            doc.projects[root] = e.slug
            if (notes_path := project.refs / e.project_notes).is_file():
                front, _ = notes.read(notes_path)
                doc.fields["consult_for"].append(str(front.get("consult_for") or ""))
                doc.fields["tags"] += _tags(front)
    hits = []
    for doc in docs.values():
        folded = {f: _fold(" \n".join(texts)) for f, texts in doc.fields.items()}
        score, where = 0, []
        for term in terms:
            matched = [f for f, text in folded.items() if term in text]
            if not matched:
                break
            score += sum(WEIGHTS[f] for f in matched)
            where += [f for f in matched if f not in where]
        else:
            hits.append({"id": doc.id, "key": doc.key, "title": doc.title, "year": doc.year, "score": score,
                         "where": [f for f in WEIGHTS if f in where], "projects": doc.projects,
                         "here": doc.path in here_paths})
    hits.sort(key=lambda h: (-h["score"], -(h["year"] or 0), h["title"].casefold()))
    return hits[:limit]


def similar_titles(store: Store, title: str, *, exclude_key: tuple[str, str] | None = None,
                   threshold: float = 0.8) -> list[tuple[str, str, float]]:
    """Stored papers whose title is close to `title`: (id, title, difflib ratio), closest first."""
    want = _title_key(title)
    out = []
    for meta_path in sorted(store.home.glob("papers/*/*/meta.toml")):
        meta = tomllib.loads(meta_path.read_text())
        if "id" not in meta or not meta.get("title"):
            continue
        ref = parse(meta["id"])
        if exclude_key is not None and (ref.kind, ref.key) == tuple(exclude_key):
            continue
        ratio = difflib.SequenceMatcher(None, want, _title_key(meta["title"])).ratio()
        if ratio >= threshold:
            out.append((meta["id"], meta["title"], round(ratio, 3)))
    return sorted(out, key=lambda t: -t[2])


def tags(store: Store, project: Project | None = None) -> dict[str, int]:
    """Tag -> number of entries carrying it: NOTES.md topic tags across the store, or only the project's entries
    plus their PROJECT.md tags when a project is given."""
    counts: dict[str, int] = {}
    if project is None:
        groups = [[p.parent / "NOTES.md"] for p in _meta_paths(store)]
    else:
        groups = [[store.entry(e.ref) / "NOTES.md", project.refs / e.project_notes] for e in project.entries()]
    for paths in groups:
        entry_tags = [t for p in paths if p.is_file() for t in _tags(notes.read(p)[0])]
        for tag in dict.fromkeys(entry_tags):
            counts[tag] = counts.get(tag, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def tag_audit(counts: dict[str, int]) -> list[tuple[str, str, str]]:
    """Near-duplicate tag pairs (a, b, reason): equal once normalized, or difflib ratio >= 0.88."""
    out = []
    for a, b in combinations(sorted(counts), 2):
        if _tag_key(a) == _tag_key(b):
            out.append((a, b, "same after ignoring case, '-', '_', spaces and a plural 's'"))
        elif (ratio := difflib.SequenceMatcher(None, a.casefold(), b.casefold()).ratio()) >= TAG_RATIO:
            out.append((a, b, f"similar spelling (ratio {ratio:.2f})"))
    return out


def _meta_paths(store: Store) -> list[Path]:
    return sorted([*store.home.glob("papers/*/*/meta.toml"), *store.home.glob("repos/*/*/*/meta.toml")])


def _docs(store: Store) -> list[_Doc]:
    out = []
    for meta_path in _meta_paths(store):
        meta = tomllib.loads(meta_path.read_text())
        entry = meta_path.parent
        front, body = notes.read(entry / "NOTES.md") if (entry / "NOTES.md").is_file() else ({}, "")
        title = str(meta.get("title") or front.get("title") or meta.get("name") or entry.name)
        year = meta.get("year") or front.get("year")
        if year is None:  # repos: the newest pinned commit's year
            dates = [s["date"] for s in meta.get("shas", {}).values() if s.get("date")]
            year = max(dates)[:4] if dates else None
        key = str(front.get("key") or "")
        doc = _Doc(entry, str(meta.get("id", "")), title, int(year) if year else None, key)
        doc.fields["title"].append(title)
        doc.fields["key"] += [key, doc.id, *map(str, front.get("authors") or meta.get("authors") or [])]
        doc.fields["tags"] += _tags(front)
        doc.fields["summary"].append(str(front.get("summary") or ""))
        doc.fields["body"].append(body)
        out.append(doc)
    return out


def _tags(front: dict) -> list[str]:
    tags = front.get("tags") or []
    return [str(t) for t in (tags if isinstance(tags, list) else [tags]) if str(t).strip()]


def _fold(text: str) -> str:
    """Casefolded, without accents: "Fabrício" and "fabricio" match."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _title_key(title: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", _fold(title)).split())


def _tag_key(tag: str) -> str:
    return re.sub(r"[-_\s]", "", tag.casefold()).removesuffix("s")
