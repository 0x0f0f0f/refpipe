import tomlkit

from refpipe import notes
from refpipe.ids import Ref
from refpipe.project import Project, register
from refpipe.search import search, similar_titles, tag_audit, tags
from refpipe.store import Store, atomic_write

PAPER = Ref("arxiv", "2004.03082", 2)
REPO = Ref("git", "github.com/egraphs-good/egg", "a" * 40)
BOOK = Ref("file", "b" * 64)


def write_entry(store, ref, meta, front, body=""):
    entry = store.entry(ref)
    atomic_write(entry / "meta.toml", tomlkit.dumps(meta))
    atomic_write(entry / "NOTES.md", notes.dump(front, body))


def make_project(tmp_path, name, entries, project_notes):
    root = tmp_path / name
    root.mkdir()
    project = Project.init(root, "copy")
    for slug, ref in entries:
        project.add(slug, ref)
    project.save()
    project = Project(root)
    for e in project.entries():
        atomic_write(project.refs / e.project_notes, notes.dump(project_notes[e.slug], "\n## When to consult\n"))
    return project


def make_store(tmp_path):
    store = Store(tmp_path / "store")
    store.home.mkdir()
    write_entry(store, PAPER,
                {"schema": 1, "id": "arxiv:2004.03082", "title": "egg: Fast and Extensible Equality Saturation",
                 "authors": ["Max Willsey", "Chandrakana Nandi"], "year": 2021},
                {"title": "egg: Fast and Extensible Equality Saturation", "key": "willsey-2021-egg",
                 "summary": "Rebuilding makes congruence closure cheap.", "tags": ["e-graph", "equality-saturation"]},
                "\n## Method\nDeferred invariant maintenance.\n")
    write_entry(store, REPO,
                {"schema": 1, "id": "git:github.com/egraphs-good/egg", "name": "egg",
                 "shas": {"a" * 40: {"date": "2024-03-01", "license": "MIT"}}},
                {"summary": "Rust e-graph library.", "tags": ["egraphs"]})
    write_entry(store, BOOK,
                {"schema": 1, "id": f"file:sha256:{'b' * 64}", "title": "A Handbook of Program Synthesis",
                 "authors": ["Fabrício Olivetti de França"], "year": 2019, "type": "book"},
                {"key": "defranca-2019-handbook", "summary": "Genetic programming survey.",
                 "tags": ["Symbolic Regression", "rewriting"]})
    a = make_project(tmp_path, "a", [("egg-paper", PAPER), ("egg", REPO)],
                     {"egg-paper": {"consult_for": "When implementing rewrites.", "tags": ["baseline"]},
                      "egg": {"consult_for": "Reference implementation.", "tags": []}})
    b = make_project(tmp_path, "b", [("handbook", BOOK)],
                     {"handbook": {"consult_for": "Background reading.", "tags": ["symbolic-regression", "rewritting"]}})
    register(store, a)
    register(store, b)
    gone = tmp_path / "gone"
    gone.mkdir()
    gone_project = Project.init(gone, "copy")
    register(store, gone_project)
    (gone / "references" / "refpipe.toml").unlink()  # registered, then deleted
    return store, a, b


def test_search_ranks_fields_and_marks_projects(tmp_path):
    store, a, b = make_store(tmp_path)
    hits = search(store, "e-graph")
    assert [h["id"] for h in hits] == ["arxiv:2004.03082", "git:github.com/egraphs-good/egg"]
    assert hits[0]["where"] == ["tags"] and hits[0]["score"] == 4
    assert hits[1]["where"] == ["summary"] and hits[1]["year"] == 2024
    assert hits[0]["projects"] == {str(a.root): "egg-paper"}

    assert [h["id"] for h in search(store, "EGG rust")] == ["git:github.com/egraphs-good/egg"]  # every term
    rewrites = search(store, "rewrites", here=a)
    assert len(rewrites) == 1 and rewrites[0]["where"] == ["consult_for"] and rewrites[0]["here"]
    assert search(store, "baseline")[0]["key"] == "willsey-2021-egg"  # project tags count as tags
    assert search(store, "deferred invariant")[0]["where"] == ["body"]


def test_search_folds_accents_and_case(tmp_path):
    store, a, b = make_store(tmp_path)
    for query in ("fabricio", "FRANÇA", "Franca"):
        hits = search(store, query, here=a)
        assert [h["title"] for h in hits] == ["A Handbook of Program Synthesis"]
        assert not hits[0]["here"]
    assert search(store, "franca", here=b)[0]["here"]


def test_search_ties_break_by_year(tmp_path):
    store, a, b = make_store(tmp_path)
    hits = search(store, "egg")
    assert hits[0]["score"] == hits[1]["score"]
    assert [h["year"] for h in hits] == [2024, 2021]


def test_similar_titles(tmp_path):
    store, _, _ = make_store(tmp_path)
    [(rid, title, ratio)] = similar_titles(store, "EGG -- fast and extensible equality-saturation!")
    assert rid == "arxiv:2004.03082" and ratio == 1.0
    assert similar_titles(store, title, exclude_key=("arxiv", "2004.03082")) == []
    assert similar_titles(store, "Attention is all you need") == []


def test_tags_and_audit(tmp_path):
    store, a, b = make_store(tmp_path)
    assert tags(store) == {"Symbolic Regression": 1, "e-graph": 1, "egraphs": 1, "equality-saturation": 1,
                           "rewriting": 1}
    assert tags(store, b) == {"Symbolic Regression": 1, "rewriting": 1, "rewritting": 1, "symbolic-regression": 1}
    assert tags(store, a)["baseline"] == 1
    pairs = {(x, y): reason for x, y, reason in tag_audit(tags(store) | tags(store, b))}
    assert set(pairs) == {("e-graph", "egraphs"), ("Symbolic Regression", "symbolic-regression"),
                          ("rewriting", "rewritting")}
    assert "plural" in pairs["e-graph", "egraphs"] and "ratio" in pairs["rewriting", "rewritting"]
