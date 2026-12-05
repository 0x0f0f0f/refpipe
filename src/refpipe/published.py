"""DOI, SSRN and landing-page (`url:`) entries; arXiv title search and print-only `meta suggest`.

Metadata comes from the DOI's registration agency (`doi.org/doiRA` -> Crossref or DataCite JSON) or from the
landing page's Highwire `citation_*` meta tags; an optional PDF (the owner's copy, or `citation_pdf_url`) is
kept as `paper.pdf` and converted to `paper.md`. `fetch.derive_meta` turns the raw files into meta.toml.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import tomllib
import unicodedata
from pathlib import Path
from urllib.parse import urlencode

import httpx
from lxml import etree
from lxml import html as lxml_html

from . import net
from .convert import PDF_COMMAND, XBERG_VERSION, ConvertError, pdf_to_markdown
from .fetch import (
    ATOM,
    MANUAL_REQUIRED,
    MB,
    PDF_CAP,
    STATE,
    XML,
    FetchError,
    _today,
    _ws,
    crossref_fields,
    fetch_vor,
    landing_fields,
    merge_manual,
    pdf_facts,
    try_vor,
    vor_record,
    write_meta,
)
from .ids import Ref, sha256_file
from .notes import surname
from .store import Store, atomic_write

LANDING = "landing-meta.json"
DBLP_SUFFIX_RE = re.compile(r"\s+\d{4}$")  # dblp's homonym number: "Junyu Luo 0002"
NO_EMAIL_HINT = "no email configured: set REFPIPE_EMAIL, config `email` or git user.email"


def fetch_doi(store: Store, ref: Ref, *, email: str | None, pdf: Path | None = None,
              manual: dict | None = None) -> Ref:
    """Add a `doi:` or `ssrn:` entry (SSRN as DOI 10.2139/ssrn.<n>): its Crossref or DataCite record, an optional
    owner PDF converted to Markdown, `manual` overrides; SOURCE.md and meta.toml. Idempotent."""
    if ref.kind not in ("doi", "ssrn"):
        raise FetchError(f"{ref}: not a DOI or SSRN id")
    doi = ref.key if ref.kind == "doi" else f"10.2139/ssrn.{ref.key}"
    entry = store.entry(ref)
    state = _state(entry)
    if vor_record(entry / "meta", doi) is None:
        name, url = fetch_vor(entry / "meta", doi, email)
        state["files"][f"meta/{name}"] = {"url": url, "fetched": _today()}
        _save(entry, state)
    _finish(entry, ref, state, pdf, manual)
    return ref


def fetch_url(store: Store, ref: Ref, *, email: str | None, pdf: Path | None = None,
              manual: dict | None = None) -> Ref:
    """Add a `url:` entry (DOI-less proceedings such as PMLR): the landing page's `citation_*` tags, the PDF from
    `citation_pdf_url` (or the owner's `pdf`), the record of `citation_doi` if any. A landing URL that serves a
    PDF needs title, authors and year in `manual`. Idempotent."""
    if ref.kind != "url":
        raise FetchError(f"{ref}: not a landing-page URL")
    entry = store.entry(ref)
    state = _state(entry)
    if not (entry / "meta" / LANDING).exists():
        try:
            resp = net.get(ref.key, "landing", email=email)
            failure = None if resp.status_code == 200 else f"HTTP {resp.status_code}"
        except httpx.HTTPError as exc:  # host gone or DNS failing: --meta and --pdf can still make the entry
            resp, failure = None, f"{type(exc).__name__}: {exc}"
        if failure:
            if not all((manual or {}).get(k) for k in MANUAL_REQUIRED):
                raise FetchError(f"{ref.key}: {failure}; pass --meta title=... authors=... year=... (and --pdf)")
            merge_manual(entry, manual, f"{ref.key} (unreachable)", MANUAL_REQUIRED)
            atomic_write(entry / "meta" / LANDING, json.dumps(
                {"url": ref.key, "citation": {}, "unreachable": failure}, indent=1, sort_keys=True) + "\n")
            state["unavailable"]["landing"] = f"{ref.key}: {failure}; metadata from --meta"
            _save(entry, state)
            _finish(entry, ref, state, pdf, manual)
            return ref
        if resp.content.startswith(b"%PDF"):
            if len(resp.content) > PDF_CAP:
                raise FetchError(f"{ref.key}: PDF over {PDF_CAP // MB} MB")
            merge_manual(entry, manual or {}, f"{ref.key} (a PDF, so no citation_* tags)", MANUAL_REQUIRED)
            if pdf is None:
                atomic_write(entry / "paper.pdf", resp.content)
                state["files"]["paper.pdf"] = {"url": ref.key, "fetched": _today()}
            landing = {"url": ref.key, "pdf": True, "citation": {}}
        else:
            landing = {"url": ref.key, "citation": citation_meta(resp.content)}
        atomic_write(entry / "meta" / LANDING, json.dumps(landing, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
        state["files"][f"meta/{LANDING}"] = {"url": ref.key, "fetched": _today()}
        _save(entry, state)
    fields = landing_fields(json.loads((entry / "meta" / LANDING).read_text()))
    pdf_url = fields.get("pdf_url")
    if pdf is None and pdf_url and not (entry / "paper.pdf").exists() and "pdf" not in state["unavailable"]:
        resp = net.get(pdf_url, "landing", email=email)
        body = resp.content
        if resp.status_code == 200 and body.startswith(b"%PDF") and len(body) <= PDF_CAP:
            atomic_write(entry / "paper.pdf", body)
            state["files"]["paper.pdf"] = {"url": pdf_url, "fetched": _today()}
        else:  # paywalls answer with a login page; the metadata entry stands without the full text
            state["unavailable"]["pdf"] = (f"{pdf_url}: HTTP {resp.status_code}, {len(body)} bytes, not a PDF "
                                           f"(or over {PDF_CAP // MB} MB); pass --pdf with your copy")
        _save(entry, state)
    if doi := fields.get("doi"):
        try_vor(entry / "meta", doi, email, state)
        _save(entry, state)
    _finish(entry, ref, state, pdf, manual)
    return ref


def citation_meta(page: bytes) -> dict[str, list[str]]:
    """Highwire `citation_*` meta tags of an HTML page: {name: [values in page order]}."""
    out: dict[str, list[str]] = {}
    try:
        doc = lxml_html.document_fromstring(page)
    except (etree.ParserError, ValueError):
        return out
    for m in doc.xpath("//meta[@name][@content]"):
        name = m.get("name").strip().lower()
        if name.startswith("citation_") and (value := _ws(m.get("content"))):
            out.setdefault(name, []).append(value)
    return out


def _finish(entry: Path, ref: Ref, state: dict, pdf: Path | None, manual: dict | None) -> None:
    if manual:
        merge_manual(entry, manual, str(ref))
    if pdf is not None:
        _owner_pdf(entry, pdf, state)
    if (entry / "paper.pdf").exists() and not (entry / "paper.md").exists() and "md" not in state["unavailable"]:
        try:
            md, pages = pdf_to_markdown(entry / "paper.pdf")
            atomic_write(entry / "paper.md", md)
            state["files"]["paper.md"] = {"url": "paper.pdf", "fetched": _today(), "pages": pages}
        except ConvertError as e:
            state["unavailable"]["md"] = f"xberg {XBERG_VERSION}: {e}"
        _save(entry, state)
    meta = write_meta(entry)
    atomic_write(entry / "SOURCE.md", _source(ref, entry, state, meta))


def _owner_pdf(entry: Path, pdf: Path, state: dict) -> None:
    with pdf.open("rb") as fh:
        if fh.read(4) != b"%PDF":
            raise FetchError(f"{pdf}: not a PDF")
    dest = entry / "paper.pdf"
    if dest.exists() and sha256_file(dest) == sha256_file(pdf):
        return
    atomic_write(dest, pdf.read_bytes())
    (entry / "paper.md").unlink(missing_ok=True)  # derived from the PDF it replaces
    state["files"].pop("paper.md", None)
    state["unavailable"].pop("md", None)
    state["unavailable"].pop("pdf", None)
    state["files"]["paper.pdf"] = {"url": f"owner-supplied ({pdf.name})", "fetched": _today()}
    _save(entry, state)


def _state(entry: Path) -> dict:
    state = json.loads((entry / STATE).read_text()) if (entry / STATE).exists() else {}
    state.setdefault("files", {})
    state.setdefault("unavailable", {})
    return state


def _save(entry: Path, state: dict) -> None:
    atomic_write(entry / STATE, json.dumps(state, indent=1, sort_keys=True))


def _source(ref: Ref, entry: Path, state: dict, meta: dict) -> str:
    files, gone = state["files"], state["unavailable"]
    vor = meta.get("vor")
    lines = [f"# Source: {ref}", ""]
    if ref.kind == "url":
        lines.append(f"- landing page: {ref.key}")
    if ref.kind == "ssrn":
        lines.append(f"- SSRN: {ref.url}")
    if vor:
        lines.append(f"- DOI: {vor['doi']} (https://doi.org/{vor['doi']}), registration agency {vor['ra']}")
    lines += [f"- title: {meta['title']}", "", "## Metadata", ""]
    for name in ("crossref.json", "datacite.json", LANDING):
        if (entry / "meta" / name).exists():
            info = files.get(f"meta/{name}", {})
            what = " (`citation_*` meta tags)" if name == LANDING else ""
            lines.append(f"- `meta/{name}`: {info.get('url', 'unknown URL')}{what}, fetched {info.get('fetched', '?')}")
    if (entry / "meta" / "manual.toml").exists():
        keys = sorted(tomllib.loads((entry / "meta" / "manual.toml").read_text()))
        lines.append(f"- `meta/manual.toml`: owner-supplied, overrides every other source: {', '.join(keys)}")
    if "vor" in gone:
        lines.append(f"- published version {meta.get('landing', {}).get('doi', '')}: not fetched ({gone['vor']})")
    for doi in (vor or {}).get("preprints", []):
        lines.append(f"- preprint named by the {vor['ra']} record: {doi} (not added; add it as its own entry)")
    lines += ["", "## Layers", ""]
    if (entry / "paper.pdf").exists():
        info = files.get("paper.pdf", {})
        lines.append(f"- `paper.pdf`: {info.get('url', 'unknown origin')}, {pdf_facts(entry / 'paper.pdf')}, "
                     f"fetched {info.get('fetched', '?')}")
    if (entry / "paper.md").exists():
        lines.append(f"- `paper.md`: `{PDF_COMMAND}` (xberg {XBERG_VERSION}); one `<!-- PAGE n -->` marker per page")
    for layer, reason in sorted(gone.items()):
        if layer != "vor":
            lines.append(f"- {layer}: not available ({reason})")
    if not (entry / "paper.pdf").exists() and "pdf" not in gone:
        lines.append("- no PDF: pass --pdf with your copy to add the full text")
    lines += ["", "## Equations", ""]
    if (entry / "paper.pdf").exists():
        lines.append("- fidelity: lossy (PDF text extraction; check formulas against the rendered page)")
    else:
        lines.append("- fidelity: none (metadata only)")
    lines.append("")
    return "\n".join(lines)


# --- title search and meta suggest (print-only; nothing is cached) ---


def arxiv_title_candidates(query: str, *, email: str | None = None, n: int = 5) -> list[dict]:
    """arXiv papers whose title has every word of `query`: [{id, version, title, authors, year}]."""
    words = re.findall(r"[^\W_]+", query)
    if not words:
        raise FetchError("empty title query")
    url = "https://export.arxiv.org/api/query?" + urlencode(
        {"search_query": " AND ".join(f"ti:{w}" for w in words), "start": 0, "max_results": n})
    resp = net.get(url, "arxiv", email=email)
    if resp.status_code != 200:
        raise FetchError(f"{url}: HTTP {resp.status_code}")
    try:
        root = etree.fromstring(resp.content, XML)
    except etree.XMLSyntaxError as e:
        raise FetchError(f"{url}: unreadable arXiv API response: {e}") from e
    out = []
    for e in root.iter(f"{ATOM}entry"):
        if not (m := re.search(r"/abs/(.+)v(\d+)$", (e.findtext(f"{ATOM}id") or "").strip())):
            continue  # the API reports query errors as an entry with an api/errors id
        published = e.findtext(f"{ATOM}published") or ""
        out.append({"id": m[1], "version": int(m[2]), "title": _ws(e.findtext(f"{ATOM}title")),
                    "authors": [_ws(a.findtext(f"{ATOM}name")) for a in e.iter(f"{ATOM}author")],
                    "year": int(published[:4]) if published[:4].isdigit() else None})
    return out


def suggest(meta: dict, *, email: str | None, dblp: bool = False) -> list[dict]:
    """Candidate published versions of `meta` from OpenAlex and Crossref search (and dblp with `dblp=True`),
    best first: [{source, title, authors, year, venue, doi, score}]. Never writes anything."""
    if not email:
        raise FetchError(f"{NO_EMAIL_HINT}; meta suggest queries Crossref and OpenAlex")
    title = meta["title"]
    authors, year = meta.get("authors") or [], meta.get("year")
    first = surname(authors[0]) if authors else ""
    found = _openalex(title, email) + _crossref_search(" ".join(str(p) for p in (title, first, year) if p), email)
    if dblp:
        found += _dblp(title, email)
    for c in found:
        c["score"] = _score(title, first, year, c)
    return sorted(found, key=lambda c: -c["score"])


def _openalex(title: str, email: str) -> list[dict]:
    params = {"search": title, "per_page": 5}
    if key := os.environ.get("OPENALEX_API_KEY"):
        params["api_key"] = key
    url = "https://api.openalex.org/works?" + urlencode(params)
    data = _get_json(url, "openalex", email, "OpenAlex")
    out = []
    for w in data.get("results", []):
        source = ((w.get("primary_location") or {}).get("source") or {})
        out.append({"source": "openalex", "title": _ws(w.get("display_name") or w.get("title")),
                    "authors": [a["author"]["display_name"] for a in w.get("authorships", [])
                                if (a.get("author") or {}).get("display_name")],
                    "year": w.get("publication_year"), "venue": source.get("display_name"),
                    "doi": (w.get("doi") or "").removeprefix("https://doi.org/").lower() or None})
    return out


def _crossref_search(query: str, email: str) -> list[dict]:
    url = "https://api.crossref.org/works?" + urlencode({"query.bibliographic": query, "rows": 5, "mailto": email})
    data = _get_json(url, "crossref", email, "Crossref")
    out = []
    for m in (data.get("message") or {}).get("items", []):
        f = crossref_fields(m)
        out.append({"source": "crossref", "title": f.get("title"), "authors": f.get("authors", []),
                    "year": int(f["issued"][:4]) if f.get("issued") else None, "venue": f.get("venue"),
                    "doi": f.get("doi")})
    return out


def _dblp(title: str, email: str) -> list[dict]:
    url = "https://dblp.org/search/publ/api?" + urlencode({"q": title, "format": "json", "h": 5})
    resp = net.get(url, "dblp", email=email)
    if resp.status_code == 202 or resp.content.lstrip()[:1] == b"<":
        raise FetchError(f"{url}: dblp answered HTTP {resp.status_code} with its bot check (an Anubis "
                         "proof-of-work page) instead of JSON; dblp blocks non-browser clients, run without --dblp")
    if resp.status_code != 200:
        raise FetchError(f"{url}: HTTP {resp.status_code}")
    try:
        hits = json.loads(resp.content)["result"]["hits"].get("hit", [])
    except (ValueError, KeyError, TypeError) as e:
        raise FetchError(f"{url}: unreadable dblp response: {e}") from e
    out = []
    for h in hits:
        info = h.get("info", {})
        people = (info.get("authors") or {}).get("author", [])
        people = [people] if isinstance(people, dict) else people
        year = info.get("year")
        out.append({"source": "dblp", "title": _ws((info.get("title") or "").removesuffix(".")),
                    "authors": [DBLP_SUFFIX_RE.sub("", p.get("text", "")) for p in people],
                    "year": int(year) if str(year).isdigit() else None, "venue": info.get("venue"),
                    "doi": (info.get("doi") or "").lower() or None})
    return out


def _get_json(url: str, lane: str, email: str, who: str) -> dict:
    resp = net.get(url, lane, email=email)
    if resp.status_code != 200:
        raise FetchError(f"{who} search failed: {url}: HTTP {resp.status_code}")
    try:
        data = json.loads(resp.content)
    except ValueError as e:
        raise FetchError(f"{who} search failed: {url}: not JSON: {e}") from e
    return data if isinstance(data, dict) else {}


def _score(title: str, first: str, year: int | None, c: dict) -> float:
    """difflib title ratio, plus 0.1 each when the first author's surname and the year agree."""
    ratio = difflib.SequenceMatcher(None, _norm(title), _norm(c.get("title") or "")).ratio()
    names = c.get("authors") or []
    same_author = bool(first and names and _norm(surname(names[0])) == _norm(first))
    same_year = bool(year and c.get("year") == year)
    return round(ratio + 0.1 * same_author + 0.1 * same_year, 3)


def _norm(s: str) -> str:
    s = "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))
    return " ".join(re.findall(r"\w+", s.casefold()))
