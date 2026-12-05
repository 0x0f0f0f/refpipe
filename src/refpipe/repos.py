"""Code repositories as references: resolve a branch or tag to a SHA, check out exactly that SHA, detect its license.

Checkouts live at `<store>/repos/<host>/<owner>/<repo>/<sha>/` with a shallow `.git`. A fetch that does not end on
the requested SHA fails; there is no fallback to the default branch (opensrc's bug, `docs/prior-art/OpensrcStudy.md`).
Private repos go through the user's git credential helper; refpipe never handles tokens.
"""

from __future__ import annotations

import re
import subprocess
import tomllib
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import tomlkit

from .fetch import FetchError
from .ids import SHA_RE, Ref
from .store import Store, atomic_dir, atomic_write

LICENSE_PREFIXES = ("license", "licence", "copying", "unlicense")
NOASSERTION = "NOASSERTION"
SPDX_EXPR_RE = re.compile(r"^[A-Za-z0-9.+()-]+(?: (?:AND|OR|WITH) [A-Za-z0-9.+()-]+)*$")
# Distinctive phrase -> license family. License texts cite each other (GPL-3.0 names the AGPL, MPL-2.0 the GPLs),
# so the phrase that occurs first, normally the title, decides.
MARKERS = {
    "gnu affero general public license": "AGPL",
    "gnu lesser general public license": "LGPL",
    "gnu general public license": "GPL",
    "apache license": "Apache",
    "mozilla public license": "MPL",
    "eclipse public license": "EPL",
    "boost software license": "BSL-1.0",
    "free and unencumbered software released into the public domain": "Unlicense",
    "cc0 1.0 universal": "CC0-1.0",
    "permission is hereby granted, free of charge": "MIT",
    "redistribution and use in source and binary forms": "BSD",
    "distribute this software for any purpose with or without fee is hereby granted": "ISC",
    "must not be misrepresented": "Zlib",
}
GNU_IDS = {"AGPL-3.0", "LGPL-2.1", "LGPL-3.0", "GPL-2.0", "GPL-3.0"}
GNU_VERSION_RE = re.compile(r"version (\d(?:\.\d)?)(?:,| of the license)")


def resolve(ref: Ref, *, url: str | None = None) -> Ref:
    """Pin a git ref to a commit with `git ls-remote`; `want` keeps the branch or tag asked for (the default
    branch when none was given). Already pinned refs are returned unchanged."""
    _check(ref)
    if ref.version:
        return ref
    if ref.want and SHA_RE.match(ref.want):
        return ref.at(ref.want)
    sha, want = _ls_remote(ref, url)
    return replace(ref, version=sha, want=want)


def latest_sha(ref: Ref, *, url: str | None = None) -> str:
    """The commit `ref.want` (or the remote HEAD) points at now, for `refpipe outdated`."""
    _check(ref)
    if ref.want and SHA_RE.match(ref.want):
        return ref.want
    return _ls_remote(ref, url)[0]


def fetch_git(store: Store, ref: Ref, *, paths: tuple[str, ...] = (), url: str | None = None) -> Ref:
    """Check out exactly the resolved commit into `store.layers(ref)` and record it in `<entry>/meta.toml`.

    Idempotent: an existing checkout whose HEAD is the SHA and whose sparse paths cover `paths` is kept. A sparse
    checkout holds the root-level files (license, manifests) plus `paths`; widening rebuilds it with the union.
    Returns the resolved ref.
    """
    ref = resolve(ref, url=url)
    sha = str(ref.version)
    dest = store.layers(ref)
    meta_path = store.entry(ref) / "meta.toml"
    doc = tomlkit.parse(meta_path.read_text()) if meta_path.exists() else tomlkit.document()
    old = doc.get("shas", {}).get(sha)
    have = list(old.get("paths", [])) if old is not None else []
    if old is not None and dest.is_dir() and _head(dest) == sha:
        if not have or (paths and set(paths) <= set(have)):
            return ref
        want_paths = sorted(set(have) | set(paths)) if paths else []
    else:
        want_paths = sorted(set(paths))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with atomic_dir(dest) as tmp:
        _checkout(tmp, url or ref.url, sha, tuple(want_paths))
        date = _git(tmp, "log", "-1", "--format=%cs").strip()
        license, license_files = detect_license(tmp)
    section = tomlkit.table()
    section.update({"date": date, "license": license, "license_files": license_files, "ref": ref.want or sha,
                    "fetched": datetime.now(UTC).date().isoformat()})
    if want_paths:
        section["paths"] = want_paths
    doc["schema"] = 1
    doc["id"] = f"git:{ref.key}"
    doc["url"] = ref.url
    doc["name"] = ref.key.rsplit("/", 1)[-1]
    if "shas" not in doc:
        doc["shas"] = tomlkit.table(is_super_table=True)
    doc["shas"][sha] = section
    atomic_write(meta_path, tomlkit.dumps(doc))
    return ref


def repo_meta(store: Store, ref: Ref) -> dict:
    """The meta.toml record of one pinned commit, flattened for INDEX.md and the `@software` bib entry."""
    _check(ref)
    path = store.entry(ref) / "meta.toml"
    meta = tomllib.loads(path.read_text()) if path.exists() else {}
    sha = str(ref.version)
    if not ref.version or sha not in meta.get("shas", {}):
        raise FetchError(f"{ref}: commit not in the store; run `refpipe sync`")
    s = meta["shas"][sha]
    return {"id": meta["id"], "url": meta["url"], "name": meta["name"], "sha": sha, "date": s["date"],
            "year": int(s["date"][:4]), "license": s["license"], "ref": s["ref"], "paths": s.get("paths", []),
            "type": "software"}


def detect_license(checkout: Path) -> tuple[str, list[str]]:
    """SPDX expression and the root license files it came from. Several files with different licenses give
    `A OR B` (the LICENSE-APACHE + LICENSE-MIT convention); any unrecognized license file gives NOASSERTION.
    Without license files, a valid-looking SPDX `license` in pyproject.toml or Cargo.toml is used."""
    files = sorted(p.name for p in checkout.iterdir() if p.is_file() and p.name.lower().startswith(LICENSE_PREFIXES)
                   and "third" not in p.name.lower())
    if not files:
        return _manifest_license(checkout)
    ids = {_identify((checkout / name).read_text(errors="replace")) for name in files}
    if None in ids:
        return NOASSERTION, files
    if any(i.startswith("LGPL-3.0") for i in ids):  # LGPL-3.0 ships the GPL-3.0 text it supplements
        ids = {i for i in ids if not i.startswith("GPL-3.0")}
    return " OR ".join(sorted(ids)), files


def _identify(text: str) -> str | None:
    t = " ".join(text.lower().replace("\u2019", "'").split())
    found = [(i, family) for phrase, family in MARKERS.items() if (i := t.find(phrase)) >= 0]
    if not found:
        return None
    start, family = min(found)
    if family in ("AGPL", "LGPL", "GPL"):
        # Version from the title ("Version 3, 29 June 2007") or a notice ("either version 3 of the License").
        if not (m := GNU_VERSION_RE.search(t, start)):
            return None
        spdx = f"{family}-{m[1] if '.' in m[1] else m[1] + '.0'}"
        if spdx not in GNU_IDS:
            return None
        # The license text's own appendix ("How to Apply") says "any later version"; only a notice outside the
        # terms makes it -or-later.
        terms = t.split("end of terms and conditions", 1)[0]
        return spdx + ("-or-later" if "(at your option) any later version" in terms else "-only")
    if family in ("Apache", "MPL", "EPL"):
        return f"{family}-2.0" if "2.0" in t[start:start + 200] else None
    if family == "BSD":
        return "BSD-3-Clause" if "endorse or promote products" in t else "BSD-2-Clause"
    if family == "ISC":
        return "ISC" if "provided that the above copyright notice" in t else None
    if family == "Zlib":
        return "Zlib" if "altered source versions must be plainly marked" in t else None
    return family


def _manifest_license(checkout: Path) -> tuple[str, list[str]]:
    for name, table in (("pyproject.toml", "project"), ("Cargo.toml", "package")):
        path = checkout / name
        if not path.is_file():
            continue
        try:
            value = tomllib.loads(path.read_text()).get(table, {}).get("license")
        except tomllib.TOMLDecodeError:
            continue
        if isinstance(value, dict):
            value = value.get("text")
        if isinstance(value, str) and SPDX_EXPR_RE.match(value.strip()):
            return value.strip(), [name]
    return NOASSERTION, []


def _checkout(tmp: Path, remote: str, sha: str, paths: tuple[str, ...]) -> None:
    _git(tmp, "init", "-q")
    _git(tmp, "remote", "add", "origin", remote)
    fetch = ["fetch", "-q", "--depth", "1"]
    if paths:
        # Root-level files (license, manifests) plus each path, anchored at the repo root.
        _git(tmp, "sparse-checkout", "set", "--no-cone", "/*", "!/*/", *("/" + p.strip("/") for p in paths))
        fetch.append("--filter=blob:none")
    _git(tmp, *fetch, "origin", sha)
    _git(tmp, "checkout", "-q", "--detach", "FETCH_HEAD")
    if (head := _head(tmp)) != sha:
        raise FetchError(f"{remote}: fetched {head or 'nothing'} instead of {sha}")


def _ls_remote(ref: Ref, url: str | None) -> tuple[str, str | None]:
    """(sha, want) for `ref.want` on the remote; without `want`, the default branch."""
    remote = url or ref.url
    want = ref.want if ref.want != "HEAD" else None
    # Peeled `<tag>^{}` lines only appear when asked for by pattern.
    patterns = ("--symref", remote, "HEAD") if want is None else (remote, want, f"{want}^{{}}")
    out = _git(None, "ls-remote", *patterns)
    refs: dict[str, str] = {}
    for line in out.splitlines():
        left, _, name = line.partition("\t")
        if left.startswith("ref: "):
            if name == "HEAD":
                want = left[5:].removeprefix("refs/heads/")
        else:
            refs[name] = left
    w = ref.want
    if w in (None, "HEAD"):
        names = ["HEAD"]
    elif w.startswith("refs/"):
        names = [f"{w}^{{}}", w]
    else:  # git's own precedence: tags before branches; annotated tags peel to their commit
        names = [f"refs/tags/{w}^{{}}", f"refs/tags/{w}", f"refs/heads/{w}"]
    for name in names:
        if name in refs:
            return refs[name], want
    raise FetchError(f"{ref.key}: no branch or tag {ref.want or 'HEAD'!r} on {remote}"
                     " (commits need their full 40-hex SHA)")


def _head(checkout: Path) -> str | None:
    out = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=checkout, capture_output=True,
                         text=True, check=False)
    return out.stdout.strip() if out.returncode == 0 else None


def _git(cwd: Path | None, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if out.returncode:
        raise FetchError(f"git {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout


def _check(ref: Ref) -> None:
    if ref.kind != "git":
        raise ValueError(f"{ref}: not a git repo")
