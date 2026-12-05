from pathlib import Path

import pytest

from refpipe import notes

META = {
    "schema": 1,
    "id": "arxiv:2602.11917",
    "title": "AlphaPROBE: Alpha Mining",
    "authors": ["Wei Guo", "Jonathan Van der Cruysse", "Fabrício Olivetti de França"],
    "year": 2026,
    "type": "article",
    "arxiv": {"primary": "q-fin.CP", "journal_ref": "ICML 2026", "doi": "10.1145/1"},
}

BODY = "\n# AlphaPROBE\n\n## TL;DR\n\nKeep  me | exactly: $x^2$\n\n---\n\ntrailing ---\n"


def test_read_dump_round_trip(tmp_path: Path):
    front = {
        "tags": ["alpha", "gp"],
        "key": "guo-2026-alphaprobe",
        "title": "A: title with 'quotes'",
        "authors": ["Guo", "Van der Cruysse"],
        "year": 2026,
        "arxiv": "2602.11917",
        "custom": {"a": 1},
        "summary": "word " * 40 + "end.\n\nSecond paragraph.\n",
        "consult_for": "short",
        "written_by": {"agent": "omp", "model": "m"},
        "notes_for": "v1",
    }
    p = tmp_path / "NOTES.md"
    text = notes.dump(front, BODY)
    p.write_text(text)
    assert notes.read(p) == (front, BODY)
    head = text.split("---\n")[1].splitlines()
    assert [line.split(":")[0] for line in head if line and not line.startswith(" ")] == [
        "title", "authors", "year", "arxiv", "key", "summary", "tags", "consult_for", "written_by", "notes_for",
        "custom"]
    assert "summary: >\n" in text and "authors: [Guo, Van der Cruysse]\n" in text and "tags: [alpha, gp]\n" in text


def test_read_without_front_matter_and_invalid(tmp_path: Path):
    p = tmp_path / "a.md"
    p.write_text("# no front\n")
    assert notes.read(p) == ({}, "# no front\n")
    p.write_text("---\nkey: [unclosed\n---\nbody\n")
    with pytest.raises(ValueError, match="a.md"):
        notes.read(p)


def test_surnames():
    assert notes.surname("Jonathan Van der Cruysse") == "Van der Cruysse"
    assert notes.surname("Fabrício Olivetti de França") == "de França"
    assert notes.surname("Gido M. van de Ven") == "van de Ven"
    assert notes.surname("William La Cava") == "La Cava"
    assert notes.surname("Van Morrison") == "Morrison"
    assert notes.surname("William S. Moses Jr.") == "Moses"
    assert notes.surname("Kakushadze, Zura") == "Kakushadze"
    assert notes.surname("Kakushadze") == "Kakushadze"


def test_cli_fields_arxiv_and_file():
    f = notes.cli_fields(META)
    assert f == {"type": "paper", "title": "AlphaPROBE: Alpha Mining", "authors": ["Guo", "Van der Cruysse", "de França"],
                 "year": 2026, "venue": "ICML 2026", "arxiv": "2602.11917", "doi": "10.1145/1",
                 "url": "https://arxiv.org/abs/2602.11917"}
    book = {"id": "file:sha256:" + "0" * 64, "title": "ML4T", "authors": ["Stefan Jansen"], "year": 2026,
            "type": "book", "url": "https://ml4trading.io"}
    assert notes.cli_fields(book) == {"type": "book", "title": "ML4T", "authors": ["Jansen"], "year": 2026,
                                      "url": "https://ml4trading.io"}


def test_stub_is_stub(tmp_path: Path):
    p = tmp_path / "NOTES.md"
    p.write_text(notes.stub(META, "v1"))
    front, body = notes.read(p)
    assert notes.is_stub(front)
    assert front["summary"] == "TODO" and front["key"] == "" and front["tags"] == [] and front["notes_for"] == "v1"
    assert all(f"\n## {s}\n" in body for s in notes.SECTIONS)
    assert not notes.is_stub(front | {"key": "guo-2026-alphaprobe", "summary": "Real summary."})
    assert notes.is_stub({"key": "guo-2026-alphaprobe"})


def test_cli_fields_published_version():
    meta = META | {"year": 2027, "venue": "Proc. ACM Program. Lang.", "doi": "10.1145/3434304",
                   "vor": {"doi": "10.1145/3434304", "ra": "Crossref", "venue": "Proc. ACM Program. Lang."}}
    f = notes.cli_fields(meta)
    assert (f["year"], f["venue"], f["doi"]) == (2027, "Proc. ACM Program. Lang.", "10.1145/3434304")
    ssrn = {"id": "ssrn:5774302", "title": "DNA", "authors": ["Bao Bui-Quang"], "year": 2025, "type": "misc",
            "venue": "SSRN", "doi": "10.2139/ssrn.5774302", "url": "https://papers.ssrn.com/x"}
    assert notes.cli_fields(ssrn) == {"type": "paper", "title": "DNA", "authors": ["Bui-Quang"], "year": 2025,
                                      "venue": "SSRN", "doi": "10.2139/ssrn.5774302", "url": "https://papers.ssrn.com/x"}


def test_sync_fields_only_touches_cli_fields(tmp_path: Path):
    p = tmp_path / "NOTES.md"
    agent = {"key": "guo-2026-alphaprobe", "summary": "Real summary.\n", "tags": ["x"], "notes_for": "v1"}
    p.write_text(notes.dump({"title": "Old title", "venue": "stale", "authors": ["Guo"], "year": 2025} | agent, BODY))
    assert notes.sync_fields(p, META)
    front, body = notes.read(p)
    assert body == BODY
    assert p.read_text().endswith("---\n" + BODY)
    assert front == notes.cli_fields(META) | agent
    before = p.read_bytes()
    assert not notes.sync_fields(p, META)
    assert p.read_bytes() == before


def test_project_stub(tmp_path: Path):
    p = tmp_path / "PROJECT.md"
    p.write_text(notes.project_stub())
    front, body = notes.read(p)
    assert front == {"consult_for": "TODO", "tags": []}
    assert body.strip() == "## When to consult"
