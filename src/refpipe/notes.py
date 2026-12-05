"""YAML front matter files: the shared `NOTES.md` in the store and `PROJECT.md` per project.

refpipe owns the CLI_FIELDS (derived from meta.toml); the agent owns everything else.
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

import yaml

from .store import atomic_write

CLI_FIELDS = ("type", "title", "authors", "year", "venue", "arxiv", "doi", "url")
AGENT_FIELDS = ("key", "summary", "tags", "consult_for", "written_by", "notes_for")
BLOCK_FIELDS = ("summary", "consult_for")
FLOW_FIELDS = ("authors", "tags")
SECTIONS = (
    "Cite as", "TL;DR", "Key contributions", "Method", "Results", "Assumptions & limitations",
    "Open questions", "References to follow up", "File map",
)
# meta.toml `type` -> NOTES.md `type`; anything else is a paper.
NOTE_TYPES = {"book": "book", "phdthesis": "thesis", "software": "software"}
# Lowercase forms of surname particles. A particle directly before the last name joins the surname,
# keeping its case: "Jonathan Van der Cruysse" -> "Van der Cruysse", "Fabrício Olivetti de França" -> "de França".
PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "di", "da", "dos", "das", "du", "la", "le", "ten", "ter"}
SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}
WIDTH = 92
FENCE = re.compile(r"^---[ \t]*\r?\n", re.M)


def read(path: Path) -> tuple[dict, str]:
    """Front matter dict and body (everything after the closing `---` line, byte for byte)."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}, text
    close = FENCE.search(text, 4)
    if not close:
        raise ValueError(f"{path}: front matter has no closing '---' line")
    try:
        front = yaml.safe_load(text[4:close.start()])
    except yaml.YAMLError as e:
        raise ValueError(f"{path}: invalid YAML front matter: {e}") from e
    if front is None:
        front = {}
    if not isinstance(front, dict):
        raise ValueError(f"{path}: front matter is not a mapping")
    return front, text[close.end():]


def dump(front: dict, body: str) -> str:
    order = [k for k in (*CLI_FIELDS, *AGENT_FIELDS) if k in front]
    order += [k for k in front if k not in order]
    return "---\n" + "".join(_field(k, front[k]) for k in order) + "---\n" + body


def _field(key: str, value) -> str:
    if key in BLOCK_FIELDS and isinstance(value, str):
        if block := _folded(key, value):
            return block
    if key in FLOW_FIELDS and isinstance(value, list):
        return f"{key}: " + yaml.safe_dump(value, allow_unicode=True, width=1 << 30, default_flow_style=True)
    return yaml.safe_dump({key: value}, allow_unicode=True, sort_keys=False, width=1 << 30,
                          default_flow_style=False)


def _folded(key: str, value: str) -> str | None:
    """`key: >` (or `>-`) with the text wrapped at WIDTH; None if a one-liner fits or folding would not round-trip."""
    text = value.removesuffix("\n")
    if "\n" not in text and len(key) + len(text) + 2 <= WIDTH:
        return None
    lines: list[str] = []
    for i, part in enumerate(re.split(r"(\n+)", text)):
        if i % 2:  # k newlines between paragraphs fold back from k blank lines
            lines += [""] * len(part)
        else:
            lines += textwrap.wrap(part, WIDTH - 2, break_long_words=False, break_on_hyphens=False) or [""]
    block = f"{key}: {'>' if value.endswith(chr(10)) else '>-'}\n" + "".join(
        f"  {line}\n" if line else "\n" for line in lines)
    return block if yaml.safe_load(block) == {key: value} else None


def surname(name: str) -> str:
    """Family name of a full name: "Last, First" -> Last; else the last token plus any particles before it
    (PARTICLES; never the first token) and without a Jr./III suffix. Compound surnames without a particle
    ("Claudio Sacerdoti Coen") come out as the last token only; the bib uses `name_forms` for those."""
    if "," in name:
        return name.split(",", 1)[0].strip()
    tokens = name.split()
    while len(tokens) > 1 and tokens[-1].lower() in SUFFIXES:
        tokens.pop()
    i = len(tokens) - 1
    while i > 1 and tokens[i - 1].lower() in PARTICLES:
        i -= 1
    return " ".join(tokens[i:])


def cli_fields(meta: dict) -> dict:
    """NOTES.md's refpipe-owned fields from meta.toml: year, venue and doi of the published version when known."""
    arxiv, vor = meta.get("arxiv", {}), meta.get("vor", {})
    ident = meta["id"]
    out = {
        "type": NOTE_TYPES.get(meta.get("type", ""), "paper"),
        "title": meta["title"],
        "authors": [surname(a) for a in meta["authors"]],
        "year": meta["year"],
    }
    if venue := meta.get("venue") or vor.get("venue") or arxiv.get("journal_ref"):
        out["venue"] = venue
    if ident.startswith("arxiv:"):
        out["arxiv"] = ident.removeprefix("arxiv:")
    if doi := meta.get("doi") or vor.get("doi") or arxiv.get("doi"):
        out["doi"] = doi
    if ident.startswith("arxiv:"):
        out["url"] = f"https://arxiv.org/abs/{out['arxiv']}"
    elif meta.get("url"):
        out["url"] = meta["url"]
    return out


def stub(meta: dict, notes_for: str | None) -> str:
    front = cli_fields(meta) | {"key": "", "summary": "TODO", "tags": [], "written_by": "", "notes_for": notes_for}
    body = f"\n# {meta['title']}\n" + "".join(f"\n## {s}\n" for s in SECTIONS)
    return dump(front, body)


def is_stub(front: dict) -> bool:
    summary = front.get("summary")
    return not summary or str(summary).strip() == "TODO" or not front.get("key")


def sync_fields(path: Path, meta: dict) -> bool:
    """Rewrite the CLI-owned fields from meta; the body and the agent's fields keep their values."""
    front, body = read(path)
    fields = cli_fields(meta)
    new = {k: v for k, v in front.items() if k not in CLI_FIELDS} | fields
    if new == front:
        return False
    atomic_write(path, dump(new, body))
    return True


def project_stub(consult_for: str = "TODO") -> str:
    return dump({"consult_for": consult_for, "tags": []}, "\n## When to consult\n")
