import pytest

from refpipe.convert import ConvertError, html_to_markdown, pdf_to_markdown

# LaTeXML-shaped: inline math, a numbered display equation table, an aligned equation group, a data table.
HTML = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>T</title></head><body>
<article class="ltx_document">
<section class="ltx_section"><h2 class="ltx_title ltx_title_section">1 Intro</h2>
<div class="ltx_para"><p class="ltx_p">Let <math alttext="x^{2}" class="ltx_Math" display="inline"><semantics><msup><mi>x</mi><mn>2</mn></msup><annotation encoding="application/x-tex">x^{2}</annotation></semantics></math> be positive, with <math alttext="\\|a\\|_{*}" display="inline"><mi>a</mi></math> and Fabrício's price $5.</p>
<table class="ltx_equation ltx_eqn_table" id="S1.E1"><tbody><tr class="ltx_equation ltx_eqn_row">
<td class="ltx_eqn_cell ltx_eqn_center_padleft"></td>
<td class="ltx_eqn_cell ltx_align_center"><math alttext="\\{f_{1},\\dots\\}=\\sum_{i}x_{i}" display="block"><mi>f</mi></math></td>
<td class="ltx_eqn_cell ltx_eqn_center_padright"></td>
<td class="ltx_eqn_cell ltx_eqn_eqno ltx_align_middle"><span class="ltx_tag">(1)</span></td>
</tr></tbody></table>
<table class="ltx_equationgroup ltx_eqn_align ltx_eqn_table"><tbody><tr class="ltx_equation ltx_eqn_row">
<td class="ltx_td ltx_eqn_cell"><math alttext="\\displaystyle a" display="inline"><mi>a</mi></math></td>
<td class="ltx_td ltx_eqn_cell"><math alttext="\\displaystyle=b|c" display="inline"><mi>b</mi></math></td>
<td class="ltx_eqn_cell ltx_eqn_eqno"><span class="ltx_tag">(2)</span></td>
</tr></tbody></table>
<p>Then <math alttext="y" display="block"><mi>y</mi></math> follows.</p>
<table class="ltx_tabular"><tr><td>k</td><td><math alttext="|k|" display="inline"><mi>k</mi></math></td></tr></table>
</div></section></article></body></html>"""


def test_html_math_becomes_dollar_alttext():
    md, n_math = html_to_markdown(HTML.encode())
    assert n_math == 7
    assert "Let $x^{2}$ be positive, with $\\|a\\|_{*}$ and Fabrício's" in md
    assert "$$\\{f_{1},\\dots\\}=\\sum_{i}x_{i}$$ (1)" in md
    assert "$$\\displaystyle a \\displaystyle=b|c$$ (2)" in md
    assert "Then $$y$$ follows." in md
    assert "$|k|$" in md
    assert "## 1 Intro" in md
    assert "\\$" not in md
    assert "refpipemath" not in md


def test_missing_alttext_raises():
    html = b"<html><body><p>a <math display='inline'><mi>x</mi></math></p></body></html>"
    with pytest.raises(ConvertError, match="alttext"):
        html_to_markdown(html)


def make_pdf(pages: list[str]) -> bytes:
    """A minimal valid PDF with one line of Helvetica text per page."""
    n = len(pages)
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            f"<< /Type /Pages /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(n))}] /Count {n} >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, text in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {5 + 2 * i} 0 R "
                    "/Resources << /Font << /F1 3 0 R >> >> >>")
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def test_pdf_to_markdown_has_one_marker_per_page(tmp_path):
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(make_pdf(["Hello first page", "Second page here"]))
    md, pages = pdf_to_markdown(pdf)
    assert pages == 2
    assert md.count("<!-- PAGE ") == 2
    assert "Second page here" in md
