import json
import tomllib
from pathlib import Path
from urllib.parse import urlencode

import httpx
import pytest
from test_convert import make_pdf

from refpipe import net
from refpipe.fetch import FetchError
from refpipe.ids import Ref
from refpipe.published import arxiv_title_candidates, fetch_doi, fetch_url, suggest
from refpipe.store import Store

FIX = Path(__file__).parent / "fixtures"
EMAIL = "me@example.org"
EGG = "10.1145/3434304"
SSRN = "10.2139/ssrn.5774302"
PMLR = "https://proceedings.mlr.press/v328/huang26a.html"
PMLR_PDF = "https://raw.githubusercontent.com/mlresearch/v328/main/assets/huang26a/huang26a.pdf"
LANES = {"doi.org": "doi", "api.crossref.org": "crossref", "api.datacite.org": "datacite", "api.openalex.org": "openalex",
         "dblp.org": "dblp", "export.arxiv.org": "arxiv"}


class Resp:
    def __init__(self, status_code: int, content: bytes):
        self.status_code, self.content = status_code, content


def dated_pdf(pages: list[str]) -> bytes:
    return make_pdf(pages) + b"8 0 obj\n<< /CreationDate (D:20210104120000Z) >>\nendobj\n"


def ra(doi: str, agency: str) -> tuple[int, bytes]:
    return 200, json.dumps([{"DOI": doi, "RA": agency}]).encode()


@pytest.fixture
def web(monkeypatch):
    """Canned HTTP: URL -> (status, body); records (url, lane, email); checks each host's lane."""
    routes: dict[str, tuple[int, bytes]] = {}
    calls: list[tuple[str, str, str | None]] = []

    def get(url, lane, *, email=None, timeout=120.0, headers=None):
        calls.append((url, lane, email))
        host = url.split("/")[2]
        assert lane == LANES.get(host, "landing"), (url, lane)
        return Resp(*routes.get(url, (404, b"not found")))

    monkeypatch.setattr(net, "get", get)
    return routes, calls


def crossref(doi: str) -> str:
    return f"https://api.crossref.org/works/{doi}?{urlencode({'mailto': EMAIL})}"


def test_fetch_doi_crossref_with_owner_pdf(tmp_path, web):
    routes, calls = web
    routes[f"https://doi.org/doiRA/{EGG}"] = ra(EGG, "Crossref")
    routes[crossref(EGG)] = (200, (FIX / "crossref_egg.json").read_bytes())
    pdf = tmp_path / "egg.pdf"
    pdf.write_bytes(dated_pdf(["egg page one", "egg page two"]))
    store = Store(tmp_path / "store")
    ref = Ref("doi", EGG)
    assert fetch_doi(store, ref, email=EMAIL, pdf=pdf) == ref
    entry = store.entry(ref)
    raw = json.loads((entry / "meta" / "crossref.json").read_text())
    assert "abstract" not in raw["message"]  # publisher abstracts are not CC0
    assert (entry / "paper.pdf").read_bytes() == pdf.read_bytes()
    assert (entry / "paper.md").read_text().count("<!-- PAGE ") == 2

    meta = tomllib.loads((entry / "meta.toml").read_text())
    assert meta["id"] == f"doi:{EGG}"
    assert meta["title"] == "egg: Fast and extensible equality saturation"
    assert meta["authors"][:3] == ["Max Willsey", "Chandrakana Nandi", "Yisu Remy Wang"] and len(meta["authors"]) == 6
    assert (meta["year"], meta["type"], meta["volume"], meta["number"], meta["pages"]) == \
        (2021, "article", "5", "POPL", "1--29")
    assert meta["venue"] == "Proceedings of the ACM on Programming Languages"
    assert meta["publisher"] == "Association for Computing Machinery (ACM)"
    assert (meta["doi"], meta["url"]) == (EGG, f"https://doi.org/{EGG}")
    vor = meta["vor"]
    assert (vor["ra"], vor["issued"], vor["license"], vor["venue_short"]) == \
        ("Crossref", "2021-01-04", "CC-BY-4.0", "Proc. ACM Program. Lang.")
    assert vor["preprints"] == ["10.48550/arxiv.2004.03082"]
    assert meta["file"]["pages"] == 2

    source = (entry / "SOURCE.md").read_text()
    assert f"https://api.crossref.org/works/{EGG}, fetched" in source and EMAIL not in source
    assert "registration agency Crossref" in source
    assert "owner-supplied (egg.pdf)" in source and "2 pages" in source and "created 2021-01-04" in source
    assert "fidelity: lossy" in source
    assert "preprint named by the Crossref record: 10.48550/arxiv.2004.03082" in source
    assert [c[1] for c in calls] == ["doi", "crossref"] and all(c[2] == EMAIL for c in calls)

    n = len(calls)
    assert fetch_doi(store, ref, email=None, pdf=pdf) == ref  # cached: no email needed, no request
    assert len(calls) == n
    assert (entry / "SOURCE.md").read_text() == source


def test_fetch_ssrn_needs_email_and_manual_overrides(tmp_path, web):
    routes, calls = web
    routes[f"https://doi.org/doiRA/{SSRN}"] = ra(SSRN, "Crossref")
    routes[crossref(SSRN)] = (200, (FIX / "crossref_ssrn.json").read_bytes())
    store = Store(tmp_path / "store")
    ref = Ref("ssrn", "5774302")
    with pytest.raises(FetchError, match="no email configured"):
        fetch_doi(store, ref, email=None)
    assert not calls and not store.entry(ref).exists()

    fetch_doi(store, ref, email=EMAIL, manual={"year": 2024})
    entry = store.entry(ref)
    meta = tomllib.loads((entry / "meta.toml").read_text())
    assert meta["id"] == "ssrn:5774302"
    assert meta["authors"] == ["Bao Bui-Quang"]
    assert (meta["type"], meta["venue"], meta["publisher"], meta["doi"]) == ("misc", "SSRN", "Elsevier BV", SSRN)
    assert meta["year"] == 2024  # manual beats the VoR's issued year
    assert meta["url"] == "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5774302"
    source = (entry / "SOURCE.md").read_text()
    assert "`meta/manual.toml`: owner-supplied, overrides every other source: year" in source
    assert "no PDF: pass --pdf" in source and "fidelity: none" in source
    assert not (entry / "paper.pdf").exists()


def test_fetch_doi_datacite(tmp_path, web):
    routes, _calls = web
    doi = "10.48550/arxiv.2004.03082"
    routes[f"https://doi.org/doiRA/{doi}"] = ra(doi, "DataCite")
    routes[f"https://api.datacite.org/dois/{doi}"] = (200, (FIX / "datacite_egg.json").read_bytes())
    store = Store(tmp_path / "store")
    ref = Ref("doi", doi)
    fetch_doi(store, ref, email=EMAIL)
    meta = tomllib.loads((store.entry(ref) / "meta.toml").read_text())
    assert meta["title"] == "egg: Fast and Extensible Equality Saturation"
    assert meta["authors"][0] == "Max Willsey" and len(meta["authors"]) == 6
    assert (meta["year"], meta["type"], meta["publisher"]) == (2020, "misc", "arXiv")
    assert (meta["vor"]["ra"], meta["vor"]["license"]) == ("DataCite", "CC0-1.0")


def test_fetch_doi_unknown_or_unsupported(tmp_path, web):
    routes, _calls = web
    routes["https://doi.org/doiRA/10.9999/nope"] = (200, b'[{"DOI": "10.9999/nope", "status": "DOI does not exist"}]')
    routes["https://doi.org/doiRA/10.1000/medra"] = ra("10.1000/medra", "mEDRA")
    store = Store(tmp_path / "store")
    with pytest.raises(FetchError, match="DOI does not exist"):
        fetch_doi(store, Ref("doi", "10.9999/nope"), email=EMAIL)
    with pytest.raises(FetchError, match="registered with mEDRA"):
        fetch_doi(store, Ref("doi", "10.1000/medra"), email=EMAIL)
    assert not store.entry(Ref("doi", "10.9999/nope")).exists()


def test_fetch_url_pmlr(tmp_path, web):
    routes, calls = web
    routes[PMLR] = (200, (FIX / "pmlr_landing.html").read_bytes())
    routes[PMLR_PDF] = (200, dated_pdf(["AlphaFormer"]))
    store = Store(tmp_path / "store")
    ref = Ref("url", PMLR)
    assert fetch_url(store, ref, email=None) == ref
    entry = store.entry(ref)
    landing = json.loads((entry / "meta" / "landing-meta.json").read_text())
    assert landing["url"] == PMLR and len(landing["citation"]["citation_author"]) == 5
    meta = tomllib.loads((entry / "meta.toml").read_text())
    assert meta["id"] == f"url:{PMLR}"
    assert meta["title"] == "AlphaFormer: End-to-End Symbolic Regression of Alpha Factors with Transformers"
    assert meta["authors"] == ["Haotong Huang", "Jie Peng", "Zezhen Ding", "Pingzhi Li", "Tianlong Chen"]
    assert (meta["year"], meta["type"], meta["venue"], meta["pages"], meta["publisher"], meta["url"]) == \
        (2026, "inproceedings", "Third Conference on Parsimony and Learning", "61--82", "PMLR", PMLR)
    assert meta["landing"]["pdf_url"] == PMLR_PDF and "doi" not in meta
    assert (entry / "paper.md").exists()
    source = (entry / "SOURCE.md").read_text()
    assert f"- landing page: {PMLR}" in source
    assert f"- `paper.pdf`: {PMLR_PDF}, " in source and "created 2021-01-04" in source
    assert "(`citation_*` meta tags)" in source and "fidelity: lossy" in source
    n = len(calls)
    fetch_url(store, ref, email=None)
    assert len(calls) == n and (entry / "SOURCE.md").read_text() == source


def test_fetch_url_serving_a_pdf_needs_meta(tmp_path, web):
    routes, _calls = web
    url = "https://example.org/paper.pdf"
    routes[url] = (200, make_pdf(["A paper"]))
    store = Store(tmp_path / "store")
    ref = Ref("url", url)
    with pytest.raises(FetchError, match="needs title, authors, year .*--meta"):
        fetch_url(store, ref, email=None)
    assert not (store.entry(ref) / "paper.pdf").exists()
    fetch_url(store, ref, email=None, manual={"title": "A Paper", "authors": ["Ada Lovelace"], "year": 1843})
    meta = tomllib.loads((store.entry(ref) / "meta.toml").read_text())
    assert (meta["title"], meta["authors"], meta["year"], meta["url"]) == ("A Paper", ["Ada Lovelace"], 1843, url)
    assert (store.entry(ref) / "paper.md").exists()


def test_fetch_url_with_doi_paywall_and_late_email(tmp_path, web):
    routes, calls = web
    url = "https://dl.example.org/doi/10.1145/3434304"
    pdf_url = "https://dl.example.org/doi/pdf/10.1145/3434304"
    page = f"""<html><head>
<meta name="citation_title" content="egg: Fast and Extensible Equality Saturation">
<meta name="citation_author" content="Willsey, Max"><meta name="citation_author" content="Nandi, Chandrakana">
<meta name="citation_author" content="Wang, Yisu Remy"><meta name="citation_author" content="Flatt, Oliver">
<meta name="citation_author" content="Tatlock, Zachary"><meta name="citation_author" content="Panchekha, Pavel">
<meta name="citation_date" content="2021"><meta name="citation_doi" content="doi:{EGG}">
<meta name="citation_pdf_url" content="{pdf_url}"></head><body></body></html>"""
    routes[url] = (200, page.encode())
    routes[pdf_url] = (403, b"<html>log in</html>")
    store = Store(tmp_path / "store")
    ref = Ref("url", url)
    fetch_url(store, ref, email=None)
    entry = store.entry(ref)
    meta = tomllib.loads((entry / "meta.toml").read_text())
    assert meta["authors"][0] == "Max Willsey" and meta["doi"] == EGG and "vor" not in meta
    state = json.loads((entry / ".fetch.json").read_text())
    assert state["unavailable"]["vor"].startswith("no email configured")
    assert "HTTP 403" in state["unavailable"]["pdf"]
    source = (entry / "SOURCE.md").read_text()
    assert "pdf: not available" in source and f"published version {EGG}: not fetched (no email" in source

    routes[f"https://doi.org/doiRA/{EGG}"] = ra(EGG, "Crossref")
    routes[crossref(EGG)] = (200, (FIX / "crossref_egg.json").read_bytes())
    n = len(calls)
    fetch_url(store, ref, email=EMAIL)
    assert [c[0] for c in calls[n:]] == [f"https://doi.org/doiRA/{EGG}", crossref(EGG)]  # the paywall is not retried
    meta = tomllib.loads((entry / "meta.toml").read_text())
    assert meta["title"] == "egg: Fast and Extensible Equality Saturation"  # the landing page's own title
    assert (meta["type"], meta["venue"], meta["year"], meta["vor"]["ra"]) == \
        ("article", "Proceedings of the ACM on Programming Languages", 2021, "Crossref")
    assert "vor" not in json.loads((entry / ".fetch.json").read_text())["unavailable"]


def test_arxiv_title_candidates(web):
    routes, calls = web
    url = "https://export.arxiv.org/api/query?" + urlencode(
        {"search_query": "ti:AlphaPROBE AND ti:Alpha AND ti:Mining", "start": 0, "max_results": 5})
    routes[url] = (200, (FIX / "arxiv_search.atom").read_bytes())
    found = arxiv_title_candidates('  AlphaPROBE "Alpha Mining" ')
    assert calls[0][0] == url
    assert found == [{"id": "2602.11917", "version": 1,
                      "title": "AlphaPROBE: Alpha Mining via Principled Retrieval and On-graph biased evolution",
                      "authors": ["Taian Guo", "Haiyang Shen", "Junyu Luo", "Binqi Chen", "Hongjun Ding",
                                  "Jinsheng Huang", "Luchen Liu", "Yun Ma", "Ming Zhang"],
                      "year": 2026}]


def test_suggest(tmp_path, web, monkeypatch):
    routes, calls = web
    monkeypatch.setenv("OPENALEX_API_KEY", "k1")
    title = "AlphaFormer: End-to-End Symbolic Regression of Alpha Factors with Transformers"
    meta = {"title": title, "authors": ["Haotong Huang", "Jie Peng"], "year": 2026}
    openalex = "https://api.openalex.org/works?" + urlencode({"search": title, "per_page": 5, "api_key": "k1"})
    search = "https://api.crossref.org/works?" + urlencode(
        {"query.bibliographic": f"{title} Huang 2026", "rows": 5, "mailto": EMAIL})
    dblp = "https://dblp.org/search/publ/api?" + urlencode({"q": title, "format": "json", "h": 5})
    routes[openalex] = (200, (FIX / "openalex_search.json").read_bytes())
    routes[search] = (200, (FIX / "crossref_search.json").read_bytes())
    with pytest.raises(FetchError, match="no email"):
        suggest(meta, email=None)

    found = suggest(meta, email=EMAIL)
    assert [c[0] for c in calls] == [openalex, search]
    best = found[0]
    assert (best["source"], best["title"], best["year"], best["doi"]) == ("openalex", title, 2026, None)
    assert best["authors"][0] == "Haotong Huang" and best["score"] == 1.2
    second = found[1]
    assert second["source"] == "crossref" and second["doi"] == "10.52202/068431-0746" and second["score"] < 1
    assert [c["score"] for c in found] == sorted((c["score"] for c in found), reverse=True)

    routes[dblp] = (202, b"<!doctype html><html>Making sure you're not a bot!</html>")
    with pytest.raises(FetchError, match="bot check"):
        suggest(meta, email=EMAIL, dblp=True)
    routes[dblp] = (200, (FIX / "dblp_search.json").read_bytes())
    hit = next(c for c in suggest(meta, email=EMAIL, dblp=True) if c["source"] == "dblp")
    assert hit["title"] == "AlphaPROBE: Alpha Mining via Principled Retrieval and On-graph biased evolution"
    assert hit["authors"][2] == "Junyu Luo" and hit["year"] == 2026 and hit["venue"] == "CoRR"
    assert not list(tmp_path.iterdir())  # print-only: nothing written


def test_fetch_url_unreachable_host_uses_meta_and_pdf(tmp_path, monkeypatch):
    def down(url, lane, **kw):
        raise httpx.ConnectError("[Errno 8] nodename nor servname provided, or not known")

    monkeypatch.setattr(net, "get", down)
    store, ref = Store(tmp_path / "store"), Ref("url", "http://www.tac.mta.ca/tac/reprints/articles/15/tr15.pdf")
    with pytest.raises(FetchError, match="--meta"):
        fetch_url(store, ref, email=EMAIL)
    pdf = tmp_path / "tr15.pdf"
    pdf.write_bytes(make_pdf(["Diagonal arguments"]))
    manual = {"title": "Diagonal arguments and cartesian closed categories", "authors": ["F. William Lawvere"],
              "year": 1969}
    fetch_url(store, ref, email=EMAIL, pdf=pdf, manual=manual)
    meta = tomllib.loads((store.entry(ref) / "meta.toml").read_text())
    assert (meta["title"], meta["year"]) == (manual["title"], 1969)
    assert (store.entry(ref) / "paper.pdf").exists()
    assert "landing" in json.loads((store.entry(ref) / ".fetch.json").read_text())["unavailable"]
