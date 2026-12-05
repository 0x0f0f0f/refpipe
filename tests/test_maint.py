import shutil
from types import SimpleNamespace

import pytest

from refpipe import fetch, maint, net, repos
from refpipe.ids import Ref
from refpipe.project import Project, materialize, read_ledger, register
from refpipe.store import Config, Store

REF = Ref("arxiv", "2602.11917", 1)
SHA1, SHA2 = "a" * 40, "b" * 40
REPO = Ref("git", "github.com/o/egg", SHA1, "main")
LAYERS = ("src", "html", "md")
NOTES = """---
type: paper
title: AlphaProbe
authors: [Smith]
year: 2026
arxiv: '2602.11917'
key: smith-2026-alphaprobe
summary: Probes alphas.
---
body
"""
PROJECT_NOTES = "---\nconsult_for: the probe baseline\ntags: []\n---\n"


def make_store(tmp_path):
    store = Store(tmp_path / "store")
    store.init()
    entry = store.entry(REF)
    (entry / "meta").mkdir(parents=True)
    (entry / "meta.toml").write_text(
        'id = "arxiv:2602.11917"\ntitle = "AlphaProbe"\n[arxiv]\n'
        'versions = [{v = 1, date = "2026-01-01", size = "1kb"}, {v = 2, date = "2026-02-01", size = "1kb"}]\n')
    (entry / "NOTES.md").write_text(NOTES)
    v1 = store.layers(REF)
    (v1 / "src").mkdir(parents=True)
    (v1 / "src" / "main.tex").write_text("x = 1\n")
    (v1 / "SOURCE.md").write_text("provenance")
    return store


def add_repo(store, sha=SHA1, notes="---\nkey: egg\nsummary: E-graphs.\n---\n"):
    entry = store.entry(REPO)
    checkout = entry / sha
    (checkout / ".git").mkdir(parents=True)
    (checkout / ".git" / "HEAD").write_text(sha)
    (checkout / "lib.rs").write_text(f"fn main() {{}} // {sha[:4]}\n")
    (entry / "meta.toml").write_text(f'id = "git:{REPO.key}"\n')
    (entry / "NOTES.md").write_text(notes)
    return checkout


def make_project(tmp_path, store, mode="clone", repo=False):
    root = tmp_path / "proj"
    root.mkdir()
    project = Project.init(root, mode)
    project.add("alphaprobe", REF)
    if repo:
        project.add("egg", REPO, license="MIT")
    project.save()
    project = Project(root)
    materialize(project, store, mode, LAYERS)
    (project.refs / "papers" / "alphaprobe" / "PROJECT.md").write_text(PROJECT_NOTES)
    if repo:
        (project.refs / "repos" / "egg.md").write_text(PROJECT_NOTES)
    return project


def whats(items):
    return {(i["slug"], i["what"]) for i in items}


def test_status_reports_each_kind(tmp_path):
    store = make_store(tmp_path)
    project = make_project(tmp_path, store, "symlink")
    assert whats(maint.status(project, store)) == {("alphaprobe", "newer"), ("", "symlink")}
    project.add("ghost", Ref("arxiv", "2001.00001", 1))
    (project.refs / "papers" / "alphaprobe" / "PROJECT.md").write_text("---\nconsult_for: TODO\n---\n")
    (store.entry(REF) / "NOTES.md").write_text("---\nkey: ''\nsummary: TODO\n---\n")
    (project.refs / "papers" / "stray").mkdir()
    (project.refs / "papers" / "kept").mkdir()
    (project.refs / "papers" / "kept" / "PROJECT.md").write_text(PROJECT_NOTES)
    got = whats(maint.status(project, store))
    assert {("ghost", "missing"), ("alphaprobe", "todo"), ("alphaprobe", "stub"), ("stray", "unmanaged")} <= got
    assert ("kept", "unmanaged") not in got


def test_status_edited_and_promote(tmp_path):
    store = make_store(tmp_path)
    project = make_project(tmp_path, store)
    here = project.refs / "papers" / "alphaprobe" / "NOTES.md"
    assert "nothing to promote" in maint.promote(project, store, "alphaprobe")
    here.write_text(NOTES + "more\n")
    assert ("alphaprobe", "edited") in whats(maint.status(project, store))
    assert "promoted" in maint.promote(project, store, "alphaprobe")
    assert (store.entry(REF) / "NOTES.md").read_text() == NOTES + "more\n"
    assert ("alphaprobe", "edited") not in whats(maint.status(project, store))
    assert materialize(project, store, "clone", LAYERS) == []  # ledger updated: sync is happy


def test_promote_conflict_shows_diff_and_changes_nothing(tmp_path):
    store = make_store(tmp_path)
    project = make_project(tmp_path, store)
    (project.refs / "papers" / "alphaprobe" / "NOTES.md").write_text(NOTES + "project\n")
    (store.entry(REF) / "NOTES.md").write_text(NOTES + "store\n")
    with pytest.raises(maint.PromoteConflict) as err:
        maint.promote(project, store, "alphaprobe")
    assert "-store" in err.value.diff and "+project" in err.value.diff
    assert (store.entry(REF) / "NOTES.md").read_text() == NOTES + "store\n"


def test_promote_repo_notes(tmp_path):
    store = make_store(tmp_path)
    add_repo(store)
    project = make_project(tmp_path, store, repo=True)
    here = project.refs / "repos" / "egg" / "NOTES.md"
    assert read_ledger(project)["repos/egg/NOTES.md"]
    here.write_text(here.read_text() + "tip\n")
    assert ("egg", "edited") in whats(maint.status(project, store))
    maint.promote(project, store, "egg")
    assert (store.entry(REPO) / "NOTES.md").read_text().endswith("tip\n")


def test_promote_repo_notes_beside_upstream_notes(tmp_path):
    store = make_store(tmp_path)
    (add_repo(store) / "NOTES.md").write_text("upstream's own notes\n")
    project = make_project(tmp_path, store, repo=True)
    here = project.refs / "repos" / "egg" / "NOTES.refpipe.md"
    here.write_text(here.read_text() + "tip\n")
    (project.refs / "repos" / "egg" / "NOTES.md").write_text("upstream, edited locally\n")
    assert ("egg", "edited") in whats(maint.status(project, store))
    maint.promote(project, store, "egg")
    assert (store.entry(REPO) / "NOTES.md").read_text().endswith("tip\n")


def test_audit_clean_then_problems(tmp_path):
    store = make_store(tmp_path)
    project = make_project(tmp_path, store)
    (project.refs / "INDEX.md").write_text("| [AlphaProbe](papers/alphaprobe/NOTES.md) | [arXiv](https://arxiv.org) |\n")
    assert maint.audit(project, store) == []
    (store.entry(REF) / "NOTES.md").write_text(NOTES.replace("smith-2026-alphaprobe", "Smith2026").replace(
        "'2602.11917'", "'2602.99999v1'"))
    (project.refs / "papers" / "alphaprobe" / "PROJECT.md").write_text("---\nconsult_for: TODO\n---\n")
    (project.refs / "INDEX.md").write_text("[x](papers/gone/NOTES.md)\n")
    shutil.rmtree(store.layers(REF) / "src")
    (store.entry(REF) / ".NOTES.md.1234.partial").write_text("")
    other = store.home / "papers" / "doi" / "10.1%2Fx"
    other.mkdir(parents=True)
    (other / "NOTES.md").write_text("---\nkey: Smith2026\nsummary: s\n---\n")
    (other / "meta.toml").write_text('id = "doi:10.1/x"\n')
    text = "\n".join(maint.audit(project, store))
    for needle in ("key 'Smith2026'", "arxiv '2602.99999v1'", "neither src/ nor paper.md", "consult_for is TODO",
                   "broken link papers/gone/NOTES.md", ".partial", "citation key 'Smith2026' is used by 2",
                   "doi:10.1/x"):
        assert needle in text, needle


def test_audit_bad_front_matter_and_stub(tmp_path):
    store = make_store(tmp_path)
    project = make_project(tmp_path, store)
    (store.entry(REF) / "NOTES.md").write_text("---\nkey: [\n---\n")
    (project.refs / "papers" / "alphaprobe" / "PROJECT.md").write_text("---\nconsult_for: [\n---\n")
    text = "\n".join(maint.audit(project, store))
    assert text.count("invalid YAML") == 2
    (store.entry(REF) / "NOTES.md").write_text("---\nsummary: TODO\n---\n")
    assert "stub" in "\n".join(maint.audit(project, store))


def test_doctor(tmp_path):
    store = make_store(tmp_path)
    project = make_project(tmp_path, store, "symlink")
    (store.home / "papers" / ".x.partial").write_text("")
    report = maint.doctor(Config(store.home, email=None), store, project)
    levels = {msg.split(":")[0].split(" ")[0]: level for level, msg in report}
    assert levels["xberg"] == "ok" and levels["git"] == "ok"
    warns = "\n".join(msg for level, msg in report if level == "warn")
    assert "no email" in warns and "symlink" in warns and "Cursor" in warns and ".partial" in warns
    assert "uncommitted" in warns


def test_outdated(tmp_path, monkeypatch):
    store = make_store(tmp_path)
    add_repo(store)
    project = make_project(tmp_path, store, repo=True)
    feed = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2602.11917v3</id></entry>'
            b"</feed>")
    urls = []

    def get(url, lane, **kw):
        urls.append((url, lane))
        return SimpleNamespace(status_code=200, content=feed)

    monkeypatch.setattr(net, "get", get)
    monkeypatch.setattr(repos, "latest_sha", lambda ref: SHA2)
    got = maint.outdated(project, store, email="a@b.c")
    assert urls == [("https://export.arxiv.org/api/query?id_list=2602.11917&max_results=1", "arxiv")]
    assert got == [
        {"slug": "alphaprobe", "id": "arxiv:2602.11917", "pinned": "v1", "latest": "v3"},
        {"slug": "egg", "id": "git:github.com/o/egg@main", "pinned": SHA1, "latest": SHA2},
    ]


def test_upgrade_arxiv_and_repo(tmp_path, monkeypatch):
    store = make_store(tmp_path)
    add_repo(store)
    project = make_project(tmp_path, store, repo=True)
    calls = []

    def fake_fetch(store_, ref, *, layers, email):
        calls.append((ref, tuple(layers)))
        return ref.at(ref.version or 2)

    monkeypatch.setattr(fetch, "fetch_arxiv", fake_fetch)
    cfg = Config(store.home, email="a@b.c")
    assert maint.upgrade(project, store, cfg, "alphaprobe") == REF.at(2)
    assert calls == [(Ref("arxiv", REF.key), LAYERS)]
    assert maint.upgrade(project, store, cfg, "alphaprobe", "v3") == REF.at(3)
    assert project.doc["papers"]["alphaprobe"]["id"] == "arxiv:2602.11917v3"
    monkeypatch.setattr(repos, "fetch_git", lambda s, ref, *, paths: Ref("git", ref.key, SHA2, ref.want))
    monkeypatch.setattr(repos, "repo_meta", lambda s, ref: {"license": "Apache-2.0"})
    assert maint.upgrade(project, store, cfg, "egg", "v2.0").version == SHA2
    t = project.doc["repos"]["egg"]
    assert (t["id"], t["ref"], t["license"]) == (f"git:{REPO.key}@{SHA2}", "v2.0", "Apache-2.0")


def test_diff_arxiv_versions(tmp_path, monkeypatch):
    store = make_store(tmp_path)

    def fake_fetch(store_, ref, *, layers, email):
        assert layers == ("src",)
        (store_.layers(ref) / "src").mkdir(parents=True)
        (store_.layers(ref) / "src" / "main.tex").write_text("x = 2\n")
        return ref

    monkeypatch.setattr(fetch, "fetch_arxiv", fake_fetch)
    out = maint.diff(store, REF, "v1", "2")
    assert "1 file changed" in out and "-x = 1" in out and "+x = 2" in out


def test_diff_repo_commits_skips_git_dir(tmp_path):
    store = make_store(tmp_path)
    add_repo(store, SHA1)
    add_repo(store, SHA2)
    out = maint.diff(store, REPO, SHA1, SHA2)
    assert "lib.rs" in out and ".git" not in out


def test_attach(tmp_path):
    store = make_store(tmp_path)
    project = make_project(tmp_path, store)
    f = tmp_path / "appendix.pdf"
    f.write_bytes(b"%PDF appendix")
    dest = maint.attach(project, store, "alphaprobe", f, shared=True)
    assert dest == store.entry(REF) / "extra" / "appendix.pdf" and dest.read_bytes() == b"%PDF appendix"
    assert maint.attach(project, store, "alphaprobe", f, shared=True) == dest  # same file: fine
    materialize(project, store, "clone", LAYERS)
    assert (project.refs / "papers" / "alphaprobe" / "extra" / "appendix.pdf").exists()
    local = maint.attach(project, store, "alphaprobe", f, shared=False)
    assert local == project.refs / "papers" / "alphaprobe" / "appendix.pdf"
    f.write_bytes(b"%PDF other")
    with pytest.raises(ValueError, match="exists"):
        maint.attach(project, store, "alphaprobe", f, shared=True)
    notes = tmp_path / "NOTES.md"
    notes.write_text("x")
    with pytest.raises(ValueError, match="managed by refpipe"):
        maint.attach(project, store, "alphaprobe", notes, shared=False)


def test_gc(tmp_path):
    store = make_store(tmp_path)
    add_repo(store, SHA1)
    add_repo(store, SHA2)
    project = make_project(tmp_path, store, repo=True)
    register(store, project)
    v2 = store.layers(REF.at(2))
    (v2 / "src").mkdir(parents=True)
    (v2 / "src" / "a.tex").write_text("abc")
    (v2 / "paper.pdf").write_text("pdf")
    (v2 / "SOURCE.md").write_text("kept")
    (store.layers(REF) / "renders").mkdir()
    (store.layers(REF) / "renders" / "p1.png").write_text("png")
    gone = tmp_path / "gone"
    (store.home / "projects.toml").write_text(
        (store.home / "projects.toml").read_text() + f'["{gone}"]\nold = "arxiv:2602.11917v3"\n')
    (store.entry(REF) / "v3" / "src").mkdir(parents=True)
    report = maint.gc(store, yes=False)
    assert report["missing_projects"] == [str(gone)]
    assert set(report["delete"]) == {str(v2 / "src"), str(v2 / "paper.pdf"), str(store.entry(REPO) / SHA2),
                                     str(store.layers(REF) / "renders")}
    assert report["bytes"] > 0 and (v2 / "src").exists()
    maint.gc(store, yes=True)
    assert not (v2 / "src").exists() and (v2 / "SOURCE.md").exists() and not (store.entry(REPO) / SHA2).exists()
    assert (store.entry(REPO) / SHA1).exists() and (store.layers(REF) / "src").exists()
    assert (store.entry(REF) / "v3" / "src").exists() and (store.entry(REF) / "NOTES.md").exists()


def _pdf() -> bytes:
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 72 72] >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


@pytest.mark.skipif(not shutil.which("pdftoppm"), reason="pdftoppm not installed")
def test_render(tmp_path, monkeypatch):
    store = make_store(tmp_path)
    calls = []

    def fake_fetch(store_, ref, *, layers, email):
        calls.append(layers)
        (store_.layers(ref) / "paper.pdf").write_bytes(_pdf())
        return ref

    monkeypatch.setattr(fetch, "fetch_arxiv", fake_fetch)
    png = maint.render(store, REF, 1)
    assert png == store.layers(REF) / "renders" / "p1.png" and png.read_bytes().startswith(b"\x89PNG")
    assert calls == [("pdf",)]
    assert maint.render(store, REF, 1) == png and len(calls) == 1  # cached
    with pytest.raises(ValueError, match="pdftoppm"):
        maint.render(store, REF, 5)
    assert not list((store.layers(REF) / "renders").glob(".*"))


def test_render_needs_a_pdf(tmp_path):
    store = make_store(tmp_path)
    ref = Ref("ssrn", "123")
    store.entry(ref).mkdir(parents=True)
    with pytest.raises(ValueError, match="no paper.pdf|pdftoppm not found"):
        maint.render(store, ref, 1)
