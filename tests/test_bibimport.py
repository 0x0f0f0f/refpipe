import pytest

from refpipe.bibimport import inputs_from_bib, parse_bib, slugify

BIB = r"""
This text outside entries is ignored.
@Comment{jabref-meta: databaseType:bibtex; {nested} }
@preamble{"\newcommand{\noop}[1]{}"}
@STRING{ popl = "Proc. ACM Program. Lang." }

@Article{Willsey2021egg,
  Title   = {egg: {Fast} and {Extensible} {E}quality {Saturation}},
  JOURNAL = popl # { (POPL)},
  year    = 2021,
  month   = jan,
  eprint  = {2004.03082},
  archivePrefix = {arXiv},
}

@misc( Doe:2020/x , title = "A {"}quoted{"} title", doi = "10.48550/arXiv.2101.00001" )
"""


def test_parse_bib():
    [egg, doe] = parse_bib(BIB)
    assert egg["type"] == "article" and egg["key"] == "Willsey2021egg"
    assert egg["fields"] == {
        "title": "egg: {Fast} and {Extensible} {E}quality {Saturation}",
        "journal": "Proc. ACM Program. Lang. (POPL)",
        "year": "2021", "month": "Jan", "eprint": "2004.03082", "archiveprefix": "arXiv",
    }
    assert doe["type"] == "misc" and doe["key"] == "Doe:2020/x"
    assert doe["fields"]["title"] == 'A {"}quoted{"} title'


def test_parse_bib_fails_loud():
    with pytest.raises(ValueError, match="line 2"):
        parse_bib("@article{k,\n title = {unclosed\n")


def test_inputs_from_bib():
    entries = parse_bib(BIB + r"""
@inproceedings{ssrn1, doi = {10.2139/SSRN.4567890}}
@article{plain, doi = {https://doi.org/10.1145/3434304}}
@software{Egg_Repo, url = {https://github.com/egraphs-good/egg}}
@inproceedings{pmlr, url = {https://proceedings.mlr.press/v202/a23a.html}}
@misc{bare, eprint = {arXiv:2301.00002v3}}
@misc{hal, eprint = {hal-0001}, eprinttype = {hal}, url = {https://arxiv.org/abs/2302.00003}}
@book{nothing, title = {No ids here}}
@misc{badurl, url = {www.example.org}}
""")
    resolved, unresolved = inputs_from_bib(entries)
    assert resolved == [
        ("arxiv:2004.03082", "willsey2021egg"),
        ("arxiv:2101.00001", "doe-2020-x"),
        ("ssrn:4567890", "ssrn1"),
        ("doi:10.1145/3434304", "plain"),
        ("git:github.com/egraphs-good/egg", "egg_repo"),
        ("url:https://proceedings.mlr.press/v202/a23a.html", "pmlr"),
        ("arxiv:2301.00002v3", "bare"),
        ("arxiv:2302.00003", "hal"),
    ]
    assert unresolved[0] == ("nothing", "no arXiv eprint, doi or url")
    assert unresolved[1][0] == "badurl" and "http" in unresolved[1][1]


def test_slugify():
    assert slugify("Müller:2020 {GP}") == "m-ller-2020-gp"
