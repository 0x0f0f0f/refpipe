"""Fetch arXiv papers and add owner PDFs into the store: layers, SOURCE.md provenance and meta.toml.

meta.toml is derived offline from the raw files in `entry/meta/` (arXiv atom + arXivRaw, crossref.json,
datacite.json, landing-meta.json, manual.toml); see `derive_meta`.
"""

from __future__ import annotations

import email.utils
import gzip
import hashlib
import io
import json
import re
import tarfile
import tomllib
import zlib
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote, unquote, urlencode

import tomlkit
import xberg
from lxml import etree

from . import net
from .convert import PDF_COMMAND, XBERG_VERSION, ConvertError, html_to_markdown, pdf_to_markdown
from .ids import DOI_RE, Ref, sha256_file
from .store import Store, atomic_dir, atomic_write

ARXIV_LAYERS = ("src", "html", "md", "pdf", "alphaxiv")
MB = 1024 * 1024
SRC_FILTER_BYTES = 50 * MB  # larger e-prints keep only SRC_KEEP members
SRC_KEEP = (".tex", ".bib", ".bbl", ".sty", ".cls")
PDF_CAP = 100 * MB
HTML_MIN = 10_000
ALPHAXIV_MIN = 3_000
STATE = ".fetch.json"  # per version: layer URLs and dates, PDF-only flag, layers checked and unavailable

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"
RAW = "{http://arxiv.org/OAI/arXivRaw/}"
OAI = "{http://www.openarchives.org/OAI/2.0/}"
XML = etree.XMLParser(resolve_entities=False, no_network=True)

INPUT_RE = re.compile(r"\\(?:input|include)\s*\{([^}]*)\}")
COMMENT_RE = re.compile(r"(?<!\\)%.*")
CC_RE = re.compile(r"creativecommons\.org/licenses/([a-z-]+)/(\d\.\d)")
LICENSES = {
    "creativecommons.org/publicdomain/zero/1.0": "CC0-1.0",
    "arxiv.org/licenses/nonexclusive-distrib/1.0": "LicenseRef-arXiv-nonexclusive",
}
MANUAL_REQUIRED = ("title", "authors", "year")
ARXIV_DOI_PREFIX = "10.48550/"  # arXiv's own DOIs, never a published version
NO_EMAIL = "no email configured"
CREATION_RE = re.compile(rb"/CreationDate\s*\(D:(\d{4})(\d{2})?(\d{2})?")
XMP_CREATE_RE = re.compile(rb"<xmp:CreateDate>\s*(\d{4}(?:-\d{2}){0,2})")
PAGES_RE = re.compile(r"\s*[-–—]+\s*")

# meta.toml top-level fields, in order; manual.toml keys override them all.
TOP_FIELDS = ("title", "authors", "year", "type", "venue", "volume", "number", "pages", "publisher", "isbn", "doi",
              "url")
# What a published version (VoR) supplies on top of the preprint or landing page: merge rules, MetadataSources §4.3.
PUBLISHED_FIELDS = ("type", "venue", "volume", "number", "pages", "publisher", "isbn")
# Crossref `type` -> BibTeX entry type; anything else is misc.
CROSSREF_TYPES = {
    "journal-article": "article", "proceedings-article": "inproceedings", "posted-content": "misc",
    "book": "book", "monograph": "book", "edited-book": "book", "reference-book": "book",
    "book-chapter": "incollection", "book-section": "incollection", "book-part": "incollection",
    "dissertation": "phdthesis", "report": "techreport", "report-component": "techreport",
}
# DataCite `types.resourceTypeGeneral` -> BibTeX entry type; anything else is misc.
DATACITE_TYPES = {
    "JournalArticle": "article", "ConferencePaper": "inproceedings", "Preprint": "misc", "Book": "book",
    "BookChapter": "incollection", "Dissertation": "phdthesis", "Report": "techreport", "Software": "software",
}
VOR_FILES = ("crossref.json", "datacite.json")


class FetchError(Exception):
    pass


def fetch_arxiv(store: Store, ref: Ref, *, layers: Iterable[str], email: str | None) -> Ref:
    """Fetch `layers` of an arXiv paper into `entry/v<N>/`; idempotent. Returns the ref at the version used."""
    want = set(layers)
    if unknown := want - set(ARXIV_LAYERS):
        raise FetchError(f"unknown layers {sorted(unknown)}; choose from {ARXIV_LAYERS}")

    def get(url: str, lane: str = "arxiv"):
        return net.get(url, lane, email=email)

    entry = store.entry(ref)
    versions = _ensure_metadata(entry, ref, get)
    v = ref.version or max(versions)
    if v not in versions:
        raise FetchError(f"arXiv {ref.key}v{v} does not exist; arXiv lists v1..v{max(versions)}")
    if versions[v]["size"] == "0kb" or versions[v].get("source_type") == "I":
        raise FetchError(f"arXiv {ref.key}v{v} is a withdrawal notice; pin an earlier version")
    ref = ref.at(v)
    d = store.layers(ref)
    d.mkdir(parents=True, exist_ok=True)
    state = json.loads((d / STATE).read_text()) if (d / STATE).exists() else {}
    state.setdefault("files", {})
    state.setdefault("unavailable", {})
    urls = _urls(ref)

    def record(name: str, url: str, **extra) -> None:
        state["files"][name] = {"url": url, "fetched": _today(), **extra}
        atomic_write(d / STATE, json.dumps(state, indent=1, sort_keys=True))

    def unavailable(layer: str, reason: str) -> None:
        state["unavailable"][layer] = reason
        atomic_write(d / STATE, json.dumps(state, indent=1, sort_keys=True))

    def save() -> None:
        atomic_write(d / STATE, json.dumps(state, indent=1, sort_keys=True))

    has_src = (d / "src").is_dir() or (state.get("pdf_only") and (d / "paper.pdf").exists()) \
        or (state.get("ps_only") and (d / "paper.ps").exists())
    if "src" in want and not has_src:
        resp = get(urls["src"])
        if resp.status_code != 200:
            raise FetchError(f"{urls['src']}: HTTP {resp.status_code}")
        data = resp.content
        if data.startswith(b"%PDF"):
            if len(data) > PDF_CAP:
                raise FetchError(f"{urls['src']}: PDF over {PDF_CAP // MB} MB")
            atomic_write(d / "paper.pdf", data)
            state["pdf_only"] = True
            record("paper.pdf", urls["src"])
        elif (ps := _postscript(data)) is not None:  # pre-2000s papers: a single (gzipped) PostScript file
            atomic_write(d / "paper.ps", ps)
            state["ps_only"] = True
            record("paper.ps", urls["src"])
        else:
            with atomic_dir(d / "src") as tmp:
                kind = _unpack(data, tmp, urls["src"])
            record("src/", urls["src"], format=kind, download_bytes=len(data))
    pdf_only, ps_only = bool(state.get("pdf_only")), bool(state.get("ps_only"))

    if want & {"html", "md"} and not (pdf_only or ps_only) and not (d / "paper.html").exists() \
            and "html" not in state["unavailable"]:
        tried = []
        # ar5iv keeps one snapshot per paper (no version), so it only stands in for the latest version
        for url in (urls["html"], urls["ar5iv"]) if v == max(versions) else (urls["html"],):
            resp = get(url)
            if resp.status_code not in (200, 404):
                raise FetchError(f"{url}: HTTP {resp.status_code}")
            body = resp.content
            if resp.status_code == 200 and len(body) > HTML_MIN and b"<math" in body and b"No HTML for" not in body:
                atomic_write(d / "paper.html", body)
                record("paper.html", url)
                break
            tried.append(f"{url} HTTP {resp.status_code}, {len(body)} bytes")
        else:
            unavailable("html", "failed the render check: " + "; ".join(tried))

    if "pdf" in want and not (d / "paper.pdf").exists():
        resp = get(urls["pdf"])
        if resp.status_code != 200 or not resp.content.startswith(b"%PDF"):
            raise FetchError(f"{urls['pdf']}: HTTP {resp.status_code}, not a PDF")
        if len(resp.content) > PDF_CAP:
            raise FetchError(f"{urls['pdf']}: PDF over {PDF_CAP // MB} MB")
        atomic_write(d / "paper.pdf", resp.content)
        record("paper.pdf", urls["pdf"])

    if "alphaxiv" in want and not (d / "alphaxiv.md").exists() and "alphaxiv" not in state["unavailable"]:
        resp = get(urls["alphaxiv"], "alphaxiv")
        if resp.status_code not in (200, 404):
            raise FetchError(f"{urls['alphaxiv']}: HTTP {resp.status_code}")
        body = resp.content
        head = body.lstrip()[:16].lower()
        if resp.status_code == 200 and len(body) > ALPHAXIV_MIN and not head.startswith((b"<!doctype", b"<html", b"{")):
            atomic_write(d / "alphaxiv.md", body)
            record("alphaxiv.md", urls["alphaxiv"])
        else:
            unavailable("alphaxiv", f"HTTP {resp.status_code}, {len(body)} bytes, not Markdown")

    if "md" in want and not (d / "paper.md").exists() and "md" not in state["unavailable"]:
        try:
            if (d / "paper.html").exists():
                md, n_math = html_to_markdown((d / "paper.html").read_bytes())
                atomic_write(d / "paper.md", md)
                record("paper.md", "paper.html", xberg=XBERG_VERSION, math=n_math)
            elif pdf_only:
                md, pages = pdf_to_markdown(d / "paper.pdf")
                atomic_write(d / "paper.md", md)
                record("paper.md", "paper.pdf", xberg=XBERG_VERSION, pages=pages)
            elif ps_only:
                unavailable("md", "PostScript-only e-print; xberg does not convert PostScript")
        except ConvertError as e:  # the other layers stand; paper.md is kept only when conversion is exact
            unavailable("md", f"xberg {XBERG_VERSION}: {e}")

    # The published version, if the authors asserted one: fetched once; never aborts the arXiv fetch.
    if doi := _atom_doi(_atom_entry((entry / "meta" / "metadata.atom").read_bytes(), ref.key)):
        try_vor(entry / "meta", doi, email, state)
        save()

    meta = write_meta(entry)
    atomic_write(d / "SOURCE.md", _arxiv_source(ref, d, state, meta, versions))
    return ref


def add_file(store: Store, pdf: Path, manual: dict) -> Ref:
    """Add an owner-supplied PDF (paper or book) with user-supplied metadata; idempotent."""
    with pdf.open("rb") as fh:
        if fh.read(4) != b"%PDF":
            raise FetchError(f"{pdf}: not a PDF")
    ref = Ref("file", sha256_file(pdf))
    entry = store.entry(ref)
    merge_manual(entry, manual, str(pdf), MANUAL_REQUIRED)
    if not (entry / "paper.pdf").exists():
        atomic_write(entry / "paper.pdf", pdf.read_bytes())
    if not (entry / "paper.md").exists() or not (entry / "SOURCE.md").exists():
        md, _pages = pdf_to_markdown(entry / "paper.pdf")
        atomic_write(entry / "paper.md", md)
        atomic_write(entry / "SOURCE.md", "\n".join([
            f"# Source: {ref}",
            "",
            f"- `paper.pdf`: owner-supplied ({pdf.name}), {pdf_facts(entry / 'paper.pdf')}",
            f"- `paper.md`: `{PDF_COMMAND}` (xberg {XBERG_VERSION}); one `<!-- PAGE n -->` marker per page",
            "- equations: lossy (PDF text extraction; check formulas against the rendered page)",
            "",
        ]))
    write_meta(entry)
    return ref


def merge_manual(entry: Path, manual: dict, what: str, required: tuple[str, ...] = ()) -> dict:
    """Validate `manual` merged over `entry/meta/manual.toml` and save it if it changed; returns the merged fields."""
    path = entry / "meta" / "manual.toml"
    old = tomllib.loads(path.read_text()) if path.exists() else {}
    merged = old | manual
    if missing := [k for k in required if not merged.get(k)]:
        raise FetchError(f"{what}: metadata needs {', '.join(missing)} (got {sorted(merged) or 'nothing'}); "
                         "pass them with --meta")
    if "authors" in merged and not (isinstance(merged["authors"], list)
                                    and all(isinstance(a, str) for a in merged["authors"])):
        raise FetchError(f"{what}: authors must be a list of full names, got {merged['authors']!r}")
    if "year" in merged and not isinstance(merged["year"], int):
        raise FetchError(f"{what}: year must be an integer, got {merged['year']!r}")
    if merged != old:
        atomic_write(path, tomlkit.dumps(merged))
    return merged


def pdf_facts(pdf: Path) -> str:
    """`N bytes, P pages, sha256 H, created YYYY-MM-DD` for SOURCE.md."""
    data = pdf.read_bytes()
    pages = _page_count(data)
    created = "unknown"
    if m := CREATION_RE.search(data):
        created = "-".join(p.decode() for p in m.groups() if p)
    elif m := XMP_CREATE_RE.search(data):
        created = m[1].decode()
    return (f"{len(data)} bytes, {pages if pages is not None else 'unknown'} pages, "
            f"sha256 {hashlib.sha256(data).hexdigest()}, created {created}")


def _page_count(data: bytes) -> int | None:
    try:
        return xberg.pdf_page_count(data)
    except Exception:  # noqa: BLE001 -- xberg raises its own error classes; SOURCE.md says "unknown pages"
        return None


def write_meta(entry: Path) -> dict:
    """Derive `entry/meta.toml` from the raw files in `entry/meta/` (`derive_meta`); returns the written dict."""
    out = derive_meta(entry)
    atomic_write(entry / "meta.toml", tomlkit.dumps(out))
    return out


def derive_meta(entry: Path) -> dict:
    """meta.toml for any paper entry, offline, from `entry/meta/` (MetadataSources §4.3/§4.4).

    Top level: title, authors (full names), year, type (BibTeX), venue, volume, number, pages, publisher, isbn,
    doi, url; then tables `[arxiv]`, `[vor]` (the published version: an arXiv paper's asserted DOI, or the DOI
    record itself), `[landing]` (citation_* tags) and `[file]` (entry-level paper.pdf). Title and authors come
    from the id's own registry; a VoR supplies type, venue, volume, number, pages, publisher and the year
    (manual > VoR issued > arXiv v1). `meta/manual.toml` overrides everything.
    """
    kind, meta_dir = entry.parent.name, entry / "meta"
    manual = tomllib.loads((meta_dir / "manual.toml").read_text()) if (meta_dir / "manual.toml").exists() else {}
    fields: dict = {}
    tables: dict = {}
    vor = None
    if kind == "arxiv":
        ident, fields, tables["arxiv"] = _arxiv_meta(meta_dir, entry.name)
        if doi := tables["arxiv"].get("doi"):
            vor = vor_record(meta_dir, doi)
    elif kind in ("doi", "ssrn"):
        ref = Ref(kind, unquote(entry.name))
        ident = str(ref)
        vor = vor_record(meta_dir, ref.key if kind == "doi" else f"10.2139/ssrn.{ref.key}")
        if vor:
            fields = {k: vor.get(k) for k in ("title", "authors", "doi")}
        fields["url"] = ref.url
    elif kind == "url":
        landing = json.loads((meta_dir / "landing-meta.json").read_text())
        ident = f"url:{landing['url']}"
        tables["landing"] = landing_fields(landing)
        fields = {k: v for k, v in tables["landing"].items() if k in TOP_FIELDS}
        if doi := fields.get("doi"):
            vor = vor_record(meta_dir, doi)
    elif kind == "file":
        ident = f"file:sha256:{entry.name.removeprefix('sha256-')}"
    else:
        raise FetchError(f"{entry}: not a paper entry")
    if vor:
        tables["vor"] = vor
        fields |= {k: vor[k] for k in PUBLISHED_FIELDS if vor.get(k)}
        if vor.get("issued"):
            fields["year"] = int(vor["issued"][:4])
    fields |= manual
    fields["title"] = _ws(fields.get("title"))
    fields.setdefault("type", "misc")
    if missing := [k for k in MANUAL_REQUIRED if not fields.get(k)]:
        raise FetchError(f"{ident}: the metadata sources give no {', '.join(missing)}; pass them with --meta")
    pdf = entry / "paper.pdf"
    if pdf.exists() and kind != "arxiv":
        data = pdf.read_bytes()
        tables["file"] = _clean({"sha256": hashlib.sha256(data).hexdigest(), "pages": _page_count(data)})
    out = {"schema": 1, "id": ident}
    out |= {k: fields[k] for k in TOP_FIELDS if fields.get(k) not in (None, "", [])}
    out |= {k: v for k, v in fields.items() if k not in TOP_FIELDS and v not in (None, "", [])}
    out |= {k: v for k, v in tables.items() if v}
    return out


def _arxiv_meta(meta_dir: Path, key: str) -> tuple[str, dict, dict]:
    """(id, top-level fields, [arxiv] table) from metadata.atom and oai-arxivraw.xml."""
    atom = _atom_entry((meta_dir / "metadata.atom").read_bytes(), key)
    raw = _raw_record((meta_dir / "oai-arxivraw.xml").read_bytes(), key)
    versions = _raw_versions(raw)
    aid = raw.findtext(f"{RAW}id").strip()
    primary = atom.find(f"{ARXIV}primary_category")
    arxiv = {
        "primary": primary.get("term") if primary is not None else None,
        "categories": [c.get("term") for c in atom.iter(f"{ATOM}category")],
        "license": _spdx(raw.findtext(f"{RAW}license")),
        "journal_ref": _ws(atom.findtext(f"{ARXIV}journal_ref")),
        "doi": _atom_doi(atom),
        "comment": _ws(atom.findtext(f"{ARXIV}comment")),
        "versions": [{"v": n, "date": versions[n]["date"], "size": versions[n]["size"]} for n in sorted(versions)],
    }
    fields = {
        "title": _ws(atom.findtext(f"{ATOM}title")),
        "authors": [_ws(a.findtext(f"{ATOM}name")) for a in atom.iter(f"{ATOM}author")],
        "year": int(versions[min(versions)]["date"][:4]),
        "doi": arxiv["doi"],
        "url": f"https://arxiv.org/abs/{aid}",
    }
    return f"arxiv:{aid}", fields, _clean(arxiv)


def _atom_doi(atom) -> str | None:
    """The DOI the authors asserted on arXiv, lowercased; arXiv's own 10.48550 DOIs are not a published version."""
    doi = (_ws(atom.findtext(f"{ARXIV}doi")) or "").split(" ")[0].lower()
    return doi if doi and not doi.startswith(ARXIV_DOI_PREFIX) else None


# --- published versions: doi.org RA lookup -> Crossref or DataCite ---


def fetch_vor(meta_dir: Path, doi: str, email: str | None) -> tuple[str, str]:
    """Save the Crossref or DataCite record of `doi` as `meta_dir/<crossref|datacite>.json`, routed by
    `doi.org/doiRA`. Returns (file name, URL without the mailto). Crossref abstracts are dropped (not CC0)."""
    if not email:
        raise FetchError(f"{NO_EMAIL}: Crossref and DataCite need your email (REFPIPE_EMAIL, config `email` or "
                         f"git user.email) to look up DOI {doi}")
    path = quote(doi, safe="/")
    ra_url = f"https://doi.org/doiRA/{path}"
    resp = net.get(ra_url, "doi", email=email)
    if resp.status_code != 200:
        raise FetchError(f"{ra_url}: HTTP {resp.status_code}")
    try:
        answer = json.loads(resp.content)[0]
    except (ValueError, IndexError, KeyError) as e:
        raise FetchError(f"{ra_url}: unreadable response: {e}") from e
    ra = answer.get("RA")
    if ra == "Crossref":
        url = f"https://api.crossref.org/works/{path}"
        data = _json(net.get(f"{url}?{urlencode({'mailto': email})}", "crossref", email=email), url)
        if not isinstance(data.get("message"), dict):
            raise FetchError(f"{url}: no Crossref work in the response")
        data["message"].pop("abstract", None)
        name, body = "crossref.json", json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    elif ra == "DataCite":
        url = f"https://api.datacite.org/dois/{path}"
        resp = net.get(url, "datacite", email=email)
        if not isinstance(_json(resp, url).get("data"), dict):
            raise FetchError(f"{url}: no DataCite record in the response")
        name, body = "datacite.json", resp.content
    elif ra:
        raise FetchError(f"DOI {doi} is registered with {ra}; refpipe reads only Crossref and DataCite records, "
                         "pass the metadata with --meta")
    else:
        raise FetchError(f"DOI {doi}: {answer.get('status') or 'unknown to doi.org'}")
    atomic_write(meta_dir / name, body)
    return name, url


def try_vor(meta_dir: Path, doi: str, email: str | None, state: dict) -> None:
    """Fetch a published version's record once, for arXiv and landing-page entries. A failure never aborts the
    entry: its reason goes to `state["unavailable"]["vor"]` (retried only when an email was missing before)."""
    if vor_record(meta_dir, doi) is not None:
        return
    previous = state["unavailable"].get("vor")
    if previous and not (email and previous.startswith(NO_EMAIL)):
        return
    try:
        name, url = fetch_vor(meta_dir, doi, email)
    except FetchError as e:
        state["unavailable"]["vor"] = str(e)
        return
    state["unavailable"].pop("vor", None)
    state["files"][f"meta/{name}"] = {"url": url, "fetched": _today()}


def vor_record(meta_dir: Path, doi: str) -> dict | None:
    """The `[vor]` table from `meta_dir`'s Crossref or DataCite record of `doi`, or None."""
    for name in VOR_FILES:
        if (path := meta_dir / name).exists():
            data = json.loads(path.read_text())
            rec = crossref_fields(data["message"]) if name == "crossref.json" else datacite_fields(data["data"])
            if rec.get("doi") == doi.lower():
                return rec
    return None


def crossref_fields(m: dict) -> dict:
    """Bibliographic fields of one Crossref work (`message`)."""
    ctype = m.get("type")
    venue = _first(m.get("container-title")) or (m.get("group-title") if ctype == "posted-content" else None)
    license_url = next((x.get("URL") for x in m.get("license", []) if x.get("content-version") == "vor"), None)
    issued = next((d for k in ("issued", "published", "published-print", "published-online", "posted")
                   if (d := _date_parts(m.get(k)))), None)
    return _clean({
        "doi": (m.get("DOI") or "").lower(),
        "ra": "Crossref",
        "type": CROSSREF_TYPES.get(ctype, "misc"),
        "title": _ws(_first(m.get("title"))),
        "authors": [n for a in m.get("author", []) if (n := _ws(_join(a.get("given"), a.get("family")) or a.get("name")))],
        "issued": issued,
        "venue": _ws(venue),
        "venue_short": _ws(_first(m.get("short-container-title"))),
        "volume": m.get("volume"),
        "number": m.get("issue"),
        "pages": _pages(m.get("page")),
        "publisher": _ws(m.get("publisher")),
        "isbn": _first(m.get("ISBN")),
        "license": _spdx(license_url),
        "preprints": [r["id"].lower() for r in m.get("relation", {}).get("has-preprint", [])
                      if r.get("id-type") == "doi" and r.get("id")],
    })


def datacite_fields(d: dict) -> dict:
    """Bibliographic fields of one DataCite record (`data`)."""
    a = d.get("attributes", {})
    cont = a.get("container") or {}
    publisher = a.get("publisher")
    first, last = cont.get("firstPage"), cont.get("lastPage")
    license_url = next((r.get("rightsUri") for r in a.get("rightsList", []) if r.get("rightsUri")), None)
    return _clean({
        "doi": (a.get("doi") or d.get("id") or "").lower(),
        "ra": "DataCite",
        "type": DATACITE_TYPES.get((a.get("types") or {}).get("resourceTypeGeneral"), "misc"),
        "title": _ws(_first([t.get("title") for t in a.get("titles", [])])),
        "authors": [n for c in a.get("creators", [])
                    if (n := _ws(_join(c.get("givenName"), c.get("familyName")) or full_name(c.get("name"))))],
        "issued": str(a["publicationYear"]) if a.get("publicationYear") else None,
        "venue": _ws(cont.get("title")),
        "volume": cont.get("volume"),
        "number": cont.get("issue"),
        "pages": _pages(f"{first}--{last}" if first and last else first),
        "publisher": _ws(publisher.get("name") if isinstance(publisher, dict) else publisher),
        "license": _spdx(license_url),
        "preprints": [r["relatedIdentifier"].lower() for r in a.get("relatedIdentifiers", [])
                      if r.get("relationType") in ("IsVersionOf", "HasVersion")
                      and (r.get("relatedIdentifier") or "").lower().startswith(ARXIV_DOI_PREFIX)],
    })


def landing_fields(landing: dict) -> dict:
    """The `[landing]` table from `landing-meta.json` (`{"url", "citation": {citation_name: [values]}}`)."""
    c = landing.get("citation", {})

    def one(*names: str) -> str | None:
        return next((v for n in names if (v := _ws(_first(c.get(n))))), None)

    date = one("citation_publication_date", "citation_date", "citation_online_date")
    journal, conference = one("citation_journal_title"), one("citation_conference_title")
    first, last = one("citation_firstpage"), one("citation_lastpage")
    doi = (m := DOI_RE.match(one("citation_doi") or "")) and m["doi"].lower()
    return _clean({
        "url": landing["url"],
        "title": one("citation_title"),
        "authors": [full_name(a) for a in c.get("citation_author", []) if _ws(a)],
        "year": int(y[0]) if date and (y := re.search(r"\d{4}", date)) else None,
        "date": date,
        "type": "article" if journal else "inproceedings" if conference else None,
        "venue": journal or conference,
        "volume": one("citation_volume"),
        "number": one("citation_issue"),
        "pages": _pages(f"{first}--{last}" if first and last else first),
        "publisher": one("citation_publisher"),
        "isbn": one("citation_isbn"),
        "doi": doi if doi and not doi.startswith(ARXIV_DOI_PREFIX) else None,
        "pdf_url": one("citation_pdf_url"),
    })


def full_name(name: str | None) -> str | None:
    """"Last, First" -> "First Last"; anything else as is (whitespace normalized)."""
    name = _ws(name)
    if name and name.count(",") == 1:
        last, first = (p.strip() for p in name.split(","))
        return _ws(f"{first} {last}")
    return name


def _json(resp, url: str) -> dict:
    if resp.status_code != 200:
        raise FetchError(f"{url}: HTTP {resp.status_code}")
    try:
        data = json.loads(resp.content)
    except ValueError as e:
        raise FetchError(f"{url}: not JSON: {e}") from e
    if not isinstance(data, dict):
        raise FetchError(f"{url}: unexpected JSON")
    return data


def _date_parts(d: dict | None) -> str | None:
    parts = [p for p in ((d or {}).get("date-parts") or [[]])[0] if p]
    return "-".join([f"{parts[0]:04d}", *(f"{p:02d}" for p in parts[1:3])]) if parts else None


def _pages(pages: str | None) -> str | None:
    return PAGES_RE.sub("--", pages.strip()) if pages and pages.strip() else None


def _first(values) -> str | None:
    return values[0] if isinstance(values, list) and values else None


def _join(*parts: str | None) -> str | None:
    return " ".join(p for p in parts if p) or None


def _clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if v not in (None, "", [])}


# --- arXiv metadata ---


def _ensure_metadata(entry: Path, ref: Ref, get) -> dict[int, dict]:
    """Keep meta/metadata.atom and meta/oai-arxivraw.xml; re-fetch when missing or older than `ref.version`."""
    atom_path, raw_path = entry / "meta" / "metadata.atom", entry / "meta" / "oai-arxivraw.xml"
    if atom_path.exists() and raw_path.exists():
        versions = _raw_versions(_raw_record(raw_path.read_bytes(), ref.key))
        if ref.version is None or ref.version <= max(versions):
            return versions
    atom_url = f"https://export.arxiv.org/api/query?id_list={ref.key}"
    resp = get(atom_url)
    if resp.status_code != 200:
        raise FetchError(f"{atom_url}: HTTP {resp.status_code}")
    atom = resp.content
    _atom_entry(atom, ref.key)
    oai_url = f"https://oaipmh.arxiv.org/oai?verb=GetRecord&identifier=oai:arXiv.org:{ref.key}&metadataPrefix=arXivRaw"
    resp = get(oai_url)
    if resp.status_code != 200:
        raise FetchError(f"{oai_url}: HTTP {resp.status_code}")
    raw = resp.content
    versions = _raw_versions(_raw_record(raw, ref.key))
    atomic_write(atom_path, atom)
    atomic_write(raw_path, raw)
    return versions


def _atom_entry(data: bytes, key: str):
    try:
        entry = etree.fromstring(data, XML).find(f"{ATOM}entry")
    except etree.XMLSyntaxError as e:
        raise FetchError(f"arXiv {key}: unreadable API response: {e}") from e
    if entry is None or not (entry.findtext(f"{ATOM}id") or "").strip():
        raise FetchError(f"arXiv {key}: no such paper (the arXiv API returned no entry)")
    return entry


def _raw_record(data: bytes, key: str):
    try:
        root = etree.fromstring(data, XML)
    except etree.XMLSyntaxError as e:
        raise FetchError(f"arXiv {key}: unreadable OAI-PMH response: {e}") from e
    if (err := root.find(f"{OAI}error")) is not None:
        raise FetchError(f"arXiv {key}: OAI-PMH {err.get('code')}: {_ws(err.text)}")
    raw = root.find(f".//{RAW}arXivRaw")
    if raw is None:
        raise FetchError(f"arXiv {key}: OAI-PMH response has no arXivRaw record")
    return raw


def _raw_versions(raw) -> dict[int, dict]:
    out = {}
    for v in raw.iter(f"{RAW}version"):
        when = email.utils.parsedate_to_datetime(v.findtext(f"{RAW}date"))
        out[int(v.get("version").removeprefix("v"))] = {
            "date": when.date().isoformat(), "size": (v.findtext(f"{RAW}size") or "").strip(),
            "source_type": (v.findtext(f"{RAW}source_type") or "").strip()}
    if not out:
        raise FetchError(f"arXiv {raw.findtext(f'{RAW}id')}: arXivRaw lists no versions")
    return out


def _spdx(url: str | None) -> str | None:
    if not url:
        return None
    url = url.strip()
    bare = url.split("://", 1)[-1].removeprefix("www.").rstrip("/").removesuffix("/legalcode")
    if m := CC_RE.search(bare):
        return f"CC-{m[1].upper()}-{m[2]}"
    return LICENSES.get(bare, url)


def _ws(text: str | None) -> str | None:
    return " ".join(text.split()) if text and text.strip() else None


# --- layers and provenance ---


def _urls(ref: Ref) -> dict[str, str]:
    base = f"{ref.key}v{ref.version}"
    return {
        "src": f"https://arxiv.org/e-print/{base}",
        "html": f"https://arxiv.org/html/{base}",
        "ar5iv": f"https://ar5iv.labs.arxiv.org/html/{ref.key}",
        "pdf": f"https://arxiv.org/pdf/{base}",
        "alphaxiv": f"https://www.alphaxiv.org/abs/{ref.key}.md",
    }


def _postscript(data: bytes) -> bytes | None:
    """The PostScript document of a single-file e-print (plain or gzipped), else None."""
    try:
        payload = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
    except (OSError, EOFError, zlib.error):
        return None  # _unpack reports the corrupt gzip
    return payload if payload.startswith(b"%!PS") else None


def _unpack(data: bytes, dest: Path, url: str) -> str:
    """Unpack an e-print into `dest`: tar / tar.gz (filter="data"), or a single gzipped file -> main.tex."""
    try:
        payload = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
    except (OSError, EOFError, zlib.error) as e:
        raise FetchError(f"{url}: corrupt gzip: {e}") from e
    if not tarfile.is_tarfile(io.BytesIO(payload)):
        if payload is data:
            raise FetchError(f"{url}: e-print is neither PDF, tar nor gzip (starts {data[:16]!r})")
        (dest / "main.tex").write_bytes(payload)
        return "gzip"
    try:
        with tarfile.open(fileobj=io.BytesIO(payload)) as tf:
            members = tf.getmembers()
            if len(data) > SRC_FILTER_BYTES:
                members = [m for m in members if m.isfile() and Path(m.name).suffix.lower() in SRC_KEEP]
            tf.extractall(dest, members=members, filter="data")
    except (tarfile.TarError, OSError) as e:  # OSError: e.g. member names APFS rejects (EILSEQ)
        raise FetchError(f"{url}: cannot unpack e-print: {e}") from e
    kind = "tar.gz" if payload is not data else "tar"
    return kind + (f", over {SRC_FILTER_BYTES // MB} MB: kept only {' '.join(SRC_KEEP)}" if len(data) > SRC_FILTER_BYTES else "")


def _entry_point(src: Path) -> tuple[str | None, list[str]]:
    """(main .tex relative to src, `\\input`/`\\include` targets that do not exist), following inputs recursively."""
    main = None
    readme = src / "00README.json"
    if readme.is_file():
        for s in json.loads(readme.read_text()).get("sources", []):
            if s.get("usage") == "toplevel" and (src / s.get("filename", "")).is_file():
                main = src / s["filename"]
                break
    if main is None:
        found = [p for p in src.rglob("*.tex")
                 if ("\\documentclass" in (t := _tex(p)) or "\\documentstyle" in t) and "\\begin{document}" in t]
        if not found:
            return None, []
        # Authors ship templates beside the paper (IEEEtran's bare_adv.tex); arXiv ships the main file's .bbl.
        main = min(found, key=lambda p: (not p.with_suffix(".bbl").is_file(), len(p.relative_to(src).parts), str(p)))
    missing: list[str] = []
    seen = {main}
    todo = [main]
    while todo:
        for name in INPUT_RE.findall(_tex(todo.pop())):
            name = name.strip()
            if not name or "#" in name or "\\" in name:  # macro arguments, not files
                continue
            hit = next((p for p in (main.parent / f"{name}.tex", main.parent / name) if p.is_file()), None)
            if hit is None:
                label = name if Path(name).suffix else f"{name}.tex"
                if label not in missing:
                    missing.append(label)
            elif hit not in seen:
                seen.add(hit)
                todo.append(hit)
    return str(main.relative_to(src)), missing


def _tex(path: Path) -> str:
    return COMMENT_RE.sub("", path.read_text(errors="replace"))


def _arxiv_source(ref: Ref, d: Path, state: dict, meta: dict, versions: dict[int, dict]) -> str:
    files, gone = state["files"], state["unavailable"]
    lines = [
        f"# Source: {ref}",
        "",
        (
            f"- arXiv: {ref.key} v{ref.version} of v{max(versions)}, submitted {versions[ref.version]['date']}"
            f" (https://arxiv.org/abs/{ref.key}v{ref.version})"
        ),
        f"- title: {meta['title']}",
        f"- license (latest version): {meta['arxiv'].get('license', 'none recorded')}",
        "",
        "## Layers",
        "",
    ]
    src = d / "src"
    for name in ("src/", "paper.html", "paper.md", "paper.pdf", "paper.ps", "alphaxiv.md"):
        path = d / name
        if not path.exists():
            continue
        info = files.get(name, {})
        if path.is_dir():
            sizes = [p.stat().st_size for p in path.rglob("*") if p.is_file()]
            size = f"{len(sizes)} files, {sum(sizes)} bytes, e-print {info.get('format', 'unknown format')}"
        else:
            size = f"{path.stat().st_size} bytes"
        if name == "paper.md":
            how = f"derived from {info.get('url', '?')} by xberg {info.get('xberg', '?')}"
            how += f" (`{PDF_COMMAND}`)" if info.get("url") == "paper.pdf" else ""
            how += f", {info['math']} <math> replaced by alttext" if "math" in info else ""
            lines.append(f"- `paper.md`: {how}, {size}")
            continue
        extra = f", sha256 {hashlib.sha256(path.read_bytes()).hexdigest()}" if name == "paper.pdf" else ""
        lines.append(f"- `{name}`: {info.get('url', 'unknown URL')}, {size}{extra}, fetched {info.get('fetched', '?')}")
    if state.get("pdf_only"):
        lines.append("- e-print is PDF-only (no LaTeX source)")
    if state.get("ps_only"):
        lines.append("- e-print is PostScript-only (no LaTeX source)")
    for layer, reason in sorted(gone.items()):
        if layer != "vor":
            lines.append(f"- {layer}: not available ({reason})")
    if doi := meta["arxiv"].get("doi"):
        lines += ["", "## Published version", ""]
        if vor := meta.get("vor"):
            name = f"meta/{vor['ra'].lower()}.json"
            when = files.get(name, {}).get("fetched")
            lines.append(f"- DOI {doi} (asserted on arXiv): {vor['ra']} record `{name}`"
                         + (f", fetched {when}" if when else ""))
        else:
            lines.append(f"- DOI {doi} (asserted on arXiv): not fetched ({gone.get('vor', 'not attempted')})")
    lines += ["", "## Entry point", ""]
    main = None
    if src.is_dir():
        main, missing = _entry_point(src)
        lines.append(f"- entry point: `src/{main}`" if main else "- entry point: none found")
        lines.append("- missing \\input files: " + (", ".join(f"`{m}`" for m in missing) if missing else "none"))
    else:
        lines.append("- no `src/`")
    lines += ["", "## Equations", ""]
    if main or (d / "paper.html").exists():
        how = [f"LaTeX in `src/{main}`"] if main else []
        how += ["MathML alttext in `paper.html`, kept as `$...$` in `paper.md`"] if (d / "paper.html").exists() else []
        lines.append("- fidelity: exact (" + "; ".join(how) + ")")
    elif state.get("pdf_only"):
        lines.append("- fidelity: lossy (PDF-only; `paper.md` is PDF text extraction)")
    elif state.get("ps_only"):
        lines.append("- fidelity: lossy (PostScript-only e-print; no LaTeX source)")
    elif src.is_dir():
        lines.append("- fidelity: unknown (`src/` has no LaTeX entry point and no HTML was fetched)")
    else:
        lines.append("- fidelity: unknown (no LaTeX source or HTML fetched)")
    lines.append("")
    return "\n".join(lines)


def _today() -> str:
    return datetime.now(UTC).date().isoformat()
