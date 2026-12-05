"""Fetch arXiv papers and add owner PDFs into the store: layers, SOURCE.md provenance and meta.toml."""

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

import tomlkit
import xberg
from lxml import etree

from . import net
from .convert import PDF_COMMAND, XBERG_VERSION, ConvertError, html_to_markdown, pdf_to_markdown
from .ids import Ref, sha256_file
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


class FetchError(Exception):
    pass


def fetch_arxiv(store: Store, ref: Ref, *, layers: Iterable[str], email: str | None) -> Ref:
    """Fetch `layers` of an arXiv paper into `entry/v<N>/`; idempotent. Returns the ref at the version used."""
    want = set(layers)
    if unknown := want - set(ARXIV_LAYERS):
        raise FetchError(f"unknown layers {sorted(unknown)}; choose from {ARXIV_LAYERS}")

    def get(url: str, lane: str = "arxiv"):
        return net.get(url, lane, home=store.home, email=email)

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

    if "src" in want and not ((d / "src").is_dir() or (state.get("pdf_only") and (d / "paper.pdf").exists())):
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
        else:
            with atomic_dir(d / "src") as tmp:
                kind = _unpack(data, tmp, urls["src"])
            record("src/", urls["src"], format=kind, download_bytes=len(data))
    pdf_only = bool(state.get("pdf_only"))

    if want & {"html", "md"} and not pdf_only and not (d / "paper.html").exists() and "html" not in state["unavailable"]:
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
        except ConvertError as e:  # the other layers stand; paper.md is kept only when conversion is exact
            unavailable("md", f"xberg {XBERG_VERSION}: {e}")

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
    manual_path = entry / "meta" / "manual.toml"
    old = tomllib.loads(manual_path.read_text()) if manual_path.exists() else {}
    merged = old | manual
    if missing := [k for k in MANUAL_REQUIRED if not merged.get(k)]:
        raise FetchError(f"{pdf}: metadata needs {', '.join(missing)} (got {sorted(merged) or 'nothing'})")
    if not (isinstance(merged["authors"], list) and all(isinstance(a, str) for a in merged["authors"])):
        raise FetchError(f"{pdf}: authors must be a list of full names, got {merged['authors']!r}")
    if not isinstance(merged["year"], int):
        raise FetchError(f"{pdf}: year must be an integer, got {merged['year']!r}")
    if not (entry / "paper.pdf").exists():
        atomic_write(entry / "paper.pdf", pdf.read_bytes())
    if merged != old:
        atomic_write(manual_path, tomlkit.dumps(merged))
    if not (entry / "paper.md").exists() or not (entry / "SOURCE.md").exists():
        md, pages = pdf_to_markdown(entry / "paper.pdf")
        atomic_write(entry / "paper.md", md)
        size = (entry / "paper.pdf").stat().st_size
        atomic_write(entry / "SOURCE.md", "\n".join([
            f"# Source: {ref}",
            "",
            f"- `paper.pdf`: owner-supplied ({pdf.name}), {size} bytes, {pages} pages, sha256 {ref.key}",
            f"- `paper.md`: `{PDF_COMMAND}` (xberg {XBERG_VERSION}); one `<!-- PAGE n -->` marker per page",
            "- equations: lossy (PDF text extraction; check formulas against the rendered page)",
            "",
        ]))
    write_meta(entry)
    return ref


def write_meta(entry: Path) -> dict:
    """Derive `entry/meta.toml` from the raw files in `entry/meta/`; returns the written dict."""
    meta_dir = entry / "meta"
    if (meta_dir / "manual.toml").exists():
        manual = tomllib.loads((meta_dir / "manual.toml").read_text())
        out = {"schema": 1, "id": f"file:sha256:{entry.name.removeprefix('sha256-')}",
               "title": _ws(manual["title"]), "authors": manual["authors"], "year": manual["year"],
               "type": manual.get("type", "misc")}
        out |= {k: v for k, v in manual.items() if k not in out}
        pdf = entry / "paper.pdf"
        out["file"] = {"sha256": entry.name.removeprefix("sha256-"), "pages": xberg.pdf_page_count(pdf.read_bytes())}
    else:
        atom = _atom_entry((meta_dir / "metadata.atom").read_bytes(), entry.name)
        raw = _raw_record((meta_dir / "oai-arxivraw.xml").read_bytes(), entry.name)
        versions = _raw_versions(raw)
        out = {"schema": 1, "id": f"arxiv:{raw.findtext(f'{RAW}id').strip()}",
               "title": _ws(atom.findtext(f"{ATOM}title")),
               "authors": [_ws(a.findtext(f"{ATOM}name")) for a in atom.iter(f"{ATOM}author")],
               "year": int(versions[1]["date"][:4]) if 1 in versions else int(versions[min(versions)]["date"][:4]),
               "type": "article"}
        primary = atom.find(f"{ARXIV}primary_category")
        arxiv = {
            "primary": primary.get("term") if primary is not None else None,
            "categories": [c.get("term") for c in atom.iter(f"{ATOM}category")],
            "license": _spdx(raw.findtext(f"{RAW}license")),
            "journal_ref": _ws(atom.findtext(f"{ARXIV}journal_ref")),
            "doi": _ws(atom.findtext(f"{ARXIV}doi")),
            "comment": _ws(atom.findtext(f"{ARXIV}comment")),
            "versions": [{"v": n, "date": versions[n]["date"], "size": versions[n]["size"]} for n in sorted(versions)],
        }
        if arxiv["doi"] and arxiv["doi"].startswith("10.48550/"):
            arxiv["doi"] = None
        out["arxiv"] = {k: v for k, v in arxiv.items() if v}
    atomic_write(entry / "meta.toml", tomlkit.dumps(out))
    return out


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
    bare = url.split("://", 1)[-1].removeprefix("www.").rstrip("/")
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
        main = min(found, key=lambda p: (len(p.relative_to(src).parts), str(p)))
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
    for name in ("src/", "paper.html", "paper.md", "paper.pdf", "alphaxiv.md"):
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
    for layer, reason in sorted(gone.items()):
        lines.append(f"- {layer}: not available ({reason})")
    lines += ["", "## Entry point", ""]
    if src.is_dir():
        main, missing = _entry_point(src)
        lines.append(f"- entry point: `src/{main}`" if main else "- entry point: none found")
        lines.append("- missing \\input files: " + (", ".join(f"`{m}`" for m in missing) if missing else "none"))
    else:
        lines.append("- no `src/`")
    lines += ["", "## Equations", ""]
    if src.is_dir() or (d / "paper.html").exists():
        how = ["LaTeX in `src/`"] if src.is_dir() else []
        how += ["MathML alttext in `paper.html`, kept as `$...$` in `paper.md`"] if (d / "paper.html").exists() else []
        lines.append("- fidelity: exact (" + "; ".join(how) + ")")
    elif state.get("pdf_only"):
        lines.append("- fidelity: lossy (PDF-only; `paper.md` is PDF text extraction)")
    else:
        lines.append("- fidelity: unknown (no LaTeX source or HTML fetched)")
    lines.append("")
    return "\n".join(lines)


def _today() -> str:
    return datetime.now(UTC).date().isoformat()
