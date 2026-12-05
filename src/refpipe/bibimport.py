"""`refpipe add --from-bib`: read a BibTeX file and map each entry to an input `add` understands."""

from __future__ import annotations

import re

from . import ids

NAME_RE = re.compile(r"[A-Za-z0-9_:.+/'!$&*<>?|-]+")  # entry types, keys, field and macro names
MONTHS = {m: m.capitalize() for m in
          ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")}
RESOLVED_KINDS = ("arxiv", "doi", "ssrn", "git")


def parse_bib(text: str) -> list[dict]:
    """Entries as `{"type", "key", "fields"}`, type and field names lowercased; `@string` macros expanded,
    `@comment` and `@preamble` skipped. Raises ValueError (with the line) on malformed input."""
    return _Parser(text).entries()


def inputs_from_bib(entries: list[dict]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(input, slug) for each entry that maps to an id, (key, reason) for each that does not.

    Tried in order: an arXiv `eprint`, then `doi`, then `url` (arXiv/DOI/SSRN/git URLs become their ids, any other
    http(s) URL a `url:` landing page)."""
    resolved, unresolved = [], []
    for e in entries:
        key, f = e["key"], e["fields"]
        slug = slugify(key)
        if not slug:
            unresolved.append((key, "the bib key gives no usable slug"))
            continue
        problems = []
        for name, value in (("eprint", f.get("eprint")), ("doi", f.get("doi")), ("url", f.get("url"))):
            if not value:
                continue
            try:
                found = _resolve(name, value.strip(), f)
            except ValueError as err:
                problems.append(f"{name}: {err}")
                continue
            if found:
                resolved.append((found, slug))
                break
        else:
            unresolved.append((key, "; ".join(problems) or "no arXiv eprint, doi or url"))
    return resolved, unresolved


def slugify(key: str) -> str:
    """Bib key -> slug: lowercased, runs of characters outside [a-z0-9._-] become one '-'."""
    return re.sub(r"[^a-z0-9._-]+", "-", key.lower()).strip("-._")


def _resolve(name: str, value: str, fields: dict) -> str | None:
    value = re.sub(r"\\([_%&#~$])", r"\1", value)  # LaTeX escapes in URLs and DOIs: a\_b -> a_b
    if name == "eprint":
        archive = (fields.get("archiveprefix") or fields.get("eprinttype") or "").strip().lower()
        bare = value.removeprefix("arXiv:").removeprefix("arxiv:")
        if archive != "arxiv" and not ids.ARXIV_RE.match(bare):
            return None  # an eprint from another archive (HAL, PubMed...): try doi and url
        ref = ids.parse(f"arxiv:{bare}")
        if ref.kind != "arxiv":
            raise ValueError(f"not an arXiv id: {value!r}")
        return str(ref)
    if name == "doi":
        ref = ids.parse(value if value.lower().startswith(("http", "doi:")) else f"doi:{value}")
        if ref.kind not in ("arxiv", "doi", "ssrn"):
            raise ValueError(f"not a DOI: {value!r}")
        return str(ref)
    if not value.startswith(("http://", "https://")):
        raise ValueError(f"not an http(s) URL: {value!r}")
    ref = ids.parse(value)
    return str(ref) if ref.kind in RESOLVED_KINDS else f"url:{ref.key}"


class _Parser:
    def __init__(self, text: str):
        self.s, self.i = text, 0
        self.macros = dict(MONTHS)

    def error(self, msg: str):
        line = self.s.count("\n", 0, self.i) + 1
        return ValueError(f"bib line {line}: {msg}")

    def entries(self) -> list[dict]:
        out = []
        while (at := self.s.find("@", self.i)) != -1:
            self.i = at + 1
            kind = self.name("entry type").lower()
            self.ws()
            if not self.peek() or self.peek() not in "{(":
                raise self.error(f"expected '{{' or '(' after @{kind}")
            close = "}" if self.peek() == "{" else ")"
            if kind == "comment":  # content ignored
                if close == "}":
                    self.balanced()
                elif (end := self.s.find(")", self.i)) == -1:
                    raise self.error("unterminated @comment(")
                else:
                    self.i = end + 1
                continue
            self.i += 1
            if kind == "preamble":
                self.value()
            elif kind == "string":
                self.ws()
                name = self.name("macro name").lower()
                self.expect("=")
                self.macros[name] = self.value()
            else:
                out.append(self.entry(kind, close))
                continue
            self.ws()
            self.expect(close)
        return out

    def entry(self, kind: str, close: str) -> dict:
        self.ws()
        start = self.i
        while self.i < len(self.s) and self.s[self.i] not in ",\n" + close:
            self.i += 1
        key = self.s[start:self.i].strip()
        fields = {}
        while True:
            self.ws()
            if self.peek() == ",":
                self.i += 1
                self.ws()
            if self.peek() == close:
                self.i += 1
                return {"type": kind, "key": key, "fields": fields}
            name = self.name("field name").lower()
            self.expect("=")
            fields[name] = self.value()

    def value(self) -> str:
        """Pieces joined with '#': {braced}, "quoted", numbers and macro names."""
        parts = []
        while True:
            self.ws()
            c = self.peek()
            if c == "{":
                start = self.i
                self.balanced()
                parts.append(self.s[start + 1:self.i - 1])
            elif c == '"':
                parts.append(self.quoted())
            else:
                word = self.name("value")
                parts.append(word if word.isdigit() else self.macros.get(word.lower(), word))
            self.ws()
            if self.peek() != "#":
                return " ".join("".join(parts).split())
            self.i += 1

    def balanced(self) -> None:
        """Skip a {...} group with nested braces; leaves self.i after the closing brace."""
        depth = 0
        start = self.i
        while self.i < len(self.s):
            c = self.s[self.i]
            self.i += 1
            if c == "\\":
                self.i += 1
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return
        self.i = start
        raise self.error("unbalanced '{'")

    def quoted(self) -> str:
        start, depth = self.i, 0
        self.i += 1
        while self.i < len(self.s):
            c = self.s[self.i]
            self.i += 1
            if c == "\\":
                self.i += 1
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            elif c == '"' and depth == 0:
                return self.s[start + 1:self.i - 1]
        self.i = start
        raise self.error("unterminated '\"'")

    def name(self, what: str) -> str:
        m = NAME_RE.match(self.s, self.i)
        if not m:
            raise self.error(f"expected {what}, got {self.s[self.i:self.i + 20]!r}")
        self.i = m.end()
        return m.group()

    def expect(self, c: str) -> None:
        self.ws()
        if self.peek() != c:
            raise self.error(f"expected {c!r}, got {self.s[self.i:self.i + 20]!r}")
        self.i += 1

    def peek(self) -> str:
        return self.s[self.i] if self.i < len(self.s) else ""

    def ws(self) -> None:
        while self.i < len(self.s) and self.s[self.i].isspace():
            self.i += 1
