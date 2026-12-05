# Q19: bibliographic metadata sources for refpipe

Study date 2026-12-05.

- Raw responses: `/tmp/refpipe-study/metadata/` (each body has a `*.hdr.json` with URL, status and headers). File prefixes: `A_` = AlphaPROBE, `B_` = egg, `C_` = AlphaFormer, `D_` = an SSRN probe.
- Peer repos: shallow clones in `/tmp/refpipe-study/<name>` at the SHAs in §2.
- Provider terms and limits: official pages; per-URL notes in `local://MetadataDocs.md`.
- `[INFERENCE]` marks anything not directly observed.

## TL;DR

- **The id's own registry is the source of truth.**
  - For `arxiv:` that is the arXiv atom API, which is already a layer.
  - Add **one** OAI-PMH `arXivRaw` request for the license and the full version list. The atom API returns neither (verified in §3).
- **The version of record (VoR) is reached only through a DOI the authors asserted.** That means the atom `<arxiv:doi>`, or DataCite `IsVersionOf` on the arXiv DOI.
  - From that DOI, Crossref REST supplies venue, volume, issue, pages and date. DataCite REST does the same when `doi.org/doiRA` says the DOI is DataCite.
  - **Never adopt a DOI found by title search.** A dblp title search for egg returns three works: POPL 2021, a CACM 2026 reprint with a new DOI, and a CACM Technical Perspective.
- **refpipe renders its own BibTeX from merged fields.** Every provider's BibTeX in this sample had a defect:

  | Provider | Defect |
  |---|---|
  | arXiv | `doi={https://doi.org/…}` |
  | Crossref / doi.org | one line, `Willsey_2021` key, `pages={1–29}` with an en dash, `http://dx.doi.org` URL |
  | DataCite | the citation key is a URL |
  | S2 | names mangled (`Tai-An Guo`); has both `booktitle={arXiv.org}` and `journal={ArXiv}` |
  | dblp | best for CS, but it lowercases the title and sits behind a bot wall |

- **PMLR has no DOI.** AlphaFormer (CPAL 2026, PMLR v328) is not in arXiv, Crossref or S2, and dblp has not indexed CPAL 2026 yet.
  - Only the PMLR landing page (`citation_*` meta plus an `@InProceedings` block) and OpenAlex (no DOI, no pages) know about it.
  - refpipe needs a `web:` landing-page resolver based on Highwire `citation_*` meta, which is Zotero's "Embedded Metadata" approach.
  - The spec's `id = "doi:10.48550/xxxx"` for AlphaFormer is wrong.
- **Default network sources:** arXiv (atom + OAI), Crossref, DataCite and `doi.org/doiRA`, all CC0 or uncopyrightable facts.
- **Opt-in `refpipe meta suggest`:** OpenAlex, dblp and Crossref `query.bibliographic`. It prints candidates and never picks one.
- **Never used:** Semantic Scholar. Its license forbids redistribution, it returned 429 three times in a row here, and 4 of 9 author names were wrong. ADS needs a token and INSPIRE is HEP-only, so neither is in the default path.

## 1. Provider table

Sources: limits and terms come from `local://MetadataDocs.md`, which cites a URL for each one. Observations come from the §3 raw files.

| Provider | Fields refpipe would take | Coverage | Data license | Auth and limits (2026-12) | BibTeX | Preprint ↔ VoR link | Verdict |
|---|---|---|---|---|---|---|---|
| **arXiv API (atom)** `export.arxiv.org/api/query` | title, structured `<author>`, abstract, categories and primary category, published/updated (latest version only), `arxiv:doi`, `arxiv:journal_ref`, `arxiv:comment` | all arXiv | metadata CC0 ([tou](https://info.arxiv.org/help/api/tou.html), [license](https://info.arxiv.org/help/license/index.html)) | no key; ≤1 request / 3 s on one connection, counted across all of a user's machines | none in the API. `arxiv.org/bibtex/<id>` exists but is **undocumented** and puts a URL in its doi field | `doi` and `journal_ref` are **author-supplied** ([manual](https://info.arxiv.org/help/api/user-manual.html)) | **default** (already a layer) |
| **arXiv OAI-PMH** `oaipmh.arxiv.org/oai`, `arXivRaw` / `arXiv` formats | `license` URL, every `version` with date, size and `source_type`, `journal-ref`, `doi`, `submitter`. The `arXiv` format has `keyname`/`forenames` author splits ([oa](https://info.arxiv.org/help/oa/index.html)) | all arXiv | CC0 | same arXiv lane | – | same author-supplied fields | **default, +1 request** (the atom API has no license and no version list) |
| arXiv abs page | Highwire `citation_*` (authors as "Family, Given"), license link | all arXiv | CC0 metadata | arXiv lane | – | `citation_doi` | fallback only |
| **Crossref REST** `api.crossref.org/works/{doi}` | type, `container-title`/`short-container-title`, volume, issue, page, issued, publisher, `license[]`, `relation`, author (given/family/ORCID) | all disciplines; Crossref DOIs only (ACM, IEEE, Springer, Elsevier, SSRN `10.2139`, NeurIPS `10.52202`) | "facts … CC0"; **abstracts may be publisher-copyrighted** ([docs](https://www.crossref.org/documentation/retrieve-metadata/)) | public: 5/s single, 1/s list, concurrency 1. Polite (`mailto` or UA email): 10/s single, 3/s list, concurrency 3 (I saw 10/1s/3 with `mailto`). Limited **per email** since 2026-07; 429, no `Retry-After` documented | `application/x-bibtex` via doi.org or `/works/{doi}/transform` (poor quality, §3) | `relation.has-preprint` / `is-preprint-of` for Crossref-registered preprints only; ACM's egg record has `relation: {}` | **default for VoR DOIs** |
| **DataCite REST** `api.datacite.org/dois/{doi}` | creators with **familyName/givenName**, rightsList (**SPDX**), version, dates per version, `relatedIdentifiers` | arXiv DOIs `10.48550/arXiv.<id>` (all arXiv since Feb 2022), Zenodo, datasets | CC0 ([policy](https://support.datacite.org/docs/datacite-data-file-use-policy)) | none needed. 500 / 5 min anonymous, 1000 / 5 min with an email in the UA or `mailto`, 3000 authenticated; doi.org CN 1000 / 5 min ([rate-limit](https://support.datacite.org/docs/rate-limit)) | CN `x-bibtex` (key = URL) | `IsVersionOf` → journal DOI (egg: yes); there is no `IsPreprintOf` type | cross-check; the **default for DataCite VoR DOIs** (Zenodo) |
| doi.org `doiRA` + content negotiation | which registration agency (Crossref, DataCite, mEDRA); CSL-JSON | all DOIs | inherits the RA's license | inherits the RA's limits | yes (per RA) | – | **default** for the agency lookup only |
| **dblp** search API + `rec/{key}.bib` | venue abbreviation, volume/number/pages, DOI, key | **CS only**; arXiv only for cs.*, added monthly and **never merged** with the VoR ([faq](https://dblp.org/faq/How+does+dblp+handle+arXiv+publications.html)) | CC0 (+ ODC-BY) | no key; 1–2 s between requests, 429 + `Retry-After`; **Anubis challenge (HTTP 202) on every host**, so a client needs a cookie jar | yes, the best CS BibTeX observed (`pages={1--29}`) | separate CoRR and VoR records; title search is ambiguous (egg: 3 hits) | **opt-in suggester** only |
| **OpenAlex** `api.openalex.org/works/doi:…` | merged work: VoR venue (`primary_location.source`), `locations[]` with `version` and `license`, `ids.arxiv`, `biblio` | 320M+ works, all fields; includes DataCite DOIs | CC0, redistribution allowed ([pricing](https://help.openalex.org/access/pricing/)) | no key: $0.10/day, 10/s. Free key: $1/day. Singleton free, list $0.10/1k, search $1/1k. **`mailto` ignored since Feb 2026**. 429 + `Retry-After` | website export only (account needed) | **merges** preprint and VoR into one work via `IsVersionOf`/`has-preprint`/≥99% matcher; the arXiv DOI resolves to the VoR work (egg). A conference version and a journal version stay separate | **opt-in suggester**; the only source that knew AlphaFormer apart from PMLR |
| Semantic Scholar | venue, `externalIds` (ArXiv, DOI, DBLP, …), citationCount, `citationStyles.bibtex` | 214M, all fields | S2 data is CC BY-NC / ODC-BY; API license forbids "repackage … distribute"; attribution mandatory ([license](https://www.semanticscholar.org/product/api/license)) | anonymous pool 1000/s **shared globally** (here: 429 ×3); a key gives 1/s | invalid (see §3 and the swagger example) | `externalIds` | **excluded** |
| NASA ADS | bibcode, merged arXiv+VoR, published-version authors | astronomy/physics core; arXiv outer ring | **no redistribution**, no bulk copy ([terms](https://adsabs.github.io/help/policies/terms)) | token required, 5000/day per endpoint (unauthenticated: 401) | `/v1/export/bibtex` | auto-merges arXiv and VoR | excluded (token + terms); maybe opt-in for astro-ph |
| INSPIRE-HEP | `publication_info`, `dois`, `arxiv_eprints` | HEP, gr-qc, nucl, quant-ph, … (egg gives 404) | CC0, except abstracts/keywords/emails | 15 requests / 5 s per IP | `format=bibtex` | one record holds both | excluded (out of the user's fields) |
| Unpaywall `/v2/{doi}?email=` | OA locations with version and license | **Crossref DOIs only** (no arXiv DOIs) | runs on the OpenAlex CC0 DB, but its own 2020 ToS still prohibits redistribution | email param, 100k/day; `/v2/search` retired 2026-09-18 | – | per-location `version` | optional OA-PDF finder for `doi:` entries without a PDF; never metadata |
| PubMed E-utils / Europe PMC | PMID/PMCID, MeSH | biomedical (egg: `hitCount 0`) | NLM notice; Europe PMC copyright | 3/s, or 10/s with a key; Europe PMC unstated | – | Europe PMC links preprint ↔ journal | out of scope |
| PMLR landing page | `citation_*` meta: authors, title, date, conference title, first/last page, ISSN; page BibTeX block | PMLR volumes (ICML, AISTATS, CoLT, CPAL, …) | not stated | HTML; one request | `@InProceedings` on the page (`booktitle` drops the ordinal) | **no DOIs** (no statement on [faq](https://proceedings.mlr.press/faq.html); Crossref has no ISSN 2640-3498) | **default for `web:` PMLR**, via the generic `citation_*` parser |

## 2. What peer systems use

| System @ sha | Metadata sources | Preprint → VoR | Merge policy | BibTeX produced | Evidence |
|---|---|---|---|---|---|
| paperpipe @ e2532cdad6f0 | arXiv API via the `arxiv` PyPI client; abs-page fallback; S2 graph only when the input is an S2 id | `doi` and `journal_ref` are fetched, then dropped from `meta.json` | none: arXiv only | none (only imports `.bib` via bibtexparser) | `paperpipe/paper.py:187-208`; `paperpipe/cli/helpers.py:236-237`; `PaperpipeStudy.md` §Step 3 |
| papis @ 528baa6ee37c | importers: arxiv, bibtex, crossref, dblp, doi, isbn, pmid, zenodo, pdf2arxivid, pdf2doi. Crossref via habanero with `mailto=` set to its issues URL. dblp search API plus `rec/{key}.bib` | arXiv `journal_ref` → `journal`, `doi` kept. The DOI importer is **Crossref only**, with no DataCite path | batch mode: `dict.update`, so the **last importer wins**; otherwise interactive merge | from its YAML via its own exporter | `pyproject.toml:224-237`; `papis/arxiv.py:60-62`; `papis/crossref.py:237-248`; `papis/dblp.py:17-22`; `papis/importer/doi.py:45-50`; `papis/importer/__init__.py:409-443` |
| Zotero translators @ b8ffbf0fae5f | arXiv atom API. DOI content negotiation at doi.org with `Accept: datacite+json, crossref.unixref+xml, csl+json`, dispatched by RA. PMLR via the JMLR translator, which defers to Embedded Metadata (`citation_*`) | if atom has `doi`, CN data **overwrites** type, volume, issue, pages, date, ISSN and publicationTitle; authors and title stay from arXiv. Otherwise it sets `DOI = 10.48550/arXiv.<id>` | field-by-field overwrite from the VoR | via Better BibTeX | `arXiv.org.js:245,393-396,427-464`; `DOI Content Negotiation.js:103-130`; `Journal of Machine Learning Research.js:5,93-94` |
| JabRef @ fcdd8e86016e | arXiv API, then the arXiv-issued DOI (DataCite) for AUTHOR ("better formatted") and KEYWORDS, then the user DOI for DOI, PUBLISHER and KEY. Agency via `doi.org/doiRA`; `Accept: application/x-bibtex`; mEDRA special-cased. Rate limiters: DataCite 1000 / 5 min, Crossref 50/s, adjusted dynamically from response headers. Crossref search adds `mailto` | via the user-issued DOI in the arXiv record | ordered overwrite of fixed field sets; warns (does not fail) when the fetched DOI differs from the requested one | doi.org BibTeX, cleaned up | `ArXivFetcher.java:65-100`; `DoiFetcher.java:57-67,139-171,225-240`; `CrossRef.java:57-63`; `DBLPFetcher.java:34,49`; also `OpenAlex.java`, `SemanticScholar.java`, `INSPIREFetcher.java`, `AstrophysicsDataSystem.java` |
| Better BibTeX @ a43de5246aba | **fetches nothing**: it exports Zotero items | n/a | n/a | biblatex `eprinttype`/`eprint` from arXiv ids | `translators/bibtex/biblatex.ts:644-663` |
| pubs @ f3fc571e9983 (2023) | arXiv atom; doi.org `Accept: application/x-bibtex` | if atom has a DOI, it **returns the DOI BibTeX instead** and discards the arXiv data (`try_doi`) | replace wholesale | `@article` with eprint fields, or the raw Crossref BibTeX | `pubs/apis.py:80-84,144,173-201` |
| arxiv-mcp-server @ aeb82ecf0e3d | arXiv atom only for BibTeX; S2 only for the citation graph (key recommended) | ignored | none | `@misc` with title, author, year, eprint, primaryClass, url | `tools/export_citations.py:133-154`; `tools/citation_graph.py:29,43` |
| arxiv2bib @ e40d02e18b45 | arXiv atom over plain `http://` | `Note = journal_ref`, `DOI = arxiv:doi` | none | `@article` | `arxiv2bib.py:131-132,174-194,235` |
| doi2bib @ 243825e79542 (2020) | Crossref `/works/{doi}/transform/application/x-bibtex` | n/a | none | raw Crossref BibTeX | `doi2bib/crossref.py:13,29` |
| zotero-mcp @ c0193115e602 | OA-PDF chain: Unpaywall → OpenAlex → arXiv-from-Crossref → S2 | via Crossref | first hit wins | n/a | `tools/_helpers.py:2428-2554` |
| research-papers-plugin @ fa13501acba0 | `arxiv` + `semanticscholar` libraries; Unpaywall for PDFs | S2 externalIds | – | – | `scripts/fetch_paper.py:4,38-52,123-127` |
| mcp-ads-arxiv @ 6ebd745b4892 | ADS search (needs `ADS_API_TOKEN`) plus the arXiv atom | ADS | – | – | `src/mcp_ads_arxiv/ads.py:12-28` |
| own ehypergraph `gen_bib.py` (unversioned: "main has no commits") | offline: `metadata.atom` authors plus a hand-kept `BIB` table "checked against arXiv, Crossref, DataCite or the publisher's page" | by hand | **fail loud**: no full author list, duplicate key/eprint/DOI, INDEX/BIB DOI mismatch, first-author mismatch, no link | own emitter, fixed field order | `scripts/gen_bib.py:15-25,441-479,486-534` |

Takeaways:

1. Everyone keys on the arXiv atom API.
2. The tools that do reach the VoR do it only through the arXiv `doi` field: Zotero, JabRef, pubs, and arxiv2bib (as a note). None of them title-searches automatically.
3. Merge policies are either "last writer wins" (papis, pubs, Zotero) or "warn" (JabRef). No peer fails loud, so the `gen_bib` rules are refpipe's differentiator.
4. Only Zotero has a non-DOI path (Embedded Metadata), and that is exactly what PMLR needs.

## 3. Live comparison (12–14 requests per paper, polite)

Settings: `User-Agent: refpipe-study/0.1 (mailto:…)` with `mailto=` on Crossref/OpenAlex and `email=` on Unpaywall. arXiv hosts were spaced ≥3.1 s apart, all others ≥1 s.

### A. AlphaPROBE, `arxiv:2602.11917v1` (cs.AI)

| Source | Authors | Title | Date/year | Venue / type | DOI | License | Notes |
|---|---|---|---|---|---|---|---|
| arXiv atom | 9, `Taian Guo` … `Ming Zhang` | AlphaPROBE: … On-graph biased evolution | published 2026-02-12 | – (no journal_ref) | – | **absent from atom** | latest version only (`v1`) |
| OAI `arXivRaw` (oaipmh.arxiv.org) | 9 as one comma string | same | v1 2026-02-12, 537kb | – | – | `http://creativecommons.org/licenses/by/4.0/` | `submitter` |
| abs page | `citation_author` "Guo, Taian" (split) | same | 2026/02/12 | – | – | CC BY 4.0 link | Highwire meta |
| `arxiv.org/bibtex/<id>` | 9 | same | 2026 | `@misc`, `primaryClass={cs.AI}` | – | – | key `guo2026alphaprobealphaminingprincipled` |
| DataCite `10.48550/arXiv.2602.11917` | 9, **familyName/givenName split** | same | 2026 | Preprint, publisher arXiv | itself | `cc-by-4.0` (SPDX) | `version: "1"`, no relatedIdentifiers |
| doi.org `x-bibtex` → data.crosscite.org | 9 "Guo, Taian" | same | 2026 | `@misc` | `10.48550/ARXIV.…` | `copyright=` | key `https://doi.org/10.48550/arxiv.2602.11917`; FOS keyword duplicated |
| Crossref `query.bibliographic` | – | top 3 unrelated ("Biased Graph" ×2, a thesis) | | | | | arXiv DOIs are DataCite, not Crossref |
| dblp | 9 | same | 2026 | CoRR `abs/2602.11917` (`@article`) | `10.48550/ARXIV.2602.11917` | – | `DBLP:journals/corr/abs-2602-11917` |
| OpenAlex `W7128813282` | 9 | same | 2026 | preprint, source arXiv | arXiv DOI | `cc-by` | `oa_status: green` |
| Semantic Scholar | **`Tai-An Guo`, `Bin-Qi Chen`, `Hong-Jun Ding`, `Jin-Sheng Huang`** (4 of 9 altered) | same | 2026-02-12 | venue "arXiv.org", journal "ArXiv" | DOI, ArXiv, DBLP, CorpusId | – | `citationCount: 8`; BibTeX `@Article` with both `booktitle={arXiv.org}` and `journal={ArXiv}` |

Verdict: arXiv atom + OAI is complete for a preprint. Every source that carries an author list agrees with arXiv except S2.

### B. egg, `arxiv:2004.03082v3` (cs.PL), VoR POPL 2021

| Source | Authors | Title | Date/year | Venue / type | DOI | License | Notes |
|---|---|---|---|---|---|---|---|
| arXiv atom | 6 | egg: Fast and **E**xtensible **E**quality **S**aturation | published 2020-04-07, updated 2020-11-07 | `journal_ref: POPL 2021` (free text); comment "25 pages, 15 figures, POPL 2021" | `10.1145/3434304` (author-asserted) | absent | latest v3 |
| OAI `arXivRaw` | 6 (string) | same | v1 2020-04-07, v2 2020-07-10, v3 2020-11-07, with sizes and `source_type D` | journal-ref | doi | **CC0 1.0** | |
| `arxiv.org/bibtex` | 6 | same | **2020** | `@misc`, `primaryClass={cs.PL}` | `doi={https://doi.org/10.1145/3434304}`: a URL in the doi field | – | key `willsey2020eggfastextensibleequality` |
| DataCite `10.48550/arXiv.2004.03082` | 6 split | arXiv title | publicationYear 2020; Submitted/Updated dates for v1–v3 | Preprint | **`IsVersionOf 10.1145/3434304`** | `cc0-1.0` | `version: "3"`; record `updated` 2022-02-26 |
| Crossref `/works/10.1145/3434304` | 6 | egg: Fast and **e**xtensible **e**quality **s**aturation | issued 2021-01-04 | journal-article; *Proceedings of the ACM on Programming Languages* (short *Proc. ACM Program. Lang.*), vol 5, issue `POPL`, page `1-29`, ACM | – | `https://creativecommons.org/licenses/by/4.0/` | `relation: {}`: **no link back to the preprint**; is-referenced-by 194 |
| doi.org `x-bibtex` (= Crossref `/transform`) | "Willsey, Max and …" | lowercase | 2021, `month=Jan` | `@article`, journal full name, `number={POPL}` | `DOI=` | – | single line, key `Willsey_2021`, `pages={1–29}` (U+2013), `url={http://dx.doi.org/…}` |
| dblp search | – | – | – | **3 hits**: `pacmpl/WillseyNWFTP21` (2021, 10.1145/3434304), `cacm/WillseyNWFTP26` (CACM 2026, **10.1145/3815481**), `cacm/Polikarpova26` (Technical Perspective, 10.1145/3816032) | | | title search is ambiguous |
| dblp `.bib` | 6, one per line | lowercase (`{ACM}` braced) | 2021 | `@article`, `journal={Proc. {ACM} Program. Lang.}`, `volume={5}`, `number={{POPL}}`, `pages={1--29}` | `doi` + `url` | – | `DBLP:` key, `timestamp`, `biburl`, `bibsource` |
| OpenAlex | 6 | lowercase | 2021 | article in PACMPL. **The arXiv DOI and the ACM DOI resolve to the same work `W3099525000`**, with locations publishedVersion (`cc-by`) and arXiv submittedVersion (`public-domain`) | ACM | – | `oa_status: diamond` |
| Unpaywall | 6 (`z_authors`) | lowercase | 2021 | journal-article; best location: publisher PDF `cc-by`; also arXiv `submittedVersion` | – | – | **`oa_status: gold`** (OpenAlex says `diamond` for the same DOI) |
| Semantic Scholar | **429 ×3** (anonymous; immediately, then after 12 s and 30 s backoff) | | | | | | |
| INSPIRE `/api/arxiv/…` | 404 "PID does not exist" (not HEP) | | | | | | |
| ADS | 401 `Missing "Authorization"` | | | | | | |
| Europe PMC | `hitCount 0` | | | | | | |

Conflicts a merge must handle: title case (arXiv vs Crossref), year (preprint 2020 vs VoR 2021), license (preprint CC0 vs VoR CC-BY), and the free-text `journal_ref` vs Crossref's structured venue.

### C. AlphaFormer, PMLR v328 `huang26a` (CPAL 2026)

| Source | Result |
|---|---|
| PMLR landing page `citation_*` | 5 authors (`Haotong Huang` … `Tianlong Chen`). `citation_publication_date 2026/04/06`; `citation_conference_title` "Third Conference on Parsimony and Learning"; publisher PMLR; pages 61–82; ISSN 2640-3498; **no `citation_doi`**. The PDF is on `raw.githubusercontent.com/mlresearch/v328`. The page links OpenReview `tpnr6ZHSBD` |
| PMLR page BibTeX | `@InProceedings{pmlr-v328-huang26a`, `booktitle = {Conference on Parsimony and Learning}` (drops "Third"), `pages = {61--82}`, `year = {2026}`, 7 editors, `volume = {328}`, `series = {Proceedings of Machine Learning Research}`, `month = {23--26 Mar}`, `publisher = {PMLR}`, plus `pdf`, `url`, `abstract` |
| arXiv `ti:"AlphaFormer"` | 0 results: no preprint |
| Crossref `query.bibliographic` | top 3 unrelated. #1 is Kamienny et al., "End-To-End Symbolic Regression with Transformers" (NeurIPS 2022, 10.52202/068431-0746), a near-title trap |
| dblp | "AlphaFormer": 0. `stream:conf/cpal: year:2026:` gives 0; `conf/cpal` overall gives 87 (CPAL 2025 = v280), so **not indexed yet** |
| OpenAlex search | `W7238640502`: 5 authors, 2026-04-06, conference-paper, source "Proceedings of Machine Learning Research", **`doi: null`, biblio pages null, license null** |
| Semantic Scholar `search/match` | 404 "Title match not found" |

Verdict: no DOI exists. The canonical id should be `web:https://proceedings.mlr.press/v328/huang26a.html` (or `file:sha256:` + `url`). Metadata comes from the landing page's `citation_*` meta; the PMLR BibTeX block is a cross-check.

### Operational observations

- **Crossref** (with `mailto`): `x-rate-limit-limit: 10`, `x-rate-limit-interval: 1s`, `x-concurrency-limit: 3` (`B_crossref_work.json.hdr.json`).
- **OpenAlex** without a key: `X-RateLimit-Limit-USD: 0.1` per day. A singleton `/works/doi:…` cost $0; a `search` cost $0.001 (10 credits) (`C_openalex_search.json.hdr.json`).
- **dblp:**
  - Every request (custom UA, `curl/8.7.1`, the uni-trier mirror, `rec/*.bib`) got **HTTP 202 with an Anubis "metarefresh" challenge**.
  - Honouring the `Refresh: 2; url=…pass-challenge…` header set a `dblp_org-auth` cookie, even though the pass endpoint itself returned 500. After that the API returned 200.
  - One search returned a 500 "API error" page carrying a funding appeal.
  - A refpipe dblp client therefore needs a cookie jar and the refresh dance. It should stay opt-in.
- **SSRN:** `doi.org/doiRA/10.2139/ssrn.5774302` returns `RA: Crossref`, and Crossref returns `type: posted-content` with publisher Elsevier BV (`D_*.json`). `ssrn:<n>` therefore resolves through Crossref as DOI `10.2139/ssrn.<n>`.
- **arXiv BibTeX** endpoint `https://arxiv.org/bibtex/<id>` exists and returns `@misc`. It is not usable verbatim (the doi field holds a URL).

## 4. Recommended pipeline (answer to Q19)

### 4.1 Resolution order per canonical id

| Id | Step 1 (always) | Step 2 (always) | Step 3 (if a VoR DOI is asserted) | Never automatic |
|---|---|---|---|---|
| `arxiv:` | atom API (existing `metadata.atom` layer) | OAI-PMH `GetRecord metadataPrefix=arXivRaw` on the arXiv lane, saved as `oai-arxivraw.xml`. Supplies the license URL, every version with date, size and `source_type`, plus journal-ref and doi | `doi.org/doiRA/<doi>` → Crossref `/works/<doi>?mailto=`, or DataCite `/dois/<doi>`, on the Crossref/DataCite lanes | title search; S2 |
| `doi:` | `doiRA` → Crossref or DataCite JSON | if the record names an arXiv preprint (Crossref `relation.has-preprint`, DataCite `IsVersionOf`/`HasVersion` on 10.48550), report it; do not auto-add it | – | title search |
| `ssrn:` | as `doi:10.2139/ssrn.<n>` (Crossref posted-content) | | | |
| `web:` (PMLR, OpenReview, ACL Anthology, …) | GET the landing page and parse Highwire `citation_*` meta (title, authors, date, conference/journal title, first/last page, `citation_doi`, `citation_pdf_url`) | if `citation_doi` exists, go to Step 3 | | scraping BibTeX blocks (keep only as a cross-check) |
| `file:sha256:` | none: the manifest `[papers.x.bib]` must supply the fields, or the user passes `--doi`/`--url` | | | |

- An atom DOI with the prefix `10.48550/` is arXiv's own DOI, not a VoR.
- The DataCite record of the arXiv DOI is an **optional cross-check**, not a default. Its `relatedIdentifiers` duplicates atom `<arxiv:doi>`; the record for egg was last updated 2022-02-26 [INFERENCE: it can lag arXiv].
- One DataCite feature is worth using later: its `familyName`/`givenName` split. It would replace `gen_bib`'s hand-kept `NAME_FORMS` table (`Sacerdoti Coen, Claudio`, …).
  - arXiv OAI `metadataPrefix=arXiv` is the first-party equivalent: it "Includes author names separated out" ([oa](https://info.arxiv.org/help/oa/index.html)), and the `arXiv.xsd` has `keyname`/`forenames`.
  - Choose between `arXiv` (split names + license) and `arXivRaw` (versions + license) for the single OAI request. Both carry `doi` and `journal-ref`. I recommend `arXivRaw`, because `status` needs the versions and names can come from DataCite on demand. [INFERENCE: I did not fetch the `arXiv` format for these papers.]

### 4.2 Opt-in discovery: `refpipe meta suggest <slug>`

- Use it when atom has a `journal_ref` but no DOI, or for `web:`/`file:` entries.
- It queries OpenAlex (`search`, $0.001 each) and Crossref `query.bibliographic`, and dblp only with `--dblp`. It prints candidates with title-similarity, first-author and year checks.
- It **never writes**. The user or skill copies a DOI into the manifest (`[papers.x] doi = …`), and the next `sync` does Step 3. This matches the spec's "a title search returns candidates and never picks one".
- `refpipe status` reports arXiv entries whose atom gained a `journal_ref`/`doi` since the last fetch ("published since").

### 4.3 Merge rules (fail loud, like `gen_bib.py`)

| Field | Source, in priority order | Conflict check (an abort names both sources and the override key `[papers.<slug>.bib]`) |
|---|---|---|
| authors (list, order) | manifest override > arXiv atom (arxiv ids) / Crossref or DataCite (doi ids) / `citation_author` (web) | if a VoR exists: same count and the same NFKD-casefolded family names in order, else abort. Keep `NAME_FIXES`/`NAME_FORMS` as manifest overrides |
| title | override > id registry (arXiv for arxiv ids) | VoR title must equal the arXiv title after casefold and punctuation strip, else abort (a retitle needs an override). Case-only differences are recorded, not fatal |
| year | override > VoR `issued` year > arXiv v1 `published` year (what arXiv and DataCite use) | – |
| venue, volume, issue (number), pages, publisher, entry type | override > Crossref/DataCite of the asserted DOI > `citation_*` meta | never parsed from `journal_ref`, which is display-only and triggers a `status` hint |
| doi | override > atom `<arxiv:doi>` (non-10.48550) > `citation_doi` > none | override ≠ atom DOI → abort. DOI from title search → never |
| eprint | arXiv id without version; `archivePrefix = arXiv`, `primaryClass` from atom | duplicate eprint/DOI/key across the project → abort (existing rule) |
| license | layer-specific: `arxiv_license` from OAI → SPDX; `vor_license` from Crossref `license[]` | none; used for sharing decisions (preprint layers follow the arXiv license) |
| pages format | normalise `–`/`-` to `--` | – |

BibTeX is emitted by refpipe's own deterministic emitter, reusing `gen_bib.py`'s fixed field order and `tex()` escaping. Provider BibTeX is never pasted (§3 shows why). Keys come from the manifest slug, never from providers.

### 4.4 What to cache

Store, per entry: `meta.toml` plus raw responses, all CC0 or facts, so they are safe in the private git repo and in public project repos.

```toml
# papers/arxiv/2004.03082/meta.toml   (written by the CLI; never hand-edited, since overrides live in the manifest)
schema = 1
id = "arxiv:2004.03082"
title = "egg: Fast and Extensible Equality Saturation"
authors = ["Max Willsey", "Chandrakana Nandi", "Yisu Remy Wang", "Oliver Flatt", "Zachary Tatlock", "Pavel Panchekha"]
year = 2021                      # resolved (VoR issued); preprint_year below
[arxiv]
primary = "cs.PL"
categories = ["cs.PL"]
preprint_year = 2020
license = "CC0-1.0"              # from OAI arXivRaw <license>, mapped URL->SPDX
journal_ref = "POPL 2021"        # free text, display only
comment = "25 pages, 15 figures, POPL 2021"
doi = "10.1145/3434304"          # author-asserted VoR DOI
versions = [ {v = 1, date = "2020-04-07", size = "142kb"}, {v = 2, date = "2020-07-10", size = "481kb"}, {v = 3, date = "2020-11-07", size = "524kb"} ]
[vor]
doi = "10.1145/3434304"
ra = "Crossref"
type = "article"                 # mapped from journal-article
venue = "Proceedings of the ACM on Programming Languages"
venue_short = "Proc. ACM Program. Lang."
volume = "5"
number = "POPL"
pages = "1--29"
issued = "2021-01-04"
publisher = "Association for Computing Machinery (ACM)"
license = "CC-BY-4.0"
[provenance]                      # one row per raw file kept beside meta.toml
"metadata.atom"        = {url = "https://export.arxiv.org/api/query?id_list=2004.03082", fetched = "2026-12-05T13:44Z", sha256 = "…"}
"oai-arxivraw.xml"     = {url = "https://oaipmh.arxiv.org/oai?verb=GetRecord&…", fetched = "…", sha256 = "…"}
"crossref.json"        = {url = "https://api.crossref.org/works/10.1145/3434304", fetched = "…", sha256 = "…"}
[notes]
title_case_differs = "crossref"   # recorded, not fatal
```

- Keep the raw responses (`metadata.atom`, `oai-arxivraw.xml`, `crossref.json` / `datacite.json`, `landing-meta.json` for `web:`). `meta.toml` is then reproducible offline: `refpipe index --offline` re-derives it, and the `--check` gate stays network-free like `gen_bib.py`.
- Refresh only on `sync --refresh-meta` or when `status` sees an atom change.
- **Do not cache** S2 responses, OpenAlex search results or dblp search results. Discovery output is printed, not stored.
- Abstracts stay only inside the raw arXiv files. They never go into `meta.toml`, INDEX.md or references.bib (arXiv abstracts are CC0, but Crossref abstracts can be publisher-copyrighted; see `MetadataDocs.md`).

### 4.5 License-safe outputs

- `references.bib`, INDEX.md and NOTES front matter contain only bibliographic facts: authors, title, venue, year, pages, DOI, eprint and URL. These come from CC0 sources (arXiv metadata, Crossref, DataCite, dblp, OpenAlex) or are uncopyrightable facts. No abstracts, no S2-derived fields, no citation counts.
- Record `metadata_sources = ["arxiv", "crossref"]` in the bib header comment, as `gen_bib.py` does now.
- S2 stays out entirely. Its API license forbids repackaging and distribution, and its data carries per-item CC BY-NC / ODC-BY terms (`MarketAndLegal.md` §Semantic Scholar). The same no-redistribution rule applies to ADS data. Unpaywall's own ToS also forbids redistribution, although OpenAlex serves the same data as CC0, so cite OpenAlex if OA locations are ever recorded.

### 4.6 Lanes, politeness and failure

- **arXiv lane** (atom, OAI, abs, e-print, HTML): ≤1 request / 3 s, serial, per machine. This adds one OAI request per new arXiv entry, about 3 s.
- **Crossref lane:** single-record lookups only, ≤10/s and ≤3 concurrent; honour `x-rate-limit-*`.
  - `mailto` goes in the query and in the UA. Since 2026-07 Crossref rate-limits **per email**, so refpipe must take the user's own address (`REFPIPE_EMAIL` or git `user.email`) and refuse a hard-coded placeholder (papis uses its issues URL: `papis/crossref.py:244`).
- **DataCite/doi.org lane:** low volume, with an email in the UA (1000 / 5 min).
- **Opt-in OpenAlex:** optional `OPENALEX_API_KEY`. Without a key: $0.10/day, singletons free, search $0.001 each. `mailto` is ignored.
- **Opt-in dblp:** cookie jar plus the Anubis refresh.
- **On 429/503:** honour `Retry-After`; otherwise back off, then fail that entry's metadata step with a status JSON. **Never fall back to a different provider silently.**

## Answer to Q19, in one line

arXiv atom + OAI `arXivRaw` for arXiv ids. `doiRA` → Crossref or DataCite for asserted DOIs (including `ssrn:`). Highwire `citation_*` landing-page meta for `web:` (PMLR). Our own fail-loud merge and BibTeX emitter. OpenAlex, Crossref search and dblp only as print-only `meta suggest`. No Semantic Scholar, no LLM.

## Spec edits implied (for Main)

1. **Fetch pipeline step 6** becomes: arXiv atom + OAI `arXivRaw`. For an asserted VoR DOI: `doiRA` → Crossref/DataCite. Landing-page `citation_*` for `web:`. No title search, no S2, no LLM. The Crossref and DataCite lanes need the user's email.
2. **Store layout:** add `oai-arxivraw.xml`, `crossref.json`/`datacite.json` and `landing-meta.json` beside `metadata.atom`. `meta.toml` is derived from them (§4.4).
3. **Manifest example:** `[papers.alphaformer-transformer-sr] id = "web:https://proceedings.mlr.press/v328/huang26a.html"`, not `doi:10.48550/xxxx`. PMLR mints no DOIs and AlphaFormer has no arXiv version.
4. **INDEX/bib:** `refpipe index --check` stays offline. It reads only `meta.toml` and manifest overrides, renders BibTeX itself, and fails loud on the §4.3 conflicts.
5. **New opt-in command** `refpipe meta suggest <slug>` (OpenAlex, Crossref search, `--dblp`): print-only.

