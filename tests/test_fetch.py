import io
import json
import tarfile
import tomllib

import pytest
from test_convert import make_pdf

from refpipe import net
from refpipe.fetch import FetchError, add_file, fetch_arxiv
from refpipe.ids import Ref
from refpipe.store import Store

KEY = "2602.11917"
ATOM = f"""<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns:arxiv="http://arxiv.org/schemas/atom" xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/{KEY}v2</id>
    <title>AlphaPROBE: Alpha Mining
      via Retrieval</title>
    <published>2026-02-12T13:14:58Z</published>
    <author><name>Taian Guo</name></author>
    <author><name>Jonathan Van der Cruysse</name></author>
    <arxiv:doi>10.1234/abc.5</arxiv:doi>
    <arxiv:journal_ref>J. Foo 1 (2026)</arxiv:journal_ref>
    <arxiv:comment>12 pages,
      3 figures</arxiv:comment>
    <arxiv:primary_category term="cs.AI"/>
    <category term="cs.AI" scheme="http://arxiv.org/schemas/atom"/>
    <category term="q-fin.CP" scheme="http://arxiv.org/schemas/atom"/>
  </entry>
</feed>"""
RAW = f"""<?xml version="1.0" encoding="UTF-8"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><GetRecord><record><metadata>
<arXivRaw xmlns="http://arxiv.org/OAI/arXivRaw/">
  <id>{KEY}</id>
  <version version="v1"><date>Thu, 12 Feb 2026 13:14:58 GMT</date><size>537kb</size></version>
  <version version="v2"><date>Mon, 02 Mar 2026 09:00:00 GMT</date><size>540kb</size></version>
  <title>AlphaPROBE</title>
  <authors>Taian Guo, Jonathan Van der Cruysse</authors>
  <categories>cs.AI q-fin.CP</categories>
  <license>http://creativecommons.org/licenses/by/4.0/</license>
</arXivRaw></metadata></record></GetRecord></OAI-PMH>"""
MAIN_TEX = r"""\documentclass{article}
% \input{ghost}
\begin{document}
\input{sec/a}
\include{sec/b}
\end{document}
"""
HTML = ("<html><body><h2>1 Intro</h2><p>Let <math alttext='x^{2}' display='inline'><mi>x</mi></math>.</p>"
        + "<p>filler text</p>" * 800 + "</body></html>").encode()


def tar_gz(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class Resp:
    def __init__(self, status_code: int, content: bytes):
        self.status_code, self.content = status_code, content


@pytest.fixture
def web(monkeypatch):
    """Canned arXiv: URL -> (status, body); records every request."""
    routes: dict[str, tuple[int, bytes]] = {
        f"https://export.arxiv.org/api/query?id_list={KEY}": (200, ATOM.encode()),
        f"https://oaipmh.arxiv.org/oai?verb=GetRecord&identifier=oai:arXiv.org:{KEY}&metadataPrefix=arXivRaw":
            (200, RAW.encode()),
        f"https://arxiv.org/e-print/{KEY}v2": (200, tar_gz({"main.tex": MAIN_TEX.encode(),
                                                            "sec/a.tex": b"Section A \\cite{x}"})),
        f"https://arxiv.org/html/{KEY}v2": (200, HTML),
    }
    calls: list[str] = []

    def get(url, lane, *, home, email=None, timeout=120.0):
        calls.append(url)
        assert lane == ("alphaxiv" if "alphaxiv" in url else "arxiv")
        return Resp(*routes.get(url, (404, b"not found")))

    monkeypatch.setattr(net, "get", get)
    return routes, calls


def test_fetch_arxiv_layout_source_and_meta(tmp_path, web):
    _routes, calls = web
    store = Store(tmp_path / "store")
    ref = fetch_arxiv(store, Ref("arxiv", KEY), layers=("src", "html", "md"), email=None)
    assert ref == Ref("arxiv", KEY, 2)
    entry = store.entry(ref)
    v2 = entry / "v2"
    assert (entry / "meta" / "metadata.atom").read_bytes() == ATOM.encode()
    assert (entry / "meta" / "oai-arxivraw.xml").exists()
    assert (v2 / "src" / "main.tex").read_text() == MAIN_TEX
    assert (v2 / "src" / "sec" / "a.tex").exists()
    assert (v2 / "paper.html").read_bytes() == HTML
    assert "Let $x^{2}$." in (v2 / "paper.md").read_text()
    assert not list(v2.glob(".*.partial"))

    source = (v2 / "SOURCE.md").read_text()
    assert "entry point: `src/main.tex`" in source
    assert "missing \\input files: `sec/b.tex`" in source
    assert "ghost" not in source
    assert f"https://arxiv.org/e-print/{KEY}v2" in source
    assert f"https://arxiv.org/html/{KEY}v2" in source
    assert "fidelity: exact" in source
    assert "xberg 1.5.5" in source

    meta = tomllib.loads((entry / "meta.toml").read_text())
    assert meta["schema"] == 1
    assert meta["id"] == f"arxiv:{KEY}"
    assert meta["title"] == "AlphaPROBE: Alpha Mining via Retrieval"
    assert meta["authors"] == ["Taian Guo", "Jonathan Van der Cruysse"]
    assert meta["year"] == 2026
    arxiv = meta["arxiv"]
    assert arxiv["primary"] == "cs.AI"
    assert arxiv["categories"] == ["cs.AI", "q-fin.CP"]
    assert arxiv["license"] == "CC-BY-4.0"
    assert arxiv["doi"] == "10.1234/abc.5"
    assert arxiv["journal_ref"] == "J. Foo 1 (2026)"
    assert arxiv["comment"] == "12 pages, 3 figures"
    assert arxiv["versions"] == [{"v": 1, "date": "2026-02-12", "size": "537kb"},
                                 {"v": 2, "date": "2026-03-02", "size": "540kb"}]
    assert len(calls) == 4

    n = len(calls)
    assert fetch_arxiv(store, Ref("arxiv", KEY, 2), layers=("src", "html", "md"), email=None) == ref
    assert fetch_arxiv(store, Ref("arxiv", KEY), layers=("src", "html", "md"), email=None) == ref
    assert len(calls) == n
    assert (v2 / "SOURCE.md").read_text() == source


def test_missing_html_recorded_and_not_retried(tmp_path, web):
    routes, calls = web
    del routes[f"https://arxiv.org/html/{KEY}v2"]
    store = Store(tmp_path / "store")
    ref = fetch_arxiv(store, Ref("arxiv", KEY, 1), layers=("html", "md"), email=None)
    v1 = store.layers(ref)
    assert not (v1 / "paper.html").exists() and not (v1 / "paper.md").exists()
    # v1 is not the latest version: ar5iv's single snapshot cannot stand in for it
    assert calls[-1] == f"https://arxiv.org/html/{KEY}v1" and not any("ar5iv" in c for c in calls)
    assert "html: not available" in (v1 / "SOURCE.md").read_text()
    n = len(calls)
    fetch_arxiv(store, ref, layers=("html", "md"), email=None)
    assert len(calls) == n


def test_newer_version_refetches_metadata_then_fails(tmp_path, web):
    _routes, calls = web
    store = Store(tmp_path / "store")
    fetch_arxiv(store, Ref("arxiv", KEY), layers=(), email=None)
    assert len(calls) == 2
    with pytest.raises(FetchError, match="v3 does not exist"):
        fetch_arxiv(store, Ref("arxiv", KEY, 3), layers=(), email=None)
    assert len(calls) == 4


def test_pdf_only_eprint(tmp_path, web):
    routes, calls = web
    routes[f"https://arxiv.org/e-print/{KEY}v2"] = (200, make_pdf(["Only page one", "and page two"]))
    store = Store(tmp_path / "store")
    ref = fetch_arxiv(store, Ref("arxiv", KEY), layers=("src", "html", "md"), email=None)
    v2 = store.layers(ref)
    assert not (v2 / "src").exists()
    assert (v2 / "paper.pdf").read_bytes().startswith(b"%PDF")
    assert (v2 / "paper.md").read_text().count("<!-- PAGE ") == 2
    assert json.loads((v2 / ".fetch.json").read_text())["pdf_only"] is True
    assert not any("/html/" in c for c in calls)  # no HTML for a PDF-only paper
    source = (v2 / "SOURCE.md").read_text()
    assert "PDF-only" in source and "fidelity: lossy" in source and "sha256 " in source
    n = len(calls)
    fetch_arxiv(store, ref, layers=("src", "html", "md"), email=None)
    assert len(calls) == n


def test_add_file(tmp_path):
    pdf = tmp_path / "book.pdf"
    pdf.write_bytes(make_pdf(["A book"]))
    store = Store(tmp_path / "store")
    with pytest.raises(FetchError, match="authors, year"):
        add_file(store, pdf, {"title": "T"})
    manual = {"title": "A  Book", "authors": ["Ada Lovelace"], "year": 1843, "type": "book", "isbn": "123"}
    ref = add_file(store, pdf, manual)
    entry = store.entry(ref)
    assert (entry / "paper.pdf").read_bytes() == pdf.read_bytes()
    assert "<!-- PAGE 1 -->" in (entry / "paper.md").read_text()
    assert "equations: lossy" in (entry / "SOURCE.md").read_text()
    meta = tomllib.loads((entry / "meta.toml").read_text())
    assert meta["id"] == f"file:sha256:{ref.key}"
    assert (meta["title"], meta["authors"], meta["year"], meta["type"], meta["isbn"]) == \
        ("A Book", ["Ada Lovelace"], 1843, "book", "123")
    assert meta["file"] == {"sha256": ref.key, "pages": 1}
    assert add_file(store, pdf, {}) == ref
