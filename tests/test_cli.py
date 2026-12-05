from click.testing import CliRunner
from test_convert import make_pdf

from refpipe import notes as notes_md
from refpipe.cli import main


def test_add_owner_pdf_then_index_check(tmp_path, monkeypatch):
    monkeypatch.setenv("REFPIPE_HOME", str(tmp_path / "store"))
    monkeypatch.setenv("REFPIPE_EMAIL", "test@example.org")
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    pdf = tmp_path / "book.pdf"
    pdf.write_bytes(make_pdf(["Chapter one", "Chapter two"]))
    run = CliRunner().invoke

    assert run(main, ["init"]).exit_code == 0
    meta = ["--meta", "type=book", "--meta", "title=A Book", "--meta", "authors=Stefan Jansen", "--meta", "year=2026",
            "--meta", "isbn=978-1-80324-697-0"]
    result = run(main, ["add", str(pdf), "--as", "ml4t-book", "--group", "books", *meta])
    assert result.exit_code == 0, result.output

    entry = project / "references" / "books" / "ml4t-book"
    assert {"NOTES.md", "PROJECT.md", "paper.md", "paper.pdf", "SOURCE.md"} <= {p.name for p in entry.iterdir()}
    assert "| `ml4t-book` |" in (project / "references" / "INDEX.md").read_text()  # stub: key not written yet
    # The stub has no key, so the bib is invalid and --check fails loudly instead of writing a broken bib.
    assert run(main, ["index", "--check"]).exit_code == 1

    notes = tmp_path / "store" / "papers" / "file"
    (stub,) = notes.glob("*/NOTES.md")
    front, body = notes_md.read(stub)
    stub.write_text(notes_md.dump(front | {"key": "jansen-2026-ml4t", "summary": "x"}, body))
    assert run(main, ["sync", "--offline"]).exit_code == 0
    assert run(main, ["index", "--check"]).exit_code == 0
    assert "@book{jansen-2026-ml4t," in (project / "references" / "references.bib").read_text()
    assert run(main, ["add", str(pdf), "--as", "other"]).exit_code == 1  # same paper, second slug
