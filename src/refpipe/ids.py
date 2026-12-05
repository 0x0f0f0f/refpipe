"""Canonical ids: every user input resolves to one `Ref` before anything touches the store."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

NEW_ARXIV = r"\d{4}\.\d{4,5}"
OLD_ARXIV = r"[a-z][a-z\-]*(?:\.[A-Z]{2})?/\d{7}"
ARXIV_RE = re.compile(rf"^(?P<id>{NEW_ARXIV}|{OLD_ARXIV})(?:v(?P<v>\d+))?$")
# abs/pdf/html/e-print on arxiv.org and export.arxiv.org, ar5iv, alphaXiv abs/overview pages.
ARXIV_URL_RE = re.compile(
    r"^https?://(?:www\.|export\.)?(?:arxiv\.org|ar5iv\.labs\.arxiv\.org|ar5iv\.org|alphaxiv\.org)"
    r"/(?:abs|pdf|html|e-print|overview)/(?P<rest>.+?)(?:\.pdf|\.md)?/?(?:[?#].*)?$"
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Ref:
    kind: str  # "arxiv" | "file"
    key: str  # arxiv: bare id ("2602.11917", "cs/0701001"); file: sha256 hex
    version: int | None = None  # arxiv only; None until resolved against the arXiv API

    def __str__(self) -> str:
        if self.kind == "arxiv":
            return f"arxiv:{self.key}" + (f"v{self.version}" if self.version else "")
        return f"file:sha256:{self.key}"

    def at(self, version: int) -> Ref:
        return replace(self, version=version)

    def entry_path(self) -> PurePosixPath:
        """Store-relative directory of the entry; the same for every version."""
        if self.kind == "arxiv":
            return PurePosixPath("papers", "arxiv", self.key.replace("/", "_"))
        return PurePosixPath("papers", "file", f"sha256-{self.key}")


def parse(text: str) -> Ref:
    """Resolve an id, URL or local file path to a Ref. Raises ValueError for anything else."""
    s = text.strip()
    if s.startswith("file:sha256:") and SHA256_RE.match(s[12:]):
        return Ref("file", s[12:])
    if (path := Path(s).expanduser()).is_file():
        return Ref("file", sha256_file(path))
    s = s.removeprefix("arxiv:").removeprefix("arXiv:")
    if m := ARXIV_URL_RE.match(s):
        s = m["rest"]
    if m := ARXIV_RE.match(s):
        return Ref("arxiv", m["id"], int(m["v"]) if m["v"] else None)
    raise ValueError(f"not an arXiv id or URL, a file:sha256 id, or an existing file: {text!r}")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
