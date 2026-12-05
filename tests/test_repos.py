import subprocess
import tomllib

import pytest

from refpipe import repos
from refpipe.fetch import FetchError
from refpipe.ids import Ref
from refpipe.repos import detect_license, fetch_git, latest_sha, repo_meta, resolve
from refpipe.store import Store

MIT = """MIT License

Copyright (c) 2026 Someone

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction.
"""
APACHE = """                                 Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/
"""
REF = Ref("git", "github.com/someone/thing")


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def upstream(tmp_path, monkeypatch):
    """A repo with LICENSE, src/ and docs/: annotated tag v1 on the first commit, main one commit ahead."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k, v in {"NAME": "T", "EMAIL": "t@example.com", "DATE": "2026-01-02T03:04:05Z"}.items():
        monkeypatch.setenv(f"GIT_AUTHOR_{k}", v)
        monkeypatch.setenv(f"GIT_COMMITTER_{k}", v)
    up = tmp_path / "up"
    (up / "src").mkdir(parents=True)
    (up / "docs").mkdir()
    (up / "LICENSE").write_text(MIT)
    (up / "src" / "a.py").write_text("a = 1\n")
    (up / "docs" / "index.md").write_text("# docs\n")
    git(up, "init", "-q", "-b", "main")
    git(up, "add", "-A")
    git(up, "commit", "-q", "-m", "one")
    git(up, "tag", "-a", "v1", "-m", "v1")
    v1 = git(up, "rev-parse", "HEAD")
    (up / "src" / "b.py").write_text("b = 2\n")
    git(up, "add", "-A")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-03-04T05:06:07Z")
    git(up, "commit", "-q", "-m", "two")
    return {"url": f"file://{up}", "dir": up, "v1": v1, "main": git(up, "rev-parse", "HEAD")}


def test_resolve(upstream):
    url = upstream["url"]
    head = resolve(REF, url=url)
    assert (head.version, head.want) == (upstream["main"], "main")
    assert resolve(Ref("git", REF.key, None, "main"), url=url).version == upstream["main"]
    tag = resolve(Ref("git", REF.key, None, "v1"), url=url)
    assert (tag.version, tag.want) == (upstream["v1"], "v1")  # peeled, not the tag object
    pinned = REF.at(upstream["v1"])
    assert resolve(pinned, url="file:///nonexistent") is pinned
    assert latest_sha(Ref("git", REF.key, None, "main"), url=url) == upstream["main"]
    assert latest_sha(REF, url=url) == upstream["main"]
    with pytest.raises(FetchError, match="nope"):
        resolve(Ref("git", REF.key, None, "nope"), url=url)


def test_fetch_git(tmp_path, upstream, monkeypatch):
    store = Store(tmp_path / "home")
    ref = fetch_git(store, Ref("git", REF.key, None, "v1"), url=upstream["url"])
    sha = upstream["v1"]
    assert (ref.version, ref.want) == (sha, "v1")
    checkout = store.entry(ref) / sha
    assert git(checkout, "rev-parse", "HEAD") == sha
    assert (checkout / "src" / "a.py").exists() and not (checkout / "src" / "b.py").exists()
    meta = tomllib.loads((store.entry(ref) / "meta.toml").read_text())
    assert meta["schema"] == 1 and meta["id"] == f"git:{REF.key}" and meta["name"] == "thing"
    assert meta["url"] == "https://github.com/someone/thing"
    s = meta["shas"][sha]
    assert (s["date"], s["license"], s["license_files"], s["ref"]) == ("2026-01-02", "MIT", ["LICENSE"], "v1")
    assert "paths" not in s and s["fetched"]
    assert repo_meta(store, ref) == {
        "id": f"git:{REF.key}", "url": "https://github.com/someone/thing", "name": "thing", "sha": sha,
        "date": "2026-01-02", "year": 2026, "license": "MIT", "ref": "v1", "paths": [], "type": "software"}

    calls = []
    real = repos._git
    monkeypatch.setattr(repos, "_git", lambda cwd, *a: calls.append(a) or real(cwd, *a))
    assert fetch_git(store, ref, url=upstream["url"]) == ref
    assert calls == []  # pinned and present: no ls-remote, no fetch

    second = fetch_git(store, Ref("git", REF.key, None, "main"), url=upstream["url"])
    assert second.version == upstream["main"]
    meta = tomllib.loads((store.entry(ref) / "meta.toml").read_text())
    assert set(meta["shas"]) == {sha, upstream["main"]}
    assert meta["shas"][upstream["main"]]["date"] == "2026-03-04"


def test_fetch_git_sparse(tmp_path, upstream):
    store = Store(tmp_path / "home")
    ref = fetch_git(store, REF, paths=("src",), url=upstream["url"])
    checkout = store.layers(ref)
    assert (checkout / "src" / "b.py").exists() and (checkout / "LICENSE").exists()
    assert not (checkout / "docs").exists()
    assert repo_meta(store, ref)["paths"] == ["src"]
    assert repo_meta(store, ref)["license"] == "MIT"
    fetch_git(store, ref, paths=("docs",), url=upstream["url"])  # widening rebuilds with the union
    assert (checkout / "docs" / "index.md").exists() and (checkout / "src" / "b.py").exists()
    assert repo_meta(store, ref)["paths"] == ["docs", "src"]
    fetch_git(store, ref, url=upstream["url"])  # full checkout
    assert repo_meta(store, ref)["paths"] == []


def test_fetch_git_missing_sha_fails(tmp_path, upstream):
    store = Store(tmp_path / "home")
    ref = REF.at("0" * 40)
    with pytest.raises(FetchError):
        fetch_git(store, ref, url=upstream["url"])
    assert not store.entry(ref).exists() or not any(store.entry(ref).iterdir())


def test_fetch_git_head_mismatch_fails(tmp_path, upstream, monkeypatch):
    store = Store(tmp_path / "home")
    monkeypatch.setattr(repos, "_head", lambda checkout: upstream["v1"])
    with pytest.raises(FetchError, match="instead of"):
        fetch_git(store, REF.at(upstream["main"]), url=upstream["url"])
    assert not (store.entry(REF) / upstream["main"]).exists()


def test_detect_license(tmp_path):
    (tmp_path / "LICENSE").write_text(MIT)
    assert detect_license(tmp_path) == ("MIT", ["LICENSE"])

    dual = tmp_path / "dual"
    dual.mkdir()
    (dual / "LICENSE-APACHE").write_text(APACHE)
    (dual / "LICENSE-MIT").write_text(MIT)
    assert detect_license(dual) == ("Apache-2.0 OR MIT", ["LICENSE-APACHE", "LICENSE-MIT"])

    none = tmp_path / "none"
    none.mkdir()
    assert detect_license(none) == ("NOASSERTION", [])
    (none / "LICENSE.txt").write_text("All rights reserved.\n")
    assert detect_license(none) == ("NOASSERTION", ["LICENSE.txt"])

    py = tmp_path / "py"
    py.mkdir()
    (py / "pyproject.toml").write_text('[project]\nname = "x"\nlicense = "BSD-3-Clause"\n')
    assert detect_license(py) == ("BSD-3-Clause", ["pyproject.toml"])
    (py / "pyproject.toml").write_text('[project]\nname = "x"\nlicense = {text = "MIT License"}\n')
    assert detect_license(py) == ("NOASSERTION", [])


@pytest.mark.parametrize(("text", "spdx"), [
    (("Redistribution and use in source and binary forms, with or without modification... Neither the name of "
      "the copyright holder nor ... may be used to endorse or promote products"), "BSD-3-Clause"),
    ("Redistribution and use in source and binary forms, with or without modification", "BSD-2-Clause"),
    (("Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee is "
      "hereby granted, provided that the above copyright notice and this permission notice appear"), "ISC"),
    (("GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007 ... 13. Use with the GNU Affero General Public "
      "License ... END OF TERMS AND CONDITIONS ... either version 3 of the License, or (at your option) any "
      "later version."), "GPL-3.0-only"),
    (("This program is free software; you can redistribute it under the terms of the GNU General Public "
      "License; either version 2 of the License, or (at your option) any later version. "
      "GNU GENERAL PUBLIC LICENSE Version 2, June 1991"), "GPL-2.0-or-later"),
    ("GNU LESSER GENERAL PUBLIC LICENSE Version 2.1, February 1999", "LGPL-2.1-only"),
    ("GNU AFFERO GENERAL PUBLIC LICENSE Version 3, 19 November 2007", "AGPL-3.0-only"),
    (("Mozilla Public License Version 2.0 ... \"Secondary License\" means either the GNU General Public "
      "License, Version 2.0"), "MPL-2.0"),
    ("Mozilla Public License Version 1.1", None),
    ("Eclipse Public License - v 2.0", "EPL-2.0"),
    ("Boost Software License - Version 1.0 - August 17th, 2003", "BSL-1.0"),
    ("This is free and unencumbered software released into the public domain.", "Unlicense"),
    ("Creative Commons Legal Code CC0 1.0 Universal", "CC0-1.0"),
    (("The origin of this software must not be misrepresented; ... Altered source versions must be plainly "
      "marked as such"), "Zlib"),
    ("DO WHAT THE FUCK YOU WANT TO PUBLIC LICENSE", None),
])
def test_identify(text, spdx):
    assert repos._identify(text) == spdx


def test_lgpl3_absorbs_gpl3(tmp_path):
    (tmp_path / "COPYING").write_text("GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007")
    (tmp_path / "COPYING.LESSER").write_text("GNU LESSER GENERAL PUBLIC LICENSE Version 3, 29 June 2007")
    assert detect_license(tmp_path) == ("LGPL-3.0-only", ["COPYING", "COPYING.LESSER"])
