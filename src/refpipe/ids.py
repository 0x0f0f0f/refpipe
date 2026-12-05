"""Canonical ids: every user input resolves to one `Ref` before anything touches the store."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from urllib.parse import quote

NEW_ARXIV = r"\d{4}\.\d{4,5}"
OLD_ARXIV = r"[a-z][a-z\-]*(?:\.[A-Z]{2})?/\d{7}"
ARXIV_RE = re.compile(rf"^(?P<id>{NEW_ARXIV}|{OLD_ARXIV})(?:v(?P<v>\d+))?$")
# abs/pdf/html/e-print on arxiv.org and export.arxiv.org, ar5iv, alphaXiv abs/overview pages.
ARXIV_URL_RE = re.compile(
    r"^https?://(?:www\.|export\.)?(?:arxiv\.org|ar5iv\.labs\.arxiv\.org|ar5iv\.org|alphaxiv\.org)"
    r"/(?:abs|pdf|html|e-print|overview)/(?P<rest>.+?)(?:\.pdf|\.md)?/?(?:[?#].*)?$"
)
DOI_RE = re.compile(r"^(?:doi:|https?://(?:dx\.)?doi\.org/)?(?P<doi>10\.\d{4,9}/\S+)$", re.IGNORECASE)
ARXIV_DOI_RE = re.compile(r"^10\.48550/arxiv\.(?P<id>.+)$", re.IGNORECASE)
SSRN_DOI_RE = re.compile(r"^10\.2139/ssrn\.(?P<n>\d+)$", re.IGNORECASE)
SSRN_URL_RE = re.compile(r"^https?://(?:papers\.)?ssrn\.com/.*?(?:abstract_id=|abstract=)(?P<n>\d+)", re.IGNORECASE)
GIT_HOSTS = ("github.com", "gitlab.com", "codeberg.org", "bitbucket.org")
GIT_URL_RE = re.compile(
    rf"^https?://(?P<host>{'|'.join(map(re.escape, GIT_HOSTS))})/(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+?)"
    r"(?:\.git)?(?:/(?:-/)?tree/(?P<want>[^?#]+?))?/?(?:[?#].*)?$"
)
GIT_ID_RE = re.compile(r"^(?P<key>[\w.-]+\.[a-z]{2,}(?:/[\w.-]+){2,})(?:@(?P<at>\S+))?$")
GITHUB_SHORT_RE = re.compile(r"^(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)(?:@(?P<at>\S+))?$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
KINDS = ("arxiv", "doi", "ssrn", "url", "file", "git")


@dataclass(frozen=True)
class Ref:
    kind: str  # one of KINDS
    key: str  # arxiv: bare id; doi: lowercased DOI; ssrn: number; url: URL; file: sha256 hex; git: host/owner/repo
    version: int | str | None = None  # arxiv: int, None until resolved; git: 40-hex commit SHA
    want: str | None = field(default=None, compare=False)  # git: branch or tag asked for, resolved to `version`

    def __str__(self) -> str:
        if self.kind == "arxiv":
            return f"arxiv:{self.key}" + (f"v{self.version}" if self.version else "")
        if self.kind == "file":
            return f"file:sha256:{self.key}"
        if self.kind == "git":
            at = self.version or self.want
            return f"git:{self.key}" + (f"@{at}" if at else "")
        return f"{self.kind}:{self.key}"

    def at(self, version: int | str) -> Ref:
        return replace(self, version=version)

    @property
    def url(self) -> str:
        """Where the entry lives upstream (repo clone URL, landing page, DOI resolver, arXiv abstract)."""
        return {
            "arxiv": f"https://arxiv.org/abs/{self.key}",
            "doi": f"https://doi.org/{self.key}",
            "ssrn": f"https://papers.ssrn.com/sol3/papers.cfm?abstract_id={self.key}",
            "url": self.key,
            "git": f"https://{self.key}",
        }.get(self.kind, "")

    def entry_path(self) -> PurePosixPath:
        """Store-relative directory of the entry; the same for every version."""
        if self.kind == "arxiv":
            return PurePosixPath("papers", "arxiv", self.key.replace("/", "_"))
        if self.kind == "doi":
            return PurePosixPath("papers", "doi", quote(self.key, safe=""))
        if self.kind == "ssrn":
            return PurePosixPath("papers", "ssrn", self.key)
        if self.kind == "url":
            return PurePosixPath("papers", "url", hashlib.sha256(self.key.encode()).hexdigest())
        if self.kind == "git":
            return PurePosixPath("repos", self.key)
        return PurePosixPath("papers", "file", f"sha256-{self.key}")


def parse(text: str) -> Ref:
    """Resolve an id, URL, `owner/repo@ref` or local file path to a Ref. Raises ValueError for anything else."""
    s = text.strip()
    if s.startswith("file:sha256:") and SHA256_RE.match(s[12:]):
        return Ref("file", s[12:])
    if "://" not in s and not s.startswith(("git:", "doi:", "ssrn:", "url:", "arxiv:")) \
            and (path := Path(s).expanduser()).is_file():
        return Ref("file", sha256_file(path))
    if s.startswith("url:"):
        return _url(s[4:])
    if s.startswith("ssrn:") and s[5:].isdigit():
        return Ref("ssrn", s[5:])
    if s.startswith("git:"):
        if not (m := GIT_ID_RE.match(s[4:])):
            raise ValueError(f"git ids look like git:github.com/owner/repo[@ref]: {text!r}")
        return _git(m["key"], m["at"])
    s = s.removeprefix("arxiv:").removeprefix("arXiv:")
    if m := ARXIV_URL_RE.match(s):
        s = m["rest"]
    if m := ARXIV_RE.match(s):
        return Ref("arxiv", m["id"], int(m["v"]) if m["v"] else None)
    if m := DOI_RE.match(s):
        return _doi(m["doi"])
    if m := SSRN_URL_RE.match(s):
        return Ref("ssrn", m["n"])
    if m := GIT_URL_RE.match(s):
        return _git(f"{m['host']}/{m['owner']}/{m['repo']}", m["want"])
    if m := GITHUB_SHORT_RE.match(s):
        return _git(f"github.com/{m['owner']}/{m['repo']}", m["at"])
    if s.startswith(("http://", "https://")):
        return _url(s)
    raise ValueError(f"not an arXiv id, DOI, SSRN id, URL, git repo or existing file: {text!r}")


def _doi(doi: str) -> Ref:
    doi = doi.rstrip(".,;").lower()
    if m := ARXIV_DOI_RE.match(doi):
        return parse(m["id"])
    if m := SSRN_DOI_RE.match(doi):
        return Ref("ssrn", m["n"])
    return Ref("doi", doi)


def _url(url: str) -> Ref:
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"url ids need an http(s) URL: {url!r}")
    return Ref("url", url.split("#", 1)[0])


def _git(key: str, at: str | None) -> Ref:
    key = key.removesuffix(".git")
    if at and SHA_RE.match(at):
        return Ref("git", key, at)
    return Ref("git", key, None, at or None)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
