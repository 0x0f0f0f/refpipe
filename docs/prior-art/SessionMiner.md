# SessionMiner: how papers and repos actually got into `references/` (omp sessions, 2026-09 → 2026-12-05)

Source: the omp `archive` (Python eval): `search`, `calls`, `grep`, `messages`, `transcript`, subagents included. The forks `01a21501`, `01a2151e-5546` and `01a2151e-b2fe` copy `01a20785`, and `01a1fe9c-*` copy `01a1f47b`. They are excluded from every count. Counts are call-level unless stated. `[INFERENCE]` marks anything not read directly in a transcript.

## 0. Coverage and gaps

- The omp archive holds sessions for only 3 of the 8 target projects: `quant/newresearch` (63 sessions), `metatheory-refresh` (3) and `Metatheory.jl` (8), plus `quant` and `quant/scratchpad`. There are **no omp sessions** for `pyfaust`, `metaphysics`, `metatheory`, `ehypergraph-experiments` (created from metatheory-refresh in `01a241d8`) or `metafreq`.
- Older ingestion happened before the archive starts (2026-09-19) or in other agents. Examples: metafreq's 65 papers, ingested in one batch on 2026-06-29 (`01a0c503` scout context), and the ~116 metatheory-refresh papers from June–July. Claude Code project dirs exist for `metatheory-refresh` and `Metatheory.jl` (`~/.claude/projects/-Users-alessandro-src-python-metatheory-refresh`, `…-julia-Metatheory-jl`). They were not mined: the archive covers omp only, and the contract forbids parsing JSONL.
- On-disk layouts, read-only, as cross-check:

| project | papers | repos | typical per-paper files |
|---|---|---|---|
| newresearch | 133 + 98 ml4t-selected + 2 books | 1 submodule | NOTES, SOURCE, arxiv-id.txt, metadata.atom (122), alphaxiv.md (122), src/ (117), paper.html (114), paper.pdf (15), paper.md (11), **overview.md (2)** |
| metatheory-refresh | 116 | 16 (vendored, .git stripped) | arxiv-id 88, alphaxiv 83, metadata.atom 53, src 45, paper.html 44, paper.pdf 28, paper.txt 24, source-url.txt 14 |
| ehypergraph-experiments | 114 (notes only) | repos.toml (15 pins) | NOTES, SOURCE, arxiv-id, metadata.atom |
| metatheory | 80 | 12 | same as refresh, older |
| metaphysics | 6 | 0 | full arXiv layer set |
| Metatheory.jl | 1 | 0 | paper.html, metadata.atom |
| pyfaust | 0 | 1 (`goethe`) | — |

- **Cross-project duplication** (on-disk `arxiv-id.txt`, version stripped): 448 (id, project) pairs cover 294 unique ids. **86 ids sit in 2–3 projects**, so 154 of the 448 copies (34%) are redundant. Almost all are in the metatheory → metatheory-refresh → ehypergraph lineage, plus 4 in newresearch. A shared store would remove these copies.

## 1. Sessions that ingested papers or vendored repos

| session | project | date | title | papers written | mode |
|---|---|---|---|---|---|
| 01a0c503-c530 | quant | 09-21 | Review automated trading project state | 0 (audit; notes "65 arXiv papers ingested 2026-06-29") | — |
| 01a1f41d-4ea9 | quant | 11-19 | ML4T: Set up ml4t trading stack repo | 0; **moved** `metafreq/references` (65 papers, 422 MB) → `newresearch/references` with `mv`; the next turn removed it from git ("that's 1.8GB") | move |
| 01a1f4c5-4815 | newresearch | 11-19 | COMPR: contrarian universes | 3 | main agent, inline |
| 01a1f4bd-650b | newresearch | 11-20 | ISSUES (turns 11–12) | 1 book (`ml4t-book/`, xberg) | main agent |
| 01a1f924-3749 | newresearch | 11-20 | BOOK: list ml4t book strategies | 7 (owner PDFs from `oldnotes/papers/` + `ml4t-book-2e`) | parent xberg → 5 note agents |
| 01a1f930-d26b | newresearch | 11-20 | BOOK: add book repo submodule | 0 papers, 1 repo (git submodule) | main |
| 01a1fec5-eb1a | newresearch | 11-21 | REPOS: Ingest alpha mining & SR papers | 11 (+3 SSRN BLOCKED) | 6 agents self-fetch |
| 01a1ff10-6ece | newresearch | 11-21 | ALPHA: Explain alphas, IC, mining | 7 | 7 agents, one paper each, self-fetch |
| 01a2039b-85b9 | newresearch | 11-22 | REFS: references organization handoff | 0 (describes the system) | — |
| 01a20785-7880 | newresearch | 11-23 | MINER | 0 papers; ~20 SR repos shallow-cloned to `scratchpad/alphamine/r4/srref/src/` by a background job | clone |
| 01a21252-b923 | newresearch | 11-25 | EGRAPH: e-graph methods for alpha mining | 20 | 5 research agents that also ingest |
| 01a21321-2165 | metatheory-refresh | 11-25 | POLY | 0 (consumer) | — |
| 01a22ccf-e234 | scratchpad | 11-30 | ALEXNT | 0 into references; "ingest" meant read a PDF and an arXiv paper ad hoc | — |
| 01a23845-61b4 | newresearch | 12-02 | SYNTH: program synthesis & e-graph papers | 20 | 6 agents self-fetch, 3–4 papers each |
| 01a23bb8-4969 | Metatheory.jl | 12-03 | EGRAPH: ultra optimizations | 0 (consumer of two libraries) | — |
| **01a24048-4c1d** | newresearch | 12-04 | PAPERS: Ingest ML4Trading selected papers | **97 new + 1 linked** (82 arXiv, 2 NeurIPS via arXiv, 13 SSRN, 1 RFS/NBER) | **parent scripted fetch → 21 note agents** |
| 01a241d8-14ac | metatheory-refresh → ehypergraph-experiments | 12-04 | OSS: prepare repo for open source | 0 new; audited 116 dirs; rebuilt bib (160 entries); wrote `repos.toml` + `fetch_references.py` | audit + rewrite |

Total written in the archive window: 166 NOTES.md (newresearch) plus 2 books. Write counts per session come from `calls(tool="write", match="references/(papers|ml4t-selected-papers)/*/NOTES.md")`.

## 2. Steps actually executed, with evidence

### 2.1 Discovery and id resolution
- **Listing scrape** (`01a24048`, entries `7a5c7aba`, `034e816a`, `8414c01d`): urllib fetch of ml4trading.io pages 1–6 (page 6 = page 5), regex parse of `<article class="research-card">`, then 98 detail pages with a ThreadPoolExecutor(8). The arXiv id comes from `data-source-id="arxiv:…"`. Otherwise the "Primary source" link is read: SSRN `abstract_id=`, doi.org, NeurIPS proceedings. Result: `Counter({'arxiv': 82, 'title': 12, 'zotero': 3, 'https': 1})`.
- **Given ids.** The parent puts the arXiv id and slug in the task (`01a1ff10`, `01a1fec5`, `01a23845`). Titles without ids go to arXiv API title search, which hit 429 (`01a23845` SynthVenues and EgraphsVenues: `export.arxiv.org/api/query?search_query=ti:…`), or to `web_search` (`01a24048` `5e5ecf52` found the moved SSRN 7149560).
- **Version.** Bare id at ingest. The version is recorded only in SOURCE.md from `metadata.atom` (`arxiv:…v2`). The key year is the first arXiv version's year, or the venue year. None of these sessions pins `vN` in the folder name or the id file.

### 2.2 Dedup before ingest (judgment-heavy, ad hoc)
- `01a24048` `1910dd60`: index `references/papers/*/arxiv-id.txt` → `HAVE 2610.15488 alphapilot-adaptive-mining`. `57e3e12b`: front-matter `arxiv` + difflib title match (cutoff 0.8). Decision: **"already in papers/, link there"**. `ml4trading.md` was added inside `papers/alphapilot-adaptive-mining/`, `SOURCE.md`/`NOTES.md` were edited (`805afe7d`), and SELECTION.md links `../papers/<slug>/`.
- `01a1fec5` context rule: "First check the paper is not already in `references/INDEX.md` (grep its arXiv ID/title); if present, skip and report." Name collision handled by hand: FactorEngine 2603.16365 vs existing `keskin-2026-factor-engine` (2602.14138).
- `01a23845` and `01a1ff10` rule: "Use exactly the directory slug your task assigns. If it already exists, stop and report."

### 2.3 Fetch endpoints, order, validity checks
Canonical order from the skill (`metafreq/.agents/skills/read-arxiv-paper/SKILL.md:49-130`) and as executed:

| layer | endpoint | validity check actually used |
|---|---|---|
| metadata | `http://export.arxiv.org/api/query?id_list=<id>` (skill; **http, no `-L`**) → later `https://export.arxiv.org/…` | non-empty; `<entry>` present |
| alphaXiv full text | `https://www.alphaxiv.org/abs/<id>.md` | `code==200 and len>3000 and not startswith(("<!DOCTYPE","<html","{"))` (`/tmp/ml4t_fetch.py`) |
| alphaXiv overview | `https://www.alphaxiv.org/overview/<id>.md` | `len>1000`; the 404 stub is 49 bytes, "No intermediate report available" |
| arXiv HTML | `https://arxiv.org/html/<id>` (ar5iv `https://ar5iv.labs.arxiv.org/html/<id>` for old papers) | `code==200 and len>10000 and "<math" in t and "No HTML for" not in t`; agents also ran `grep -c '<math'` |
| LaTeX e-print | `https://arxiv.org/e-print/<id>` → `source.tar.gz` | `file -b`: PDF → rename `paper.pdf`; gzip/tar → `tarfile.extractall(filter="data")`; on `ReadError` → single gzipped tex → `src/main.tex`; >50 MB → only `.tex .bib .bbl .sty .cls` |
| PDF (non-arXiv) | SSRN `Delivery.cfm?abstractid=<id>&mirid=1` (in-browser fetch), NBER `/system/files/working_papers/wNNNNN/wNNNNN.pdf`, PMLR raw GitHub assets | `content-type` pdf; `pdfinfo` pages/dates; `file -b` |

- The whole deterministic fetcher is `/tmp/ml4t_fetch.py`, written in `01a24048` entry `b3d7dba3` (full text retrieved). It is idempotent (skips existing layers), writes `.tmp` files and renames them only when valid, and records a status JSON per slug. It runs **two threads: one arXiv worker (atom → html → e-print, `sleep 3/2/2`) and one alphaXiv worker (`sleep 1`)**. 83 papers took **801 s** (`c5c08e87`) with **0 rate-limit errors**. Outcomes: HTML ok 82/82, alphaxiv.md ok 83/83, overview 28 ok / 55 missing, e-print tar ok 83/83.
- Self-fetch agents ran the same curls inline, e.g. `01a1ff10` IngestAlphaR1 `fe2e830b`. In that call `metadata.atom` came back **301 / 0 bytes** (`http://` without `-L`), and the agent refetched with https.
- **Main .tex detection and `\input`:** agents do this by hand each time. `cat src/00README.json` (arXiv's `"usage":"toplevel"`), `grep -l '\\documentclass'`, `grep -n 'input{\|include{'` (`01a24048` B11Lob entries `c2f7fdb2`, `6e4f0790`, `57da4554`). Entry points recorded in SOURCE.md included `IEEE-conference-template-062824.tex`, `00-main.tex`, `shadow_pov.tex` and `manuscript.tex`. No `\input` flattening tool exists. The CONTEXT says "entry point = the .tex with `\documentclass`/`\begin{document}`, follow `\input`".

### 2.4 Non-arXiv sources
- **SSRN** (`01a24048` `7613c6bf` → `688fd357`): curl → **403** (Cloudflare) for abstract and Delivery URLs. Headless WebKit → "Just a moment…". The shared Chrome daemon crashed (exit 134), and no relay was available. A **headed WebKit** tab passed the check; then in-page `fetch(Delivery.cfm…&mirid=1, {credentials:'include'})` → base64 → `paper.pdf`. Result: 12/13 saved. #59 returned **410 "removed from SSRN"**; `web_search` found revised SSRN 7149560, and SOURCE records both ids.
- Earlier, `01a1fec5` IngestSSRNMerlini had no browser path: **BLOCKED ×3**, and the user was asked to download them manually.
- **Journal paywalls** (RFS): `dachxiu.chicagobooth.edu` failed DNS. The NBER w25398 PDF was used (`1a838718`), compared to SSRN 3159577 with `pdfinfo` + `pdftotext -l 1` (`3dd9cc4f`), and the journal DOI kept in front-matter. Crossref `api.crossref.org/works/<doi>` was used for pages and venue (P4Gkx, Bibliography).
- **PMLR** (`01a1fec5` AlphaFormer): arXiv title search first, then the PDF via `raw.githubusercontent.com/mlresearch/v328/main/assets/…`. Front-matter label "PMLR".
- **Owner-supplied PDFs** (`01a1f924`): the parent copies the PDF into the slug dir and runs xberg; SOURCE says "Supplied by the owner on 2026-11-20 from `oldnotes/papers/<file>`". For 151 Trading Strategies, the Spanish LaTeX source (arXiv 1912.04492) gave exact equations for the English SSRN text.
- **Not observed:** an OpenReview 403 (no strict match); "Host not in allowlist" sandbox errors.

### 2.5 PDF → text, equations from rendered pages
- **xberg command (identical in 3 sessions):** `xberg extract paper.pdf --content-format markdown --page-markers true -o paper.md --no-config-discovery` (xberg 1.4.2; `01a1f4bd` turn 12, `01a1f924` context, `01a24048` `82c3029c`).
- **Marker check:** `grep -c '<!-- PAGE'` == `pdfinfo` Pages (`478d50a8`; every marker count equalled the page count). xberg warns "Some glyphs…" and "page_boundaries" on OCR'd PDFs.
- **Equations and tables:** `pdftoppm -r 110 -png -f N -l N paper.pdf /tmp/<slug>`, then `read` the PNG (CONTEXT `01a24048`, `01a1f924`; `-r 150` in `01a23845` IngestPriorsMDL). N comes from the `<!-- PAGE N -->` marker. The SSRN P-agents read 13–32 pages each this way (e.g. P3 had 32 `read` calls).
- **Book:** `ml4t-book/book.md` (21,169 lines). NOTES.md holds a chapter → line-range map, so agents read `book.md:12235-13212` and never load the whole book.

### 2.6 Slug and key
- **Slug:** chosen by the parent (LLM judgment; a 98-slug literal list in `52ca70fd`), short kebab-case topic words, not author-year.
- **Key:** `<first-author-surname>-<year>-<short>`, ASCII-folded, surname spaces and hyphens removed (`castellanosmacias-2026-…`). Collision check against INDEX.md and every NOTES front-matter. The audit regex `[a-z]+-\d{4}-[a-z0-9-]+` checks year-in-key (`98c3a8e5`).

### 2.7 NOTES.md / SOURCE.md (agent work)
- **Front-matter:** `type, key, title (quoted), authors (surnames), year, venue?, arxiv (quoted), doi?, url, slug, summary (>), consult_for (>)`.
- **Sections:** Cite as; TL;DR; When to consult; Key contributions; Method; Results; Assumptions & limitations; Open questions; References to follow up; File map. Length 100–250 lines (observed 122–252, mean 197).
- **Rules:** equations verbatim from `src/*.tex` or HTML `alttext`; numbers from LaTeX tables, never from the alphaXiv flattened text; `[INFERENCE]` marks; repo-specific "When to consult" pointing at real `tasks/*.md` / `docs/*.md` (agents grep first).
- **SOURCE.md:** arXiv id + version + date from atom, fetch date, each layer and its size, entry-point .tex, equation fidelity, companion code URL (not cloned), selection provenance. For PDFs: pages, bytes, `shasum -a 256`, `pdfinfo` creation date, xberg command, and a "What `paper.md` lacks" section.
- **Acceptance check given to agents:** `python3 -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]).read().split('---')[1])" <path>`.

### 2.8 INDEX.md / references.bib
- The skill says INDEX is "rendered from front-matter" and bib comes from `scripts/gen_bib.py`. newresearch had **no generator**, yet INDEX claimed "auto-generated". Each session rebuilt one ad hoc:
  - `01a1f4c5`: eval + hand edit;
  - `01a1f924`: eval importing `../metafreq/scripts/gen_bib.py`;
  - `01a1fec5`: **hand-edited INDEX rows and hand-written `@article`** with surnames only;
  - `01a1ff10`: `integrate()` eval + dry-run diff;
  - `01a21252`: `mdfind -name gen_bib.py` then eval;
  - `01a23845`: throwaway `/tmp/refgen/gen.py`, checked to "reproduce both existing files byte for byte";
  - `01a24048`: finally committed `references/gen_index.py` (full text retrieved; entry `6f22b0a7` area). It covers sections papers + ml4t-selected, rows sorted year desc then key asc, link labels arXiv/PMLR/SSRN/DOI/web, bib formatting imported from metafreq `gen_bib.py`, and stderr `DUPLICATE KEY`.
- **ehypergraph-experiments** (`01a241d8` Bibliography): `scripts/gen_bib.py` rewritten (35.9 KB, `--check` mode, INDEX-line parser, refuses duplicate key, duplicate eprint and "et al." without full authors); every bib row verified against arXiv API, Crossref and dblp → 160 entries.

### 2.9 Batch ingestion (the 98 ml4t-selected papers, `01a24048`)
1. Scrape list → cards JSON → SELECTION.md (grouped by venue) + per-paper `ml4trading.md` (curator card).
2. Test the fetcher on one paper (8 s), then run it in the background (`async`, 1800 s timeout).
3. In parallel: SSRN via the headed browser, NBER, xberg for 14 PDFs.
4. 17 arXiv batches of 5 + 4 PDF batches. **Spawning is gated on fetch progress**: `spawn_ready()` reads the status JSON and launches a batch once every slug in it has `src`.
5. Note agents are told raw layers are present: "do not re-fetch".
6. Parent audit: required fields, slug match, arXiv match, ≥70 lines, layer presence, duplicate keys, `*.tmp` leftovers → `98 complete of 98`.
7. Regenerate INDEX + bib; link check (`8ed313ee`); `git status` confirms no stray edits; `rm` the /tmp scripts.

Rate limiting: one serial arXiv thread with 2–3 s sleeps and a separate alphaXiv thread. No agent touched arXiv.

### 2.10 Repo vendoring
- **newresearch** (`01a1f930` 13:48): `git submodule add --depth 1 https://github.com/stefan-jansen/machine-learning-for-trading.git references/repos/machine-learning-for-trading` + `git config -f .gitmodules submodule.<path>.shallow true`. `.gitignore`: `/references/*` + `!/references/repos/`. Update with `git submodule update --remote --depth 1`. No license capture. ml4t libs live in `vendor/` as pinned release submodules (`01a1f41d` turn 4).
- **metatheory-refresh** (pre-archive): shallow clones with **`.git` removed, files tracked in the parent repo** (~19.7k third-party files; mathlib4 ~8.7k files, not a gitlink). `AGENTS.md` overlays sat *inside* upstream trees. In `01a241d8`, `git -C repos/<r> rev-parse HEAD` returned the **parent's** commit (`0c59f29…`) for every repo, so the original pins were lost. They were reconstructed as upstream HEAD on 2026-12-04 or tags (llvmlite v0.47.0, mathlib v4.30.0 to match `lean-toolchain`).
- **License detection:** `ls | grep -iE '^(licen[cs]e|copying)'` + `head -c 400`, GitHub API `api.github.com/repos/<o>/<r>` `.license` (Quasar → NOASSERTION), author fields from `setup.cfg`/`pyproject.toml`/README citation blocks.
- Output **`references/repos.toml`** (`[name] url, commit (40-hex), license (SPDX), note`) + **`scripts/fetch_references.py`**:
  - stdlib only; `--repos/--papers/--only/--dry-run`;
  - clone + detached checkout at the pin; skips a clone already at the pin and reports one at a different commit;
  - downloads `paper.pdf` + `src/` for every `papers/*/arxiv-id.txt`, `ARXIV_DELAY_S = 3.0`;
  - smoke-tested in `/tmp/frt` (`--only rewalt` twice, idempotent).
- **scratchpad alphamine** (`01a20785`): a background shallow clone of ~20 SR/GP repos into `r4/srref/src/<repo>/`. Agents were told "Never clone yourself", with a fallback to `raw.githubusercontent.com/<o>/<r>/<branch>/<path>`. No pins recorded [INFERENCE: no commit capture seen].

## 3. Failure taxonomy (counts)

Strict result regexes, false positives from read-tool line numbers removed; "calls" = tool calls whose args hit an ingest host.

| failure | count | where | root cause → refpipe implication |
|---|---|---|---|
| arXiv API 429 / "Rate exceeded." (14-byte body) | **14 calls, 3 sessions** (01a23845 ×7, 01a1fec5 ×4, 01a1f41d ×3) | parallel self-fetch agents; even with `sleep 4` + retry rule | one process-wide arXiv token bucket (≥3 s); 0 errors in the serial 83-paper run |
| Crossref 429 | 4 (01a1f41d, 01a23845, 01a241d8) | bulk DOI checks | polite pool `mailto=` + backoff |
| Semantic Scholar 429 | 3 | unauthenticated API | avoid or key |
| export.arxiv.org `http://` → 301, 0-byte `metadata.atom` | ≥3 (01a1ff10 ×2, 01a23845, 01a1fec5) | **skill uses `http://` without `-L`** | https + follow redirects + non-empty check |
| alphaXiv overview 404 stub (49 B) | 55/83 in 01a24048 (66%); also flagged in 01a21252, 01a23845, 01a1fec5, 01a1ff10 | not generated | treat as optional; never write stubs |
| alphaXiv full-text 404 | **0** observed (83/83 ok in 01a24048) | — | keep the HTML fallback anyway |
| arXiv HTML missing ("No HTML for this paper" / 404) | 2 + 3–4 (01a21252; 01a1f41d, 01a1f47b reads) | old or unconverted papers | ar5iv fallback; `<math` + size check |
| e-print is PDF (no LaTeX) | 2 (101 Formulaic Alphas in 01a1ff10; one in 01a23845) | author opted out | record fidelity = "rendered pages" |
| SSRN 403 / Cloudflare | **29 calls, 9 sessions**; 8 "Just a moment / Verify you are human" | curl never works | needs a real browser or the user; 01a1fec5 → 3 BLOCKED; 01a24048 → 12/13 via headed WebKit |
| SSRN removed (410) | 1 | paper withdrawn and reposted | search for a successor id; record both |
| Publisher 403 (ScienceDirect 19, ACM DL 11, Wiley 9, OUP/INFORMS/T&F 4) | ~43 calls | bot walls | author copies / NBER / RePEc; mostly research reads, not ingests |
| DNS failure (`Could not resolve host`) | 4 (dachxiu.chicagobooth.edu, advances.science, …) | dead hosts | fallback list |
| Sandbox host allowlist | 0 | — | the skill's edge case was never hit in omp |
| Broken `\input` | 0 explicit reports | agents read `\input` by hand | flattening is cheap to automate |
| **Destructive cleanup** `rm */overview.md` run in `references/papers/` | **2 incidents**: 01a21252 GuidedSearchLibrary deleted overview.md in **45** folders (refetched); 01a23845 IngestPriorsMDL repeated it | intended to delete the 49-byte stubs | CLI never writes stubs; agents get no shell over the store; store read-only to agents |
| Duplicate dirs, same arXiv id | 2 pairs (metatheory-refresh: `directed-univalence{,-simplicial}` 2407.09146; `omelets-onions` / `egraphs-modulo-theories` 2504.14340) | slug chosen without an id lookup | key the store by canonical id |
| Duplicate / empty keys | `chen-2026-timevista`, `baek-2025-discrete-jepa`, empty or one-letter `key:` (newresearch, B14Portfolio report) | hand edits | generator refuses duplicates |
| Hallucinated metadata | 8 bib rows with fabricated or wrong authors/titles (metatheory-refresh `MANUAL` list); 3 wrong arXiv ids in `e-hypergraphs/NOTES.md` | LLM-written bib | bib only from atom/Crossref, never LLM |
| Lost commit pins | 15 repos (metatheory-refresh) | `.git` stripped when vendoring | manifest pin + license from day one |
| Missing generator → re-implemented | 6 sessions | INDEX says "auto-generated", no script | ship the generator in the CLI |
| Tool environment | 1 browser daemon crash (exit 134); xberg brew install still running (`01a1f4bd` #11) | — | `doctor` command |
| Redistribution risk | metatheory-refresh: 105/116 dirs held full texts in git; 3 of 7 sampled arXiv papers had the non-exclusive license | — | store outside git; record license per paper (arXiv `license` from the abs page / OAI) |

## 4. Cost per paper

| mode | session | papers | agent tool calls / paper | agent wall / paper | fetch-related share |
|---|---|---|---|---|---|
| A: parent scripted fetch → note agents (5 papers per agent) | 01a24048 | 97 | **15.6** (1,511 calls / 97) | **~1.7 agent-min** (8.2 min per 5); session wall 29 min for 98 | fetch ≈ 0 agent calls (one script: 9.7 s/paper wall, mostly politeness sleeps) |
| B: one self-fetching agent per paper | 01a1ff10 | 7 | 36 | 4.3 min | 9.9 calls/paper (27%) |
| C: self-fetching agent per 2–4 papers, rate-limited | 01a23845 | 20 | 25.6 | 3.8 min (11–17.5 min per agent) | 37% (190/511), plus 20–45 s 429 sleeps |
| C′ | 01a1fec5 | 11 (+3 blocked) | 28 | 4.1 min | 33% |
| research + ingest mix | 01a21252 | 20 | 19 | 2.3 min | 25% |
| owner PDFs → note agents | 01a1f924 | 7 | 40+ (151-Strategies split across 2 agents, 60 calls each, 20–26 min) | 5–26 min | xberg by parent |

- **Note writing dominates.** Each note agent spends about 10–15 calls per paper reading `src/*.tex` in `sed`/`fold` chunks and the book/task files, 2 writes, and 1–3 edits.
- **Reading layers costs:** LaTeX papers about 50 bash/read calls per 5 papers; PDF-only papers +13–32 `read` calls for rendered pages.
- **Money** [INFERENCE]: mid-run `wait` snapshots showed P1–P3 at $3.1–4.2 after ~5 min for 4–5 papers, so roughly $1–1.5 per paper for notes. Parent ~300k tokens for 98 papers.
- **Moving fetch out of agents** (mode A vs B/C) cut per-paper agent calls by 40–60% and removed all rate-limit errors.

## 5. De-facto pipeline (pseudo-code), split CLI vs skill

```text
# [CLI] deterministic, no LLM.  [SKILL] agent judgment.  [USER] human-only.

resolve(inputs):                                   # [CLI]
  for x in inputs:                                 # arXiv URL/id, alphaXiv/ar5iv URL, DOI, SSRN id, PDF path, listing URL
    id = normalize(x)                              # -> arxiv:<id>[vN] | doi:<doi> | ssrn:<n> | file:<sha256>
    if id is title-only: candidates = arxiv_api_title_search(x)  # [CLI] returns candidates
                         pick = choose(candidates)               # [SKILL] (or --yes on an exact title match)
  listing scrapers (ml4trading.io etc.): site-specific -> [SKILL] writes the scraper; [CLI] accepts id lists

dedup(id):                                         # [CLI]
  if store.has(id) (any version): link it, never refetch or copy   # "already in papers/, link there"
  fuzzy-title hit (difflib >= 0.8) without an id match -> report, do not decide  # [SKILL] decides

fetch(id) -> store/<id>/                           # [CLI], one global rate limiter per host
  arxiv:  atom   = GET https://export.arxiv.org/api/query?id_list=<id>  (follow redirects; require <entry>)
          html   = GET https://arxiv.org/html/<id> (fallback ar5iv) ; keep iff 200, >10 KB, "<math", no "No HTML for"
          eprint = GET https://arxiv.org/e-print/<id>
                   sniff: PDF -> paper.pdf, fidelity=rendered-pages
                          tar(.gz) -> src/ (filter=data; >50 MB: .tex .bib .bbl .sty .cls only)
                          gzip(single) -> src/main.tex
          entry  = 00README.json toplevel | file with \documentclass + \begin{document}; flatten \input/\include -> report missing files
          alphaxiv.md / overview.md = GET alphaxiv ; keep iff 200, len > 3000/1000, not HTML/JSON  (personal-use flag)
          limiter: arXiv <= 1 req / 3 s, serial; alphaXiv separate lane; 429/503 -> back off 30 s, retry once
  pdf-only: try author/NBER/PMLR/raw-GitHub URLs from a resolver table; SSRN/Elsevier/Wiley/ACM -> NEEDS_BROWSER
            -> [USER] drops the PDF (or [SKILL] uses a headed browser), then `refpipe add file.pdf --as ssrn:<n>`
          paper.md = xberg extract paper.pdf --content-format markdown --page-markers true -o paper.md --no-config-discovery
          check: count('<!-- PAGE') == pdfinfo Pages ; record sha256, pages, bytes, CreationDate
  metadata: Crossref for DOIs (mailto=), never an LLM ; license: arXiv abs-page license / Crossref license
  write SOURCE.md provenance block (layers + sizes + fidelity + fetched date + sha256)    # [CLI] template
  atomic: .tmp then rename ; idempotent ; status JSON per id ; never write stubs

render(id, pages) -> png                            # [CLI] pdftoppm -r 110 -png -f N -l N (on demand, cache)

notes(id):                                          # [SKILL]
  read layers (equations from src/*.tex or HTML alttext; PDF-only -> rendered pages)
  write NOTES.md: intrinsic sections (TL;DR, method, verbatim equations, results, limitations)
  front-matter: key, summary [SKILL]; title/authors/year/arxiv/doi/url [CLI pre-fills from atom/Crossref]
  key = <surname>-<year>-<short>   # [CLI] proposes, checks collisions; [SKILL] picks <short>

overlay(project, id):                               # [SKILL]
  consult_for + "When to consult" pointing at real project files (grep first)

materialize(project):                               # [CLI]
  manifest (papers + repos) -> references/{papers,repos}/<slug> via clonefile/hardlink/symlink
  repos: clone --depth 1 at commit pin; SPDX from LICENSE (+ GitHub API) -> repos.toml; never strip .git silently
  gen INDEX.md (year desc, key asc; link label arXiv/PMLR/SSRN/DOI/web) + references.bib (refuse dup key/eprint)
  audit: front-matter parses, slug==dir, arxiv matches, required fields, layers present, links resolve, no *.tmp

batch(list):                                        # [CLI] fetch all first (background) ; emits ready-sets
  [SKILL/orchestrator] spawns note agents per ready batch of ~5 (gate on CLI status), forbids re-fetch, rm, edits outside slug
```

Where each step showed up in sessions: resolve/dedup (01a24048 `1910dd60`, `57e3e12b`); fetch (`/tmp/ml4t_fetch.py`, 01a1ff10 `fe2e830b`); PDF/xberg/render (01a24048 `82c3029c`, `478d50a8`, CONTEXT); notes (CONTEXT + skill steps 6–8); INDEX/bib (`references/gen_index.py`, ehyp `gen_bib.py`); repos (01a1f930 submodule; 01a241d8 `repos.toml` + `fetch_references.py`); audit (01a24048 `audit()`).

### What belongs where (summary)
- **CLI:**
  - id normalization; store dedup by canonical id;
  - rate-limited fetch of atom/html/e-print/alphaXiv with validity checks;
  - tar/gzip/PDF sniffing; entry-tex detection + `\input` flattening report;
  - xberg + page-marker check; on-demand `pdftoppm`; sha256/pdfinfo; Crossref/arXiv metadata; license capture;
  - SOURCE.md provenance; repo clone at pin + SPDX; manifest; materialization;
  - INDEX/bib generation; audit; batch status for orchestration.
- **Skill:**
  - choosing what to ingest and picking among title-search candidates;
  - slug words / key `<short>`; reading and writing NOTES.md (equations verbatim, critique, `[INFERENCE]`);
  - per-project `consult_for` overlay;
  - deciding on a fuzzy duplicate or a superseded SSRN version;
  - driving a browser for SSRN when the user allows it.
- **User:** paywalled or Cloudflare PDFs when no browser is allowed (01a1fec5 BLOCKED ×3).
