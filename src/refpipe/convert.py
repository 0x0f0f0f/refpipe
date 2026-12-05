"""HTML and PDF to Markdown through xberg (pinned): arXiv HTML keeps exact LaTeX via MathML alttext."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import xberg
from lxml import html as lxml_html

XBERG_VERSION = "1.5.5"
PDF_COMMAND = "xberg extract paper.pdf --content-format markdown --page-markers true --no-config-discovery"
PAGE_MARKER = "<!-- PAGE "
# Math goes through xberg as an inert token and is swapped back afterwards, so xberg's Markdown escaping
# (`|`, `\{` inside tables, ...) never touches the LaTeX.
TOKEN = "refpipemath{}x"
EQN_TABLE = "table[contains(concat(' ', normalize-space(@class), ' '), ' ltx_eqn_table ')]"
TOKEN_RE = re.compile(r"refpipemath(\d+)x")


class ConvertError(Exception):
    pass


def html_to_markdown(html: bytes) -> tuple[str, int]:
    """arXiv/LaTeXML HTML -> Markdown with every <math> as `$alttext$` / `$$alttext$$`. Returns (md, n_math)."""
    doc = lxml_html.document_fromstring(html)
    spans: list[str] = []
    n_math = 0
    # xberg drops <nav> (LaTeXML's table of contents repeats the headings, math included); drop it first
    # so every math span that goes in must come out.
    for nav in doc.xpath("//nav"):
        nav.drop_tree()
    # LaTeXML lays display equations out as tables (one row per line, cells for alignment, an equation
    # number cell); each row becomes one paragraph `$$<cells joined>$$ (n)` instead of a Markdown table.
    for table in doc.xpath(f"//{EQN_TABLE}"):
        if table.xpath(f"ancestor::{EQN_TABLE}"):
            continue
        block = table.makeelement("div", {})
        for row in table.iter("tr"):
            maths = list(row.iter("math"))
            alts = [_alttext(m) for m in maths]
            for m in maths:
                _drop(m)
            n_math += len(maths)
            eqno = " ".join(
                c.text_content().strip() for c in row.xpath("./td[contains(@class, 'ltx_eqn_eqno')]")
            )
            text = " ".join(
                t for c in row.xpath("./td[not(contains(@class, 'ltx_eqn_eqno'))]") if (t := c.text_content().strip())
            )
            parts = [text] if text else []
            if alts:
                spans.append("$$" + " ".join(alts) + "$$")
                parts.append(TOKEN.format(len(spans) - 1))
            if eqno:
                parts.append(eqno)
            if parts:
                p = block.makeelement("p", {})
                p.text = " ".join(parts)
                block.append(p)
        block.tail = table.tail
        table.getparent().replace(table, block)
    for m in list(doc.iter("math")):
        alt = _alttext(m)
        spans.append(f"$${alt}$$" if m.get("display") == "block" else f"${alt}$")
        _drop(m, TOKEN.format(len(spans) - 1))
        n_math += 1
    markdown = _extract(
        xberg.ExtractInput(kind="bytes", bytes=lxml_html.tostring(doc, encoding="utf-8"), mime_type="text/html"),
        xberg.ExtractionConfig(output_format="markdown", use_cache=False),
    )
    found = [int(i) for i in TOKEN_RE.findall(markdown)]
    if sorted(found) != list(range(len(spans))):
        lost = len(set(range(len(spans))) - set(found))
        raise ConvertError(f"xberg lost {lost} of {len(spans)} math spans (or duplicated some)")
    return TOKEN_RE.sub(lambda m: spans[int(m[1])], markdown), n_math


def pdf_to_markdown(pdf: Path) -> tuple[str, int]:
    """PDF -> Markdown with `<!-- PAGE n -->` markers. Returns (md, pages); fails if a page has no marker."""
    data = pdf.read_bytes()
    try:
        pages = xberg.pdf_page_count(data)
    except Exception as e:  # xberg raises its own error classes for unreadable PDFs
        raise ConvertError(f"{pdf}: xberg cannot read the PDF: {e}") from e
    markdown = _extract(
        xberg.ExtractInput(kind="bytes", bytes=data, mime_type="application/pdf", filename=pdf.name),
        xberg.ExtractionConfig(
            output_format="markdown", use_cache=False, pages=xberg.PageConfig(insert_page_markers=True)
        ),
    )
    if (markers := markdown.count(PAGE_MARKER)) != pages:
        raise ConvertError(f"{pdf}: {markers} page markers for {pages} pages")
    return markdown, pages


def _alttext(math) -> str:
    # `tex`: LaTeXML's internal <Math> markup, which leaks into some TikZ figures' SVG foreignObject.
    alt = math.get("alttext", math.get("tex"))
    if alt is None:
        raise ConvertError(f"<math id={math.get('id')!r}> has no alttext; its LaTeX cannot be recovered exactly")
    return alt


def _drop(el, replacement: str = "") -> None:
    """Remove `el` from the tree, keeping its tail text and putting `replacement` in its place."""
    text = replacement + (el.tail or "")
    parent, prev = el.getparent(), el.getprevious()
    if prev is not None:
        prev.tail = (prev.tail or "") + text
    else:
        parent.text = (parent.text or "") + text
    parent.remove(el)


def _extract(source: xberg.ExtractInput, config: xberg.ExtractionConfig) -> str:
    if xberg.__version__ != XBERG_VERSION:
        raise ConvertError(f"refpipe needs xberg {XBERG_VERSION}, found {xberg.__version__}")
    try:
        result = asyncio.run(xberg.extract(source, config))
    except Exception as e:  # xberg raises its own error classes
        raise ConvertError(f"xberg failed: {e}") from e
    if result.errors or len(result.results) != 1:
        raise ConvertError(f"xberg failed: {'; '.join(e.message for e in result.errors) or 'no result'}")
    return result.results[0].content
