"""The per-machine store: configuration, layout, atomic writes and its private git repo."""

from __future__ import annotations

import contextlib
import fcntl
import os
import shutil
import subprocess
import tomllib
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .ids import Ref

DEFAULT_LAYERS = ("src", "html", "md")  # optional: "pdf", "alphaxiv"
MATERIALIZE_MODES = ("clone", "symlink", "hardlink", "copy")

# Tracked in the store's git: notes, metadata and provenance everywhere, plus entry-level PDFs (owner-supplied or
# from a landing page; SSRN and paywalls cannot be re-fetched) and shared attachments. Fetched layers stay ignored;
# `refpipe sync` restores them. Repo checkouts (`repos/<host>/<owner>/<repo>/<sha>/`) hold their own `.git`, so
# they are ignored as directories, never added as embedded repositories.
STORE_GITIGNORE = """\
*
!*/
!/.gitignore
!/config.toml
!/projects.toml
!/papers/*/*/NOTES.md
!/papers/*/*/meta.toml
!/papers/*/*/meta/*
!/papers/*/*/v*/SOURCE.md
!/papers/*/*/SOURCE.md
!/papers/*/*/paper.pdf
!/papers/*/*/extra/**
!/repos/*/*/*/NOTES.md
!/repos/*/*/*/meta.toml
/repos/*/*/*/*/
/locks/
"""


@dataclass
class Config:
    home: Path
    email: str | None = None
    materialize: str = "clone"
    layers: tuple[str, ...] = DEFAULT_LAYERS


def load_config(env: dict[str, str] | None = None) -> Config:
    env = os.environ if env is None else env
    home = Path(env.get("REFPIPE_HOME", "~/.refpipe")).expanduser()
    data = tomllib.loads((home / "config.toml").read_text()) if (home / "config.toml").is_file() else {}
    email = env.get("REFPIPE_EMAIL") or data.get("email") or _git_email()
    mode = data.get("materialize", "clone")
    if mode not in MATERIALIZE_MODES:
        raise ValueError(f"config.toml: materialize must be one of {MATERIALIZE_MODES}, got {mode!r}")
    return Config(home, email, mode, tuple(data.get("layers", DEFAULT_LAYERS)))


def _git_email() -> str | None:
    out = subprocess.run(["git", "config", "--global", "user.email"], capture_output=True, text=True, check=False)
    return out.stdout.strip() or None


@dataclass
class Store:
    home: Path

    def entry(self, ref: Ref) -> Path:
        return self.home / ref.entry_path()

    def layers(self, ref: Ref) -> Path:
        """Directory holding the fetched layers: `v<N>/` for arXiv, `<sha>/` (a checkout) for git, the entry
        itself for every other kind."""
        if ref.kind in ("arxiv", "git"):
            if ref.version is None:
                raise ValueError(f"{ref}: version not resolved")
            return self.entry(ref) / (f"v{ref.version}" if ref.kind == "arxiv" else str(ref.version))
        return self.entry(ref)

    def init(self) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        if not (self.home / ".git").exists():
            _git(self.home, "init", "-q")
        gitignore = self.home / ".gitignore"
        if not gitignore.exists() or gitignore.read_text() != STORE_GITIGNORE:  # refpipe owns this file
            gitignore.write_text(STORE_GITIGNORE)

    @contextlib.contextmanager
    def lock(self, name: str) -> Iterator[None]:
        """Exclusive across processes (fcntl), e.g. around git commits and projects.toml."""
        path = self.home / "locks" / f"{name}.lock"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            yield

    def commit(self, message: str) -> None:
        """One commit per command; nothing to commit is fine."""
        _git(self.home, "add", "-A")
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=self.home, check=False).returncode:
            _git(self.home, "commit", "-q", "-m", message)


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


@contextlib.contextmanager
def atomic_dir(dest: Path) -> Iterator[Path]:
    """Yield a sibling `.partial` directory; it replaces `dest` only if the block succeeds."""
    tmp = dest.with_name(f".{dest.name}.{uuid.uuid4().hex[:8]}.partial")
    tmp.mkdir(parents=True)
    try:
        yield tmp
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    if dest.exists():
        shutil.rmtree(dest)
    tmp.rename(dest)


def atomic_write(path: Path, data: bytes | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.partial")
    tmp.write_bytes(data.encode() if isinstance(data, str) else data)
    tmp.replace(path)
