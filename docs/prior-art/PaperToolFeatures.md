# refpipe vs paper-side tools: feature-parity matrix (2026-12-05)

Scope: the paper side only (repo-context tools such as opensrc are covered in `CodeContextTools.md`).
Method: shallow clones in `/tmp/refpipe-study/<name>` at the SHAs below. Each cell comes from the README, docs, or code at that SHA (see the Evidence index). refpipe status comes from `~/src/python/refpipe/SPEC.md` (cited as `SPEC:<line>`). `[INFERENCE]` marks a cell I did not confirm in code.

| Abbr | Tool | SHA (date) | License |
|---|---|---|---|
| pp | hummat/paperpipe (`papi`) | `e2532cd` (2026-11-25) | MIT |
| amcp | blazickjp/arxiv-mcp-server | `aeb82ec` (2026-11-14) | Apache-2.0 |
| papis | papis/papis + plugins (papis-zotero, papis-scihub, papis-libgen, papis-ask, papis.nvim, papis-rofi/dmenu, papis-firefox) | `528baa6` (2026-12-03) | GPL-3.0 |
| zot | 54yyyu/zotero-mcp (+ Zotero itself, + Better BibTeX where noted) | `c019311` (2026-12-02) | MIT |
| ads | estevesjh/mcp-ads-arxiv | `6ebd745` (2026-06-16, default branch) | MIT |
| cp | alaliqing/claude-paper | `0af55d0` (2026-08-14) | MIT |
| ct | ctoth/research-papers-plugin | `fa13501` (2026-10-19) | none in repo |
| arx | eric-tramel/arx (Rust: arx / arxd / arx-mcp) | `2febef8` (2026-07-03) | MIT |
| allp | lukehutch/allpapers | `25a3702` (2026-11-23) | MIT |
| a2a | wuyoscar/arxiv2agent | `7f215b8` (2026-10-07) | MIT |
| a2p | takashiishida/arxiv-to-prompt (CLI) + arxiv-latex-mcp (MCP) | `13330a0` / `b47b313` | MIT |

Cell legend: ✓ has it · ~ partial or limited · ✗ absent · `·` not applicable.
refpipe status values: **have** (in the spec) · **later** (planned later in the spec) · **won't (why)** · **gap** (consider adding).

Store-location note: the assignment describes the store as `~/.refpipe`, a private git repo. SPEC:55 says the default is `~/.local/share/refpipe`, and both the location and "store as git repo" are open (Q5, SPEC:264). The rows below treat "git-backed store" as *have (Q5 open)*.

## 1. Input and resolution

| # | Feature | refpipe | pp | amcp | papis | zot | ads | cp | ct | arx | allp | a2a | a2p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | arXiv ids (new and old style), abs/pdf URLs | **have** SPEC:118 | ✓ | ✓ | ✓ | ~ (URL via Zotero translators) [INFERENCE] | ✓ | ~ (abs URL→PDF) | ✓ | ✓ | ✓ | ✓ | ✓ |
| 2 | arXiv `/html/`, alphaXiv, and ar5iv URLs | **have** SPEC:118 | ✗ (`/html/` not parsed) | ✗ (abs/pdf only, `arxiv_ids.py:23-25`) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ (abs/pdf/e-print only) | ✗ | ✗ | ✗ |
| 3 | `vN` pin honoured end to end | **have** SPEC:45,60 | ✗ (PDF is always the latest) | ~ (stores the bare id; versioned aliases removed) | ✗ | ✗ | ✗ | ✗ | ✗ | ~ (key = id as typed) | ✗ | ✗ | ~ (`--diff v2 v3`) |
| 4 | DOI input | **have** SPEC:119 | ~ (`--doi` only as metadata on a local PDF) | ✗ | ✓ | ✓ | ~ (via ADS) | ✗ | ✓ | ✗ | ✓ | ✗ | ✗ |
| 5 | SSRN `abstract_id` | **have** SPEC:119 | ✗ | ✗ | ✗ | ~ (URL translator) [INFERENCE] | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 6 | Local PDF | **have** SPEC:121 | ✓ | ✗ | ✓ | ✓ | ✓ (`inbox/`) | ✓ | ✓ (adopt) | ✗ | ✗ | ✗ | ~ (`--local-folder` of .tex) |
| 7 | Arbitrary PDF/web URL | **gap** (`web:<url>` id exists at SPEC:45, but no fetch layer) | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ | ~ | ✗ | ✗ |
| 8 | Title → candidates | **have** (never auto-picks) SPEC:123 | ✓ (auto-picks ≥0.85, or on a non-TTY) | ✓ (search) | ✓ (explore) | ✓ | ✓ (ADS) | ✗ | ✓ | ✓ (search is local only) | ✓ (Crossref) | ✓ `find` | ✓ (MCP search) |
| 9 | BibTeX file import | **gap** | ✓ | ✗ | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 10 | Batch list of ids | **have** `--batch` SPEC:205 | ✓ | ✗ | ✓ | ~ | ✗ | ✗ | ✓ (skill) | ✓ | ✗ | ✓ | ✗ |
| 11 | Semantic Scholar id/URL | **won't** (S2 licence forbids redistribution; returned 429s; Q19) SPEC:138 | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ | ✓ | ✗ | ✗ |
| 12 | Other ids: ADS bibcode, PMID/PMC, ISBN, DBLP, Zenodo | **won't v1** (entry types, Q4) | ✗ | ✗ | ✓ (ISBN, PMID, DBLP, Zenodo) | ✓ (ISBN, PMID) | ✓ (bibcode) | ✗ | ✗ | ✗ | ✓ (PMID, PMC) | ✗ | ✗ |
| 13 | Sniff DOI/arXiv id from PDF text | **gap** | ✗ | ✗ | ✓ (`pdf2doi`, `pdf2arxivid`) | ~ (Zotero metadata retrieval) [INFERENCE] | ✗ | ~ (link detection) | ✗ | ✗ | ✗ | ✗ | ✗ |
| 14 | GitHub `owner/repo@ref` → exact SHA | **have** SPEC:120,144-145 | ✗ | ✗ | ✗ | ✗ | ✗ | ~ (detects links only) | ✗ | ✗ | ✗ | ✗ | ✗ |
| 15 | Fuzzy-title duplicate warning | **have** (reported, not decided) SPEC:124 | ✓ | ✗ | ✓ (`unique-document-keys`) | ✓ (find duplicates) | ✗ | ✗ | ✓ (`paper_hash lookup`) | ✗ | ✗ | ✗ | ✗ |
| 16 | Import from another manager (Zotero/papis/paperpipe) | **gap** (`import` covers only existing `references/` dirs, SPEC:203) | ✗ | ✗ | ✓ (papis-zotero) | · | ✗ | ✗ | ~ (migrate scripts) | ✗ | ✗ | ✗ | ✗ |

## 2. Fetching

| # | Feature | refpipe | pp | amcp | papis | zot | ads | cp | ct | arx | allp | a2a | a2p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 17 | Raw arXiv Atom metadata kept | **have** SPEC:129 | ✗ (parsed, partly dropped) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ (`metadata.json` + sqlite) | ✗ | ~ (cached JSON) | ✗ |
| 18 | Full e-print tree kept (`.tex`, `.bib`, `.sty`, figures) | **have** SPEC:130 | ✗ (concatenated, truncated `source.tex`) | ~ (cached processed source) | ✗ | ✗ | ✗ (flattened `source.tex` only) | ✗ | ✗ | ✓ (archive + extracted) | ~ (mktemp dir) | ✓ `source/` | ✓ (cache dir) |
| 19 | PDF-only e-print detected and handled | **have** SPEC:130 | ~ (logged; returns None) | ✓ (PDF fallback) | · | · | ✓ (docling) | · | · | ? | ✓ (exit 3) | ? | ? |
| 20 | arXiv HTML layer + render check | **have** SPEC:131 | ✗ | ✓ (HTML first) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ~ (ranked) | ✗ | ✗ |
| 21 | ar5iv fallback | **have** SPEC:131 | ✗ | ✗ (`arxiv.org/html` only, `download.py:897`) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 22 | PDF fetch (refpipe adds a `%PDF` magic + size check; others' checks not verified except pp) | **have** (on demand) SPEC:134 | ~ (no cap/magic on the URL path) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ |
| 23 | alphaXiv full-text markdown | **have** (opt-in, Q9) SPEC:133 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 24 | Open-access PDF lookup for DOIs (Unpaywall/OpenAlex/CORE/EuropePMC) | **gap** | ✗ | ✗ | ~ (fallback downloader) | ✓ ("with open-access PDFs") | ✗ | ✗ | ✓ (Unpaywall) | ✗ | ✓ (8 indices, ranked) | ✗ | ✗ |
| 25 | Publisher-specific downloaders | **won't** (skill or user supplies the PDF) SPEC:37 | ✗ | ✗ | ✓ (24 downloaders) | ✓ (translators) | ✗ | ✗ | ~ (publisher HTML) | ✗ | ~ | ✗ | ✗ |
| 26 | Paywall: shadow libraries, institutional proxy, browser | **won't** (legal; SPEC:37) | ✗ | ✗ | ✓ (papis-scihub, papis-libgen) | ~ (proxy) | ✗ | ✗ | ✓ (scihub, institutional, bookshare, Playwright) | ✗ | ✓ (last rung) | ✗ | ✗ |
| 27 | arXiv pacing ≥3 s | **have** SPEC:139 | ✓ (in-process) | ✓ (in-process; no file lock found) | ✗ [INFERENCE] | · | ✗ [INFERENCE] | ✗ | ~ (relies on the `arxiv` lib) [INFERENCE] | ✓ | ~ (serial by policy) | ✓ | ~ (per-paper lock, no pacing) |
| 28 | Cross-process / multi-agent rate lock | **have** (per-host lock) SPEC:73,139 | ✗ | ✗ | ✗ | · | ✗ | ✗ | ✗ | ✓ (daemon + fs lock) | ✗ | ✗ | ~ (per-id `FileLock`) |
| 29 | Retry-After / backoff on 429/503 | **have** SPEC:139 | ✓ | ✓ (+jitter, 406 lane) | ? | · | ~ (ADS quota tracking) | ✗ | ✗ | ✓ (global pause after 429) | ~ | ✓ | ✗ |
| 30 | Atomic fetch (`.partial` → rename), idempotent | **have** SPEC:125 | ~ (rmtree on failure) | ~ | ✗ | · | ✗ | ✗ | ✗ | ✓ [INFERENCE] | ✗ | ✗ | ✓ (staging + atomic publish) |
| 31 | Per-id status / async queue | **have** (status JSON) SPEC:125,205 | ✗ | ✗ | ✗ | · | ✗ | ✗ | ✗ | ✓ (daemon queue, `--detach`) | ✗ | ✗ | ✗ |
| 32 | Force re-fetch (`--refresh`) | **gap** (`sync` fetches only what is missing) | ✓ `--update` | ✓ `force` | ✓ `update` | · | ✗ | ✗ | ✗ | ✓ `--refresh` | ✗ | ✗ | ✓ `--force-download` |
| 33 | Several versions side by side | **have** (`v1/`, `v2/` dirs) SPEC:60 | ✗ | ✗ (collapses to the bare id) | ✗ | ✗ | ✗ | ✗ | ✗ | ~ | ✗ | ✗ | ~ (cache per id string) |
| 34 | Version diff (`vN` vs `vM`) | **gap** | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ `--diff v2 v3` |
| 35 | Figures available | **have** (in `src/`; PDF pages via `render`) SPEC:130,140 | ✓ `--figures` | ✗ | ✗ | ~ (page images) | ✗ | ✓ (`images/` via poppler) | ✗ | ✓ (src) | ✓ (src) | ✓ (`figures/`) | ✓ `--figure-paths` |
| 36 | Render PDF page → PNG | **have** SPEC:140 | ✗ | ✗ | ✗ | ✓ (`read_pdf_pages format=image`) | ✗ | ✗ | ✓ (`render_pages.py`) | ✗ | ✗ | ✗ | ✗ |
| 37 | Code repo pinned to SHA, verified, SPDX licence, sparse paths | **have** SPEC:142-147 | ✗ | ✗ | ✗ | ✗ | ✗ | ~ (copies "original code" into `code/`) | ✗ | ✗ | ✗ | ✗ | ✗ |

## 3. Conversion

| # | Feature | refpipe | pp | amcp | papis | zot | ads | cp | ct | arx | allp | a2a | a2p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 38 | Entry-point detection + `\input` map recorded | **have** SPEC:136 | ~ (heuristic, concatenates) | ✓ | · | · | ✓ (via a2p) | · | · | ? | ✗ | ✓ | ✓ |
| 39 | Flattened single `.tex` | **won't** (keeps the tree, records the entry point; SPEC:136) → consider an optional view | ✗ | ✓ | · | · | ✓ | · | · | ✗ | ✗ | ✓ | ✓ |
| 40 | Strip comments / appendix; expand macros | **won't** (raw layers stay raw) | ✗ | ~ | · | · | ~ (`latexclean`) | · | · | ✗ | ✗ | ~ (denoise) | ✓ |
| 41 | Section outline / list sections | **gap** (agent runs `rg '\\section'`) | ✗ | ✓ | · | ✓ (PDF outline) | ✓ | ✗ | ✗ | ✗ | ✗ | ✓ (README outline) | ✓ `--list-sections` |
| 42 | Section-targeted reads | **won't** (agents read files; goal 3, SPEC:26) | ✗ | ✓ | · | ✓ (page ranges) | ✓ (`read_topic`) | ✗ | ✗ | ✗ | ✗ | ✓ (`sections/NN-*.md`) | ✓ `--section` |
| 43 | Deterministic equation extraction to files | **gap** (equations go verbatim into NOTES via the skill, SPEC:153) | ~ (regex, cap 20) | ✗ | · | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ (`equations/eq-*.tex`) | ✗ |
| 44 | Tables / algorithms / listings / footnotes extraction | **gap** | ✗ | ✗ | · | ~ (page layout) | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ |
| 45 | HTML → Markdown with MathML alttext | **have** (`$alttext$`, Q9) SPEC:132 | ✗ | ✓ (alttext emitted bare, no `$`) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 46 | PDF → Markdown, stored | **have** (xberg, page-marker check) SPEC:137 | ~ (pymupdf4llm, LLM context only, not stored) | ✓ (pymupdf4llm fallback) | ✗ | ~ (on-the-fly text) | ✓ (docling) | ✓ (`paper.txt`) | ✗ (agent reads pages) | ✗ | ✗ | ✗ | ✗ |
| 47 | Equation-fidelity flag per layer | **have** (SOURCE.md) SPEC:28,137 | ✗ | ✗ | ✗ | ~ (flags garbled pages) | ✗ | ✗ | ✗ | ✗ | ~ (format rank) | ✗ | ✗ |
| 48 | Paper's own reference list → structured JSON | **gap** | ✗ | ✗ | ✓ (Crossref refs → `citations.yaml`) | ✗ | ✗ | ✗ | ✓ (`citations.md`, agent-written) | ✓ (`citations.jsonl` from .bib/.bbl) | ✗ | ✓ (`references.json`) | ✗ |
| 49 | Token count / bounded paging | **won't** (files) | ✗ | ✓ (12k-char chunks) | · | ✓ | ✓ (usage stats) | ✓ (50k preview) | ✗ | ✗ | ✗ | ✗ | ✓ `--token-count` |
| 50 | Derived-layer invalidation when the converter changes | **gap** (pin the xberg version, SPEC:240; no rederive command) | ✗ | ✓ (`EXTRACTOR_VERSION` sidecar) | · | · | ✗ | ✗ | ✗ | ✓ (index version mismatch → rebuild) | ✗ | ✗ | ✓ (cache format marker) |

## 4. Storage

| # | Feature | refpipe | pp | amcp | papis | zot | ads | cp | ct | arx | allp | a2a | a2p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 51 | One global per-machine store | **have** SPEC:24,43 | ✓ `~/.paperpipe` | ✓ `~/.arxiv-mcp-server` | ✓ (libraries) | ✓ (zotero.sqlite) | ✓ `LIT_CACHE_DIR` | ✓ `~/claude-papers` | ✗ (per-project `papers/`) | ✓ (XDG cache) | ✗ (`./verification/`) | ✗ (request cache only) | ✓ (cache only) |
| 52 | Keyed by canonical id | **have** SPEC:45 | ✗ (slug, may be LLM-named) | ✓ (arXiv id) | ✗ (folder-name format) | ✗ (item key) | ~ (bibcode) | ✗ (slug) | ~ (`Author_Year_Title`) | ✓ | ~ (citation key) | ✓ (arXiv id) | ✓ |
| 53 | Cross-project dedup | **have** SPEC:24,124 | ✓ | ✓ | ✓ | ✓ | ✓ (symlinks) | ✓ | ✗ | ✓ | ✗ | ✗ | ✓ (cache) |
| 54 | Content hash for supplied PDFs | **have** (`file:sha256:`) SPEC:45,104 | ✗ | ✗ | ✗ | ~ (md5 attachments) [INFERENCE] | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 55 | Per-layer provenance (URL, date, sha, entry point) | **have** SOURCE.md SPEC:61,137 | ✗ (`has_source`/`has_pdf` only) | ~ (sidecar meta) | ✗ | ✗ | ✗ | ✗ | ~ (`stamp_provenance` for notes) | ~ (paths + JSON) | ✓ (source URLs in `bib.md`) | ✗ | ✗ |
| 56 | Store history in git | **have (Q5 open)** SPEC:264 | ✗ | ✗ | ✓ (`papis git`, `add --git`, `serve --git`) | ✗ | ✗ | ✗ | ✓ (collection repo) | ✗ | ✗ | ✗ | ✗ |
| 57 | Backup / archive command | **gap** (git covers notes; full texts can be re-fetched) | ✓ (`backup`, image recompression) | ✗ | ✗ | ✓ (Zotero sync / data dir) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 58 | Sync across machines | **gap** (implied by a git remote; not specified; ToU limits pushing full texts) | ✗ | ✗ | ~ (git) | ✓ (Zotero data + file sync, WebDAV) | ✗ | ✗ | ~ (git) | ✗ | ✗ | ✗ | ✗ |
| 59 | Multiple libraries / groups | **won't** (one per machine; `$REFPIPE_HOME` override) | ~ (`PAPER_DB_PATH`) | ✗ | ✓ | ✓ (group libraries) | ✗ | ✗ | ✓ (per-project) | ~ (cache root) | ✗ | ✗ | ✗ |
| 60 | Safe concurrent writers | **have** (locks, `.partial`) SPEC:73,125 | ✗ (no lock on `index.json`) | ~ | ✗ | ✓ (via Zotero) | ✗ | ✗ (agent edits `index.json`) | ✗ | ✓ (single-writer daemon) | ✗ | ✗ | ✓ (FileLock) |
| 61 | Project registry ("who else cites this") | **have** `projects.toml` SPEC:72 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 62 | GC of unused entries | **have** SPEC:204 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |

## 5. Project integration

| # | Feature | refpipe | pp | amcp | papis | zot | ads | cp | ct | arx | allp | a2a | a2p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 63 | Per-project manifest with pins | **have** `refpipe.toml` SPEC:93-111 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ~ (`papers/db.yaml` is a schema manifest, not pins) | ✗ | ✗ | ✗ | ✗ |
| 64 | Materialize real files that grep finds (clonefile/reflink) | **have** (default `clone`) SPEC:171-174 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | · (files live in the project) | ✗ | · | · | ✗ |
| 65 | Symlink into project | **have** (mode) SPEC:176 | ✗ | ✗ | ~ (`add --link` file) | ✗ | ✓ (`<project>/papers/<bibcode>`) | ✗ | ~ (`tagged/` symlinks) | ✗ | ✗ | ✗ | ✗ |
| 66 | Copy/export into project | **have** (`copy` mode) SPEC:97 | ✓ (`export --to`, flat) | ✗ | ✓ (export) | ✗ | ✗ | ✗ | · | ✗ | ✓ (`--into`) | ✓ (`-o papers/`) | ~ (stdout) |
| 67 | Print store path for `rg $(… path X)` | **have** SPEC:197 | ✓ `papi path` | ✗ | ~ (`papis list --dir`) [INFERENCE] | ✓ (`get_attachment_path`) | ✗ | ✗ | ✗ | ✓ `arx locate` | ✗ | ✗ | ✗ |
| 68 | Remove/unlink a paper from a project | **gap** (no `rm`; edit the manifest and run `sync`?) | ✓ `remove` | ✗ | ✓ `rm` | ✓ (trash) | ✓ `unlink_paper` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 69 | `.gitignore` block for third-party text | **have** SPEC:91 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ (template) | ✗ | ~ ("never commit") | ✗ | ✗ |
| 70 | AGENTS.md / CLAUDE.md snippet with markers | **have** SPEC:91,194 | ✓ (`papi docs` + `papi-init`) | ✗ | ✗ | ✓ (managed block) | ~ (CLAUDE.md in repo) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 71 | Ships an agent skill | **have** SPEC:207-217 | ✓ (7 skills) | ✓ | ✗ | ✓ | ✗ | ✓ (3) | ✓ (28) | ✓ (3) | ✓ | ✓ | ✗ |
| 72 | One-command multi-harness install (Claude/Codex/Gemini/…) | **gap** (relies on `npx skills add` / marketplace, SPEC:209) | ✓ `papi install` | ✓ (plugins) | ✗ | ✓ `install-skill` | ✗ (brew) | ✓ (npx installer) | ✓ `install_skills.py` | ✓ (plugins) | ✓ `allpapers-install` | ~ | ~ (.mcpb bundle) |
| 73 | MCP server | **won't** (goal 3: no MCP round trips) SPEC:26 | ✓ (PQA) | ✓ (19 tools) | ✗ | ✓ (38–51 tools) | ✓ | ✗ | ✗ | ✓ (4 tools) | ✗ | ✗ | ✓ |
| 74 | Shared notes vs per-project notes (`consult_for`) | **have** SPEC:149-156 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 75 | Detect and promote locally edited shared notes | **have** (`status`, `promote`) SPEC:156,199 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 76 | Public-safe project (only manifest, notes, INDEX, bib tracked) | **have** SPEC:29,80-88 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ~ (gitignore PDFs only) | ✗ | ~ | ✗ | ✗ |
| 77 | Migrate existing per-project dirs into the store | **have** `import` SPEC:203,243-253 | ✗ | ✗ | ✓ (folder importer) | · | ✗ | ✗ | ✓ (`migrate-format`, `adopt`) | ✗ | ✗ | ✓ (`migrate_corpus.py`) | ✗ |

## 6. Metadata and bibliography

| # | Feature | refpipe | pp | amcp | papis | zot | ads | cp | ct | arx | allp | a2a | a2p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 78 | arXiv metadata | **have** SPEC:138 | ✓ (API, with abs-scrape breaker) | ✓ | ✓ | ✓ | ✓ | ~ (from the PDF) | ✓ | ✓ | ✓ | ✓ | ✓ |
| 79 | Crossref | **have** (`mailto=`) SPEC:138 | ✗ | ✗ | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ |
| 80 | Semantic Scholar | **won't** (Q19) | ✓ | ✓ (citation graph) | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ | ✓ | ✗ | ✗ |
| 81 | INSPIRE / DataCite / DBLP / PubMed / ADS / OpenAlex | **gap** (Q19 lists only arXiv + Crossref) | ✗ | ✗ | ✓ (DBLP, PubMed, Zenodo) | ✓ (OpenAlex discovery) | ✓ (ADS) | ✗ | ✗ | ✗ | ✓ (merges six authorities field by field) | ✗ | ✗ |
| 82 | Generated project `.bib` | **have** `references.bib` SPEC:178-188 | ✗ (open issue #8) | ✓ (`export_citations`, `@misc`) | ✓ (`papis export`, `bibtex save`) | ✓ (BibTeX/CSL; BBT auto-export) | ~ (one global `literature_review.bib`, appended) | ✗ | ✓ (`export_bibtex.py`) | ✗ | ✓ (composite per paper) | ~ (paper's own refs) | ✗ |
| 83 | Fail-loud bib validation (authors, duplicate keys/DOIs/eprints) | **have** SPEC:182-186 | ✗ | ~ (unique keys) | ✓ (`doctor`: 15 checks) | ~ (BBT) | ✗ | ✗ | ✓ (`lit_review.py` key symmetry) | ✗ | ✓ (prints disagreements) | ✗ | ✗ |
| 84 | Hand-verified venue overrides kept in the manifest | **have** `[papers.<slug>.bib]` SPEC:187 | ✗ | ✗ | ✓ (edit `info.yaml`) | ✓ (edit item) | ✗ | ✗ | ✓ (`metadata.json`) | ✗ | ✗ | ✗ | ✗ |
| 85 | Preprint → published-version resolution | **gap** (keeps arXiv `doi`/`journal-ref` in `meta.toml`; no lookup) SPEC:59 | ✗ | ✗ | ~ (`update --auto` via Crossref) | ✗ | ✓ (ADS merges) | ✗ | ~ (S2 venue) | ✗ | ✓ (INSPIRE/Crossref) | ✗ | ✗ |
| 86 | Stable citation keys | **have** (front-matter `key`, skill-written) SPEC:152 | ✗ | ✓ (generated) | ✓ (`ref-format`) | ✓ (Better BibTeX) | ~ | ✗ | ✓ (`build_keymap.py`) | ✗ | ✓ | ✗ | ✗ |
| 87 | Repos emitted as `@software` | **have** SPEC:188 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 88 | Other formats (CSL-JSON, typst, YAML, formatted styles) | **won't v1** (BibTeX only) | ✗ | ✗ | ✓ (6 exporters) | ✓ (CSL engine) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 89 | Citation graph (references / cited-by) | **gap** (discovery is a non-goal, SPEC:35; a source-derived graph is not discovery) | ✗ (issue #48) | ✓ (S2) | ✓ (Crossref + local cited-by) | ~ (OpenAlex related; Zotero "related") | ✓ (ADS refs/cites/similar) | ✗ | ✓ (S2 `get_citations`) | ✓ (arXiv→arXiv from source) | ✗ | ~ (own refs) | ✗ |
| 90 | In-collection cross-references ("cites a paper I already have") | **gap** | ✗ | ✗ | ✓ (cited-by from DB) | ✗ | ✗ | ✗ | ✓ (`cross-reference-papers.py`) | ~ (`citations.jsonl`) | ✗ | ✗ | ✗ |
| 91 | `.bib` filtered to keys cited in the manuscript `.tex` | **gap** | ✗ | ✗ | ✓ (`bibtex iscited` / `filter-cited`) | ~ (BBT) | ✗ | ✗ | ✓ (`lit_review.py`, `reconcile_candidates.py`) | ✗ | ✗ | ✗ | ✗ |
| 92 | Retraction checks | **gap** | ✗ | ✗ | ✗ | ✓ (Zotero retraction flags; Scite) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 93 | Licence recorded (paper / repo) | **have** (`meta.toml` licence; SPDX for repos) SPEC:59,146 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |

## 7. Notes and summaries

| # | Feature | refpipe | pp | amcp | papis | zot | ads | cp | ct | arx | allp | a2a | a2p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 94 | LLM summary generated by the tool | **won't** (goal 4, SPEC:27,36) | ✓ (≤5 LLM calls per paper) | ~ (prompts only) | ✗ (papis-ask plugin) | ~ (chat plugin) | ✗ | ✓ | · (skills) | ✗ | ✗ | ✗ | ✗ |
| 95 | Agent-written per-paper notes on disk | **have** (skill writes NOTES.md) SPEC:211 | ✓ (`papi-curate` → `notes.md`) | ✗ | ✓ (`notes.tex`, manual) | ✓ (Zotero notes) | ✗ | ✓ (summary, insights, method, qa) | ✓ (notes, description, abstract) | ✗ | ✓ (`verification/bib.md`) | ✗ | ✗ |
| 96 | TL;DR / one-line summary in the index | **have** (`summary` → INDEX.md) SPEC:152,155 | ✓ (`tldr.md`) | ✗ | ✗ | ✗ | ✗ | ✓ (quick-summary) | ✓ (`description.md`) | ✗ | ✗ | ✗ | ✗ |
| 97 | Notes template pre-filled by the CLI | **have** SPEC:152 | ✓ | ✗ | ~ | ✗ | ✗ | ✗ | ~ (lint/normalize) | ✗ | ✗ | ✗ | ✗ |
| 98 | Tags | **gap** (not in the front matter) | ✓ (+ tag audit) | ✗ | ✓ (`papis tag`) | ✓ | ✗ | ✓ | ✓ (`tag-papers`, `canonicalize-tags`) | ✗ | ✗ | ✗ | ✗ |
| 99 | PDF annotations / highlights | **won't** | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 100 | Claims / argument extraction | **won't** (out of scope; skill-side if ever) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ (propstore) | ✗ | ✗ | ✗ | ✗ |
| 101 | Study materials, code demos, web viewer | **won't** | ✗ | ✗ | ✓ (`papis serve`) | ✓ (Zotero UI) | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 102 | Draft citation-claim verification | **gap** (skill-side) | ~ (`papi-verify`) | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ (`verify_citations.py`) | ✗ | ✓ (verbatim quotes with locators) | ✗ | ✗ |
| 103 | Provenance stamp on notes (which agent/model/skill version) | **gap** | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ (`stamp_provenance.py`) | ✗ | ✗ | ✗ | ✗ |

## 8. Search

| # | Feature | refpipe | pp | amcp | papis | zot | ads | cp | ct | arx | allp | a2a | a2p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 104 | Plain files that `rg` and agent grep find | **have** (core design) SPEC:3,26 | ✓ (`--rg`) | ~ (`.md` in store) | ✓ | ✗ | ~ (symlinks; `rg` skips them) | ✓ | ✓ | ✓ (cache) | ✓ | ✓ | ✗ |
| 105 | Local FTS / BM25 index | **won't v1** (non-goal; qmd optional, Q12) SPEC:34 | ✓ (FTS5) | ~ (`search_paper_text`) | ✓ (whoosh/sqlite metadata) | ✓ (Zotero full-text index) | ✓ (sqlite `search_library`) | ✓ (viewer) | ✗ | ✓ (Tantivy, scopes) | ✗ | ✗ | ✗ |
| 106 | Semantic / embedding search | **later** (optional `refpipe qmd sync`, Q12) SPEC:239 | ✓ (LEANN/PQA) | ✓ (`[pro]` MiniLM) | ✗ | ✓ (Chroma) | ✗ | ✗ | ✗ | ✗ | ✓ (remote, paperclip) | ✗ | ✗ |
| 107 | `ask` (RAG QA) | **won't** (no LLM) | ✓ (`papi ask`) | ✗ | ✓ (papis-ask) | ✓ (chat plugin) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 108 | Search beyond the project (whole store) | **later** (Q12; `rg $(refpipe path …)` works now) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | · | ✓ | · | · | · |
| 109 | Remote discovery search (arXiv/ADS/S2/OpenAlex) | **won't** (non-goal) SPEC:35 | ~ (title only) | ✓ | ✓ (explore) | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | ✓ | ✓ |
| 110 | Topic clustering / pre-flight survey | **won't** | ✗ | ✓ (prompt) | ✗ | ✗ | ✓ (term-frequency, deterministic) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |

## 9. Maintenance

| # | Feature | refpipe | pp | amcp | papis | zot | ads | cp | ct | arx | allp | a2a | a2p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 111 | Rebuild index from disk | **have** `index` SPEC:200 | ✓ `rebuild-index` | ✓ `reindex` (semantic) | ✓ `cache` | · | ✗ | ✗ | ✓ (`generate-paper-index.py`) | ✓ `arx index` | ✗ | ✗ | ✗ |
| 112 | Stale-index check that exits non-zero (CI/pre-commit) | **have** `index --check` SPEC:180 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ~ (CI runs plugin tests) | ✗ | ✗ | ✗ | ✗ |
| 113 | Audit / doctor | **have** `audit` SPEC:201 | ✓ (`audit`, LLM regenerate) | ✗ | ✓ (`doctor`) | ~ (duplicates) | ✗ | ✗ | ✓ (`lint_paper_schema`, `audit_paper_corpus`) | ✗ | ✓ (`--check`) | ✓ (`audit_digests.py`) | ✗ |
| 114 | Auto-fix in the doctor | **gap** | ~ | ✗ | ✓ (`doctor --fix`) | ✓ (merge) | ✗ | ✗ | ✓ (normalize scripts) | ✗ | ✗ | ✗ | ✗ |
| 115 | Status: missing, local edits, orphans | **have** SPEC:198 | ✗ | ✗ | ✗ | ✗ | ✓ (`library_status`) | ✗ | ✗ | ✓ (`lookup --local-only` readiness) | ✗ | ✗ | ✗ |
| 116 | Detect newer arXiv versions | **have** (`status`) SPEC:198 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 117 | Bump a pin to the newer version (`upgrade`) | **gap** (Q10) | ~ (`--update` in place) | ~ (`force`) | ✓ (`update`) | ✗ | ✗ | ✗ | ✗ | ~ (`--refresh`) | ✗ | ✗ | ✗ |
| 118 | Topic watches / alerts | **won't** (discovery non-goal) | ✗ | ✓ (`watch_topic`, `check_alerts`) | ✗ | ✓ (Zotero RSS feeds) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| 119 | Offline mode | **have** `sync --offline` SPEC:196 | ~ | ✗ | ✓ | ✓ (local) | ✓ (local-first) | ✓ | ✓ | ✓ (`--local-only`) | ✗ | ✓ (cache) | ✓ (cache) |
| 120 | `--json` output for scripting | **gap** (only the batch status JSON) | ✓ (search) | · | ✓ (export json) | ✓ (`--json`) | · | ✗ | ✓ (`--json` on locate/search scripts) | ✓ (`--json`) | ✓ | ✓ (`paper.json`) | ✗ |
| 121 | Self-update / installer health check | **gap** (low priority) | ✗ | ✓ (docs) | ✗ | ✓ (`zotero-mcp update`) | ✗ | ✓ (`upgrade`) | ✓ (`install_skills.py doctor`) | ✗ | ✓ (`allpapers-install --check`) | ✗ | ✗ |
| 122 | Usage/quota telemetry (tokens served, API quota) | **won't** | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ | ~ (`network_requests`, delay) | ✗ | ✗ | ✗ |

122 feature rows. refpipe tallies: have 69 (one of them, the git-backed store, is still open as Q5), later 2, won't 22, gap 29.

## Top 10 features refpipe lacks that users of these tools rely on

Ranked by how many tools ship the feature × how often a refpipe user would hit the gap (the seven measured `references/` dirs, SPEC:9-20). Effort: S ≤ 1 day, M ≤ 1 week, L > 1 week. "No-LLM fit" asks whether the feature can be deterministic inside the CLI.

| Rank | Feature (rows) | Who has it | Effort | No-LLM fit | Note |
|---|---|---|---|---|---|
| 1 | **BibTeX / list import**: `refpipe add --from-bib refs.bib` maps `eprint`/`doi`/`url` fields to canonical ids and reports entries that do not resolve (#9) | pp, papis, zot | S | ✓ | Every LaTeX project already has a .bib. Resolution reuses `add`; unresolved entries go to the skill, matching the title-search rule SPEC:123 |
| 2 | **Tags in front matter + grouped INDEX.md** (#98) | pp, papis, zot, cp, ct | S | ✓ (the agent picks tags; the CLI validates and indexes) | ct's `tagged/` symlink view shows demand; refpipe can group INDEX.md by tag instead of using symlinks, which grep misses (SPEC:166) |
| 3 | **Citation graph from data already on disk**: parse `src/*.bib`/`*.bbl` (and Crossref `reference` for DOIs) into `refs.jsonl`; `refpipe refs <slug>` marks which refs are already in the store or the project (#48, #89, #90) | arx, a2a, ct, papis, amcp, ads | M | ✓ (no S2 needed; arx proves the arXiv→arXiv case) | Feeds the NOTES "References to follow up" section deterministically |
| 4 | **Open-access PDF resolution for DOI/SSRN entries** via Unpaywall/OpenAlex, plus "does an arXiv version of this DOI exist?" (#24) | allp, ct, zot | M | ✓ | Reduces manual `--pdf` hand-offs; stays legal (no shadow libraries, SPEC:37). OpenAlex data is CC0 (PaperIngestTools §A #26) |
| 5 | **Whole-store search** (BM25 over NOTES + `paper.md` + `src/`) without making qmd mandatory (#105, #108) | pp, arx, zot, ads, amcp, papis | M | ✓ (BM25/FTS5 needs no LLM; embeddings would need a model, which is not an LLM call but is heavy) | Spec defers this to qmd (Q12). An `rg` wrapper over `$REFPIPE_HOME/papers/*/NOTES.md` is S and covers most of the "do I already have a paper on X" case |
| 6 | **Section outline + structured extraction from `src/`** (sections, equations, tables) as derived files, e.g. `outline.md` and `equations.tex` (#41, #43, #44) | a2a, a2p, amcp, ads | M | ✓ (a2a does it with regex, no LLM) | Lets agents jump to the right line; complements the skill's verbatim-equation rule |
| 7 | **Version upgrade + diff**: `refpipe upgrade <slug>` re-pins to the latest `vN`, keeps the old layer, prints a source diff (#34, #117) | a2p (`--diff`), papis, pp | S–M | ✓ | `status` already detects new versions (SPEC:198); acting on that is the missing half (Q10) |
| 8 | **One-command multi-harness skill install** (`refpipe install skill [--claude --codex --gemini]`, managed block) (#72) | pp, zot, ct, allp, cp, amcp, arx | S | ✓ | Every competitor ships an installer; `npx skills add` needs Node, and refpipe users already have uv |
| 9 | **Backup / multi-machine story**: notes-only git remote push plus `refpipe sync` re-fetch on the other machine; optional tarball `refpipe backup` (#57, #58) | zot (sync), papis (git), pp (backup) | M | ✓ | Must not push e-prints to a hosted repo [INFERENCE: a private GitHub remote is still "your servers" under the arXiv ToU wording quoted in SPEC:20] |
| 10 | **Published-version + retraction check**: from arXiv `doi`/`journal-ref` and Crossref `update-to`/`relation` metadata, flag "published as…" and "retracted" in `status`/`audit` (#85, #92) | zot (Zotero flags, Scite), allp, ads, papis | M | ✓ [INFERENCE: Crossref exposes `update-to` and `relation`; I did not verify this against the API in this study] | Directly improves `references.bib` venue accuracy, which is now hand-kept (SPEC:187) |

Runners-up (all S, all no-LLM): `.bib` filtered to keys cited in the manuscript (#91, papis `filter-cited`); `refpipe rm/unlink` (#68); `--refresh` and re-derive when the xberg/HTML converter version changes (#32, #50; amcp `EXTRACTOR_VERSION`); `--json` on every command (#120); DOI/arXiv-id sniffing from a supplied PDF (#13, papis `pdf2doi`); BibTeX import from Zotero/papis libraries (#16).

## Five refpipe features none of these tools have

1. **Per-project manifest that pins exact identities**, i.e. arXiv `vN`, repo commit SHA and licence, with `sync` rebuilding `references/` from it (#63, SPEC:93-111, 196). The closest are ct's `papers/db.yaml`, which describes the notes schema rather than pinning versions, and ads's session-scoped `set_project_dir`, which keeps no on-disk manifest.
2. **Materialization into real files via APFS clonefile / Linux reflink**, so plain `rg` and agent grep from the project root find the references without a duplicate-storage cost (#64, SPEC:158-176). The others copy (pp `export`, a2a `-o`), symlink (ads, which rg misses by default per the SPEC:162-168 test), or serve through MCP.
3. **Code repos as first-class references**: exact-SHA fetch with `HEAD == sha` verification, SPDX licence, sparse `paths`, and `@software` bib entries (#14, #37, #87, SPEC:142-147, 188). claude-paper only detects GitHub links, and no other tool pins code.
4. **Shared NOTES.md vs per-project PROJECT.md (`consult_for`)**, with drift detection and `promote` back to the store (#74, #75, SPEC:149-156). This targets the 54 diverged note copies measured in SPEC:13; every other tool keeps a single note per paper.
5. **Deterministic, CI-checkable, public-safe project outputs**: generated INDEX.md + `references.bib` with `index --check` exiting 1 when stale, fail-loud bib rules, and a `.gitignore` block so only manifest/notes/INDEX/bib are tracked (#76, #83, #112, SPEC:29, 178-188). papis `doctor` and ct lint check libraries but do not gate a project's committed outputs.

Also unique, but narrower: SSRN ids (#5); per-layer SOURCE.md provenance with an equation-fidelity grade (#47, #55); `sha256` keys for owner-supplied PDFs (#54); project registry + `gc` (#61, #62); alphaXiv `.md` as an opt-in layer (#23); multiple arXiv versions side by side (#33). One near-overlap to note: **arxiv-mcp-server also turns arXiv HTML into Markdown using MathML `alttext`**, emitting it bare without `$…$` (`src/arxiv_mcp_server/tools/download.py:426-434@aeb82ec`). refpipe's `$alttext$` pre-pass is therefore not unique; keeping the result as a file on disk is.

## Evidence index (path:line@sha unless a URL)

**refpipe**: `~/src/python/refpipe/SPEC.md` (line numbers inline above).

**pp** (`/tmp/refpipe-study/paperpipe@e2532cd`). Command set: `paperpipe/cli/__init__.py:76-94`. `add` flags (`--pdf`, `--doi`, `--venue`, `--no-llm`, `--figures`, `--duplicate`, `--update`, `--from-file`): `paperpipe/cli/papers.py:181-213`. `show -l`: `papers.py:838-861`. `audit` flags: `cli/export.py:23-39`. `export --to`: `cli/export.py:151-171`. Everything else is cited in `docs/prior-art/PaperpipeStudy.md` at the same SHA: id parsing `core.py:152-195`, missing `/html/` `core.py:171`, title auto-pick `cli/papers.py:160-176`, pacing/Retry-After `paper.py:58-184`, PDF-always-latest `paper.py:325`, `source.tex` truncation `paper.py:427-435`, FTS5 `search.py:290-327`, unlocked `index.json` `core.py:407-411`, backup `backup.py`, install `install.py:62-166`, MCP `paperqa_mcp_server.py:305-505`, open issues #8 (bib) and #48 (citation graph).

**amcp** (`/tmp/refpipe-study/arxiv-mcp-server@aeb82ec`). Tool list: `README.md:184-204`. Storage `~/.arxiv-mcp-server/papers`: `README.md:459`. Retry/406/backoff settings: `README.md:461-468`. Prompts: `README.md:410-418`. Plugin manifests: `README.md:134-140`. Alttext: `src/arxiv_mcp_server/tools/download.py:426-434`. `EXTRACTOR_VERSION`: `download.py:147-151`. Versioned aliases collapsed to the bare id: `download.py:623-642`. Flattening of `\input`/`\import`/`\subimport`: `tools/latex_flatten.py:22-23,309-359`. LaTeX cache: `tools/latex.py:65,161-239`. In-process limiter (`min_interval=3.0`): `arxiv_api.py:30-46`; no `fcntl`/`FileLock` anywhere in the package (grep). Retry-After parsing: `arxiv_api.py:139-197`. BibTeX `@misc`: `tools/export_citations.py:133-154`. S2 citation cache TTL: `tools/citation_graph.py:53-54`. Watches: `tools/alerts.py:155-194`. Semantic search (MiniLM): `tools/semantic_search.py:27`.

**papis** (`/tmp/refpipe-study/papis@528baa6`). Commands, downloaders, importers, exporters and explorers registry: `pyproject.toml:150-235` (24 downloaders; importers include arxiv, bibtex, crossref, dblp, doi, isbn, pdf2arxivid, pdf2doi, pmid, zenodo; exporters bibtex, csl, csv, json, typst, yaml). Arxiv downloader is PDF only: `papis/downloaders/arxiv.py:16,65-66`. `add --link/--git/--auto-doctor/--fetch-citations`: `papis/commands/add.py:395-467`. Duplicate check: `add.py:301-335`; `unique-document-keys`: `papis/defaults.py:65`. `notes-name: notes.tex`: `defaults.py:154`. Doctor checks: `papis/doctor.py:993-1007`. `bibtex iscited/filter-cited`: `papis/commands/bibtex.py:77-87,592`. Citations and cited-by: `papis/citations.py:39-309`. `serve --git`: `papis/commands/serve.py:607`. Whoosh backend: `doc/source/configuration.rst:133-141`. Plugins (papis-zotero, papis-libgen, papis-ask, papis.nvim, papis-rofi/dmenu, papis-firefox): `README.rst:195-233`. papis-scihub: `doc/source/scihub.rst:4-15`.

**zot** (`/tmp/refpipe-study/zotero-mcp@c019311`). Three access routes and install-skill: `README.md:45-53`. Capabilities (search incl. full text and semantic; add by DOI/URL/ISBN/BibTeX/file with OA PDFs; merge duplicates; Scite retractions): `README.md:56-63`. Token cost of MCP vs skill: `README.md:150-165`. Tool list: `docs/tools.md:85-163`, with `read_pdf_pages` image mode at `:105` and `find/merge_duplicates` at `:145-147`. Managed AGENTS block: `src/zotero_mcp/skill_install.py:42`. Zotero itself: data + file sync https://www.zotero.org/support/sync ; full-text indexing https://www.zotero.org/support/searching ; duplicate merging https://www.zotero.org/support/duplicate_detection ; retraction notices https://www.zotero.org/blog/retracted-item-notifications/ ; Better BibTeX auto-export https://retorque.re/zotero-better-bibtex/exporting/auto/ .

**ads** (`/tmp/refpipe-study/mcp-ads-arxiv@6ebd745`). Features: `README.md:51-55`. Project symlinks: `README.md:76-93`; `src/mcp_ads_arxiv/server.py:102-104,394-422`. Tools table: `README.md:171-181`. `fetch_tex` delegates to arxiv-to-prompt and writes a flattened `source.tex`: `acquire.py:89-104`. Docling: `convert.py:14-22`. Global `literature_review.bib`: `config.py:46-47`, `bib.py:1-40`. `LIT_CACHE_DIR`: `config.py:5,26`. Deterministic survey: `survey.py:1-4`. Token/quota stats: `cache.py:200-240`.

**cp** (`/tmp/refpipe-study/claude-paper@0af55d0`). Features: `README.md:31-40`. Storage tree + `index.json`: `README.md:168-195`. Installer: `README.md:47-75`. Images via poppler: `plugin/skills/study/SKILL.md:349-353`. Agent-edited `index.json`: `SKILL.md:366-390`. Tags: `SKILL.md:173-174`.

**ct** (`/tmp/refpipe-study/research-papers-plugin@fa13501`). Per-paper files: `README.md:12-18`. Skills (retrievers incl. scihub/institutional, claims, verify-citations, tag-papers): `README.md:30-76`. Scripts: `README.md:84-92`. Installer: `README.md:122-146`. Project layout + gitignore template: `README.md:160-178`. Fetch waterfall arXiv/S2/Unpaywall: `plugins/research-papers/scripts/fetch_paper.py:6-13,38-163`. Identity: `paper_hash.py:2-8`. Provenance: `stamp_provenance.py:2-8`. Bib export: `export_bibtex.py:6-8`. S2 graph: `get_citations.py:6-8`. Cross-refs: `cross-reference-papers.py:1-9`. Keymap: `build_keymap.py:6-14`. Render: `render_pages.py:6-9`. Audit: `audit_paper_corpus.py:2-9`. db manifest: `paper_db_manifest.py:2-10`.

**arx** (`/tmp/refpipe-study/arx@2febef8`). Architecture and features (daemon, XDG cache, `citations.jsonl`, cross-process 3 s): `README.md:1-48`. CLI (`lookup`, `fetch --detach/--refresh/--include-*`, `--json`, `index` = Tantivy BM25, `search --scope`, `locate`): `README.md:120-220`. Fetch JSON layout (`source/e-print.tar.gz` + `extracted`): `README.md:226-243`. Id normalization keeps a typed `vN`: `crates/arx-core/src/arxiv.rs:1453-1490`. Rate-limit state + 429 pause: `crates/arx-core/src/rate_limit.rs:52-208`, `arxiv.rs:28-31`.

**allp** (`/tmp/refpipe-study/allpapers@25a3702`). Rules + format ladder: `README.md:13-41`. Eight tools: `README.md:389-401`. Lookup modes (DOI, arXiv, PMC, PMID, title): `README.md:408-466`. Ladder incl. shadow libraries: `README.md:504-540`. Composite BibTeX authorities: `scripts/allpapers-bibtex:2-23`. `arxiv-source` (mktemp, exit 3 = PDF-only): `scripts/arxiv-source:2-17`. Concurrent OA locate: `scripts/allpapers-locate:2-16`.

**a2a** (`/tmp/refpipe-study/arxiv2agent@7f215b8`). `find`/`fetch`/`digest`, "no LLM inside", rate-limited and cached: `README.md:9-15`. Digest layout (sections, tables, equations, algorithms, listings, figures, `references.json`, footnotes): `SKILL.md:34-54`. Batch rule ≥3 s: `SKILL.md:39`. Retry/backoff: `src/arxiv2agent/arxiv_api.py:34-61`. Reuses the arxiv-to-prompt cache: `src/arxiv2agent/fetch.py:13-30`. Extractors: `src/arxiv2agent/extract.py:158-339`.

**a2p** (`/tmp/refpipe-study/arxiv-to-prompt@13330a0`). Flags `--no-comments`, `--no-appendix`, `--local-folder`, `--list-sections`, `--section`, `--force-download`, `--lock-timeout`, `--figure-paths`, `--abstract`, `--expand-macros`, `--token-count`, `--diff`: `src/arxiv_to_prompt/cli.py:89-178`. Per-paper `FileLock`, completeness marker, atomic publish: `src/arxiv_to_prompt/core.py:15-19,121-230`. **arxiv-latex-mcp** (`/tmp/refpipe-study/arxiv-latex-mcp@b47b313`): tools `get_paper_prompt`, `get_paper_abstract`, `list_paper_sections`, `get_paper_section` at `arxiv_latex_mcp/server.py:189-235`; `search_papers` with a rate-limited GET at `arxiv_latex_mcp/search.py:37-38,117`.
