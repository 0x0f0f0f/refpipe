import shutil
import subprocess

import pytest

from refpipe.ids import Ref, parse
from refpipe.project import LEDGER, Project, materialize
from refpipe.store import Store

REF = Ref("arxiv", "2602.11917", 1)
LAYERS = ("src", "html", "md")


def make_store(tmp_path):
    store = Store(tmp_path / "store")
    store.init()
    entry = store.entry(REF)
    (entry / "meta").mkdir(parents=True)
    (entry / "meta.toml").write_text('title = "T"\n')
    (entry / "meta" / "metadata.atom").write_text("<feed/>")
    (entry / "NOTES.md").write_text("---\nkey: a-2026-b\n---\nshared\n")
    layers = store.layers(REF)
    (layers / "src").mkdir(parents=True)
    (layers / "src" / "main.tex").write_text("\\documentclass{article}")
    (layers / "SOURCE.md").write_text("provenance")
    return store


def make_project(tmp_path, mode="clone"):
    root = tmp_path / "proj"
    root.mkdir()
    project = Project.init(root, mode)
    project.add("alphaprobe", REF)
    project.save()
    return Project(root)


def test_ids():
    assert parse("https://arxiv.org/abs/2602.11917v1") == REF
    assert parse("https://www.alphaxiv.org/overview/2602.11917") == Ref("arxiv", "2602.11917")
    assert parse("https://arxiv.org/pdf/cs/0701001v2.pdf") == Ref("arxiv", "cs/0701001", 2)
    assert str(REF) == "arxiv:2602.11917v1"
    with pytest.raises(ValueError):
        parse("not an id")


def test_clone_materializes_real_files_and_keeps_project_files(tmp_path):
    store, project = make_store(tmp_path), make_project(tmp_path)
    paper = project.refs / "papers" / "alphaprobe"
    paper.mkdir(parents=True)
    (paper / "SOURCE.md").write_text("hand-written, not refpipe's")
    problems = materialize(project, store, "clone", LAYERS)
    assert len(problems) == 1 and "SOURCE.md" in problems[0]
    assert (paper / "SOURCE.md").read_text() == "hand-written, not refpipe's"  # never overwrite a project file
    assert (paper / "src" / "main.tex").read_text() == "\\documentclass{article}"
    assert not (paper / "src" / "main.tex").is_symlink()
    assert {"NOTES.md", "metadata.atom", "PROJECT.md", "src"} <= {p.name for p in paper.iterdir()}
    (paper / "ml4trading.md").write_text("project-owned")
    project.doc["papers"].remove("alphaprobe")
    project.save()
    materialize(Project(project.root), store, "clone", LAYERS)
    assert not (paper / "src").exists()  # owned, no longer listed: removed, empty dirs too
    assert {p.name for p in paper.iterdir()} == {"ml4trading.md", "PROJECT.md", "SOURCE.md"}  # never ours


def test_edited_notes_are_never_overwritten_or_deleted(tmp_path):
    store, project = make_store(tmp_path), make_project(tmp_path)
    materialize(project, store, "clone", LAYERS)
    notes = project.refs / "papers" / "alphaprobe" / "NOTES.md"
    notes.write_text("local edit")
    (store.entry(REF) / "NOTES.md").write_text("---\nkey: a-2026-b\n---\nstore edit\n")
    problems = materialize(project, store, "clone", LAYERS)
    assert problems and "edited in this project" in problems[0]
    assert notes.read_text() == "local edit"
    project.doc["papers"].remove("alphaprobe")
    project.save()
    problems = materialize(Project(project.root), store, "clone", LAYERS)
    assert notes.read_text() == "local edit" and "no longer managed" in problems[0]


def test_symlink_mode_links_each_file(tmp_path):
    store, project = make_store(tmp_path), make_project(tmp_path, "symlink")
    materialize(project, store, "symlink", LAYERS)
    main = project.refs / "papers" / "alphaprobe" / "src" / "main.tex"
    assert main.is_symlink() and main.resolve() == (store.layers(REF) / "src" / "main.tex").resolve()
    assert not main.parent.is_symlink()


def test_init_blocks_are_idempotent_and_gitignore_keeps_project_notes(tmp_path):
    store, project = make_store(tmp_path), make_project(tmp_path)
    Project.init(project.root, "clone")
    assert (project.root / ".gitignore").read_text().count(">>> refpipe") == 1
    assert (project.root / "AGENTS.md").read_text().count(">>> refpipe") == 1
    claude_only = tmp_path / "claude-only"
    claude_only.mkdir()
    (claude_only / "CLAUDE.md").write_text("# Rules\n")
    Project.init(claude_only, "clone")
    assert not (claude_only / "AGENTS.md").exists() and ">>> refpipe" in (claude_only / "CLAUDE.md").read_text()
    materialize(project, store, "clone", LAYERS)
    subprocess.run(["git", "init", "-q"], cwd=project.root, check=True)
    ignored = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=project.root, capture_output=True, text=True, check=True,
    ).stdout
    assert "references/papers/alphaprobe/PROJECT.md" in ignored and "references/.ignore" in ignored
    assert "NOTES.md" not in ignored and "main.tex" not in ignored and LEDGER.name not in ignored
    if shutil.which("rg"):  # git ignores the layers, yet agents' search (rg) must still see them
        found = subprocess.run(["rg", "-l", "documentclass"], cwd=project.root, capture_output=True, text=True,
                               check=False).stdout
        assert "references/papers/alphaprobe/src/main.tex" in found
