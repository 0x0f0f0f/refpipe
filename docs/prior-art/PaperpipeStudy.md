# paperpipe deep study (for refpipe)

Repo: https://github.com/hummat/paperpipe, studied at **e2532cdad6f00ba50d888027206577677f223e27** (2026-11-25), cloned to `/tmp/refpipe-study/paperpipe`. All `path:line` refs below are at that SHA. Version 1.13.0, MIT, © 2025 Matthias Humt.

## 1. Architecture

- Python `>=3.10` (`pyproject.toml`); the `mcp` and `paperqa` extras need 3.11+. Build backend: hatchling. Entry points: `papi = paperpipe.cli:cli` and `paperqa_mcp = paperpipe.paperqa_mcp_server:main`.
- Core deps: `arxiv>=2`, `click>=8`, `requests`, `tomli` (py<3.11).
- Extras:
  - `llm` = litellm
  - `leann` = leann-core + hnsw backend
  - `paperqa` = paper-qa[...] (a very heavy set), fhlmi, pymupdf4llm
  - `mcp`
  - `bibtex` = bibtexparser<2
  - `figures` = pymupdf
  - `all`
- Runtime store: `~/.paperpipe/` (env `PAPER_DB_PATH`). `config.py:23-32` reads it **once, at import time**, into module globals `PAPER_DB`, `PAPERS_DIR`, `INDEX_FILE`. Config lives in `<db>/config.toml` (env `PAPERPIPE_CONFIG_PATH`).
- Tests: 653 `def test_` across `tests/` (about 11.8k LOC). pytest runs with `--cov-fail-under=75` and skips `integration` tests by default.
- CI (`.github/workflows/ci.yml`): commit-lint (conventional commits) on PRs, plus ruff, pyright (basic), pytest, uv build, and twine check on Python 3.13. Other workflows: Claude Code review and `@claude`, a tag-triggered PyPI publish, and release-notes generation via git-cliff.
- Public API: `paperpipe/__init__.py` does `from .x import *` for every module with `__all__ = ["cli"]`. Almost every useful function is `_underscore`-private, so **there is no stable library API**. The `cli()` group callback runs `ensure_db()`, which creates `~/.paperpipe` as a side effect (`cli/__init__.py:66-72`).

| Module | LOC | Role | Coupled to LLM/RAG? |
|---|---:|---|---|
| paper.py | 2536 | arXiv fetch, rate limiting, PDF and e-print download, figures, regex equations, naming, LLM prompts and runners, add/update/regenerate | ~900 LOC is LLM (lines 830-950, 1011-1817) |
| config.py | 1051 | DB paths, config.toml, tag normalisation and arXiv category→tag map, many LLM/PQA settings | mostly LLM/PQA |
| cli/papers.py | 1056 | `add`, `regenerate`, `show`, `notes`, `remove` | partly |
| search.py | 1003 | rg/grep wrapper, FTS5 `search.db`, audit heuristics | no |
| leann.py | 964 | LEANN semantic index (incremental manifest) | RAG |
| cli/ask.py | 932 | `papi ask` (PaperQA2/LEANN) | RAG |
| paperqa.py | 841 | PaperQA2 staging/indexing | RAG |
| cli/index.py | 770 | `papi index` (pqa, leann, search backends) | mostly RAG |
| install.py | 733 | install skills (symlink) and MCP configs for claude/codex/gemini | no |
| cli/search_cli.py | 588 | `search`, `list`, `tags` | no |
| paperqa_mcp_server.py | 525 | FastMCP tools `retrieve_chunks`, `list_pqa_indexes`, `get_pqa_index_status` | RAG |
| core.py | 447 | arXiv ID normalisation, index.json load/save, name safety, fuzzy scoring, notes template | no |
| cli/models.py | 434 | probe LLM/embedding models | LLM |
| cli/helpers.py | 387 | BibTeX import, Semantic Scholar ID detection and fetch, RateLimiter | no |
| cli/export.py | 251 | `audit`, `export` | no |
| backup.py + cli/backup.py | 225+52 | tar backup with optional MuPDF image recompression | no |
| cli/system.py | 222 | `path`, `install`, `uninstall`, `docs` | no |
| cli/rebuild.py | 200 | `rebuild-index` from meta.json files | no |
| matching.py | 183 | fuzzy paper-name matching, interactive pickers | no |
| cli/__init__.py, output.py, misc | ~180 | Click group with aliases, quiet/debug output | no |
| **Total package** | **13,583** | **≈6.1k LOC (~45%) is LLM or RAG** | |

Skills (`skills/`, 355 lines total): `papi` (98 lines, plus `references/commands.md` at 66), `papi-ask`, `papi-compare`, `papi-curate`, `papi-ground`, `papi-init`, `papi-verify`. `papi install skill` symlinks them into `~/.claude/skills`, `~/.agents/skills` (Codex) and `~/.gemini/skills` (`install.py:62-166`).

## 2. `papi add <arxiv id>` traced end to end

**Step 1. Input resolution** (`cli/papers.py:119-176`, `_resolve_identifier_to_arxiv_id`)
1. Semantic Scholar ID or URL. Detection is a heuristic (`cli/helpers.py:159-185`): any string containing `semanticscholar.org`, a 40-character hex string, or a string over 40 characters that is >80% hex. The paper is fetched from `api.semanticscholar.org/graph/v1/paper/{id}` with fields `title,authors,abstract,year,venue,externalIds,url` and `externalIds.ArXiv` becomes the ID (`helpers.py:226-291`). S2 requests are spaced at least 0.1s apart and retried on 429 with backoff of 1, 2, 4s. If the paper has no arXiv ID, the input is rejected with "only arXiv papers are supported" (`papers.py:397-398`).
2. `normalize_arxiv_id` (`core.py:152-195`) accepts:
   - IDs in the new style `YYMM.NNNNN(vN)` and the old style `cat(.sub)/NNNNNNN(vN)`
   - `arXiv:` and `abs/` prefixes and a trailing `.pdf`
   - arxiv.org URLs under `/abs/`, `/pdf/` and `/e-print/` (not `/html/`)
   - otherwise it searches for an embedded ID anywhere in the string
3. Otherwise a title search: arXiv API query `ti:"..."`, max 5 results, ranked by `difflib` similarity (`paper.py:276-315`). The top result is auto-picked if similarity ≥0.85. Below that, the user picks interactively; on a non-TTY the top result is auto-picked anyway (`papers.py:160-176`).
4. If resolution fails, a PDF URL or local PDF falls through to `_add_local_pdf`.

Batch inputs: `--from-file` accepts JSON (the export format), `.bib` (bibtexparser<2) or a text file with one ID per line (`papers.py:405-489`).

**Step 2. Dedupe** (`paper.py:1838-1898`)
- The reverse map arXiv base ID → names comes from `index.json` (`core.py:134-149`).
- Re-adding is a no-op ("skipped"). `--update` refreshes in place. `--duplicate` adds another copy named `name-2`, `name-3`, and so on.

**Step 3. Metadata** (`paper.py:254-273`)
- Primary path: the `arxiv` PyPI client (export.arxiv.org query API), keeping title, authors, abstract, primary_category, categories, published, updated, doi, journal_ref and pdf_url (`paper.py:187-207`).
- On any exception it trips a **process-wide breaker** and switches to scraping the `arxiv.org/abs/<base>` Highwire `citation_*` meta tags (`paper.py:210-251`). `PAPERPIPE_ARXIV_NO_API=1` forces the scrape path.

**Step 4. Naming** (`generate_auto_name`, `paper.py:901-942`). Order of attempts:
1. A title prefix before `:` if it is ≤3 words and ≤30 chars ("NeRF: …" → `nerf`).
2. **An LLM call** for a short name, which is non-deterministic.
3. `1706_03762`-style fallback from the arXiv ID.

Collisions get `-2`, `-3`. Names are validated by `_is_safe_paper_name` (`core.py:198-214`). **The store is keyed by this human slug, not by a canonical ID.**

**Step 5. Rate limiting** (`paper.py:58-184`)
- A global lock enforces ≥3.0s between any two arXiv requests (`_wait_for_arxiv_request`).
- The User-Agent is `paperpipe/<ver> (+github url)`.
- Content GETs retry 3 times on 429/5xx, honouring `Retry-After` in both its seconds and HTTP-date forms, and otherwise backing off 2^n seconds.
- A paper therefore needs ≥3 paced requests (API metadata, PDF, e-print), so ≥6-9s each [INFERENCE from the code].

**Step 6. PDF** (`paper.py:318-335`, `469-502`)
- Fetched from `https://arxiv.org/pdf/<base ID>`, which is **always the latest version**, even if the user passed `vN`.
- `download_pdf_from_url` streams to a temp file with **no size cap and no `%PDF` magic check** on this path. `_looks_like_pdf` exists in `core.py:69-75` but is only used for local ingest.

**Step 7. LaTeX e-print** (`download_source`, `paper.py:338-466`)
- Fetched from `arxiv.org/e-print/<id as given>`. The download is streamed to a temp file with a 500 MB cap.
- Tar members are read **in memory only** (never `extractall`, so tarslip is impossible). Only `.tex` members are kept, each ≤100 MB and ≤500 MB in total.
- Main-file detection: a file named `main.tex` or `paper.tex` wins. Otherwise the largest file containing `\begin{document}`. Otherwise the largest `.tex` file.
- **No real `\input` flattening.** `source.tex` is the main file followed by every other `.tex` file appended in sorted order, each after a `% --- file: X ---` marker, then truncated to 1.5 MB (`paper.py:427-435`).
- Not a tar: it tries gzip, then plain text. The result is kept only if it contains `\begin{document}`. A PDF-only e-print therefore fails all three paths and returns `None` (logged as "PDF-only submission").
- **The original tarball, .bib/.bbl/.sty files and figures are discarded** unless `--figures` is passed. With `--figures`, `\includegraphics` targets are pulled from the tar (`paper.py:519-661`): extension guessing, matching by basename, collision prefixing, size caps. With no LaTeX, images come from the PDF via PyMuPDF (`paper.py:664-750`).

**Step 8. Generated content** (`paper.py:1011-1076`, `1660-1816`). The default model is `gemini/gemini-3-flash-preview` (`config.py:34`); the LLM path runs unless `--no-llm` is passed.
- Up to **5 LLM calls per paper** (name, tldr, summary, equations, tags). Each prompt carries the full LaTeX (or PDF text) as context; there is no chunking, only a context-window precheck (`paper.py:1218-1260`).
- Prompts: tldr is 2-3 sentences, "use ONLY information explicitly stated" (`1699-1709`). The summary has Core Contribution / Method / Key Details sections, under 400 words, strictly grounded (`1721-1745`). For equations the LLM must "Copy equations EXACTLY" in a fenced `latex` block plus Meaning/Variables (`1758-1777`); this means **equations.md is LLM-written, not verified verbatim**. Tags: 3-5, preferring existing tags (`1798-1803`).
- Backends (`_run_llm`, `1437-1527`):
  - litellm: `drop_params` for `reasoning_effort`, `num_ctx` sized for Ollama, and `<think>` blocks stripped
  - `claude -p` headless, with tools and settings disabled and the prompt on stdin (`1264-1316`)
  - `agy` (Antigravity) CLI (`1319-1404`)
- Non-LLM fallback (also used when any LLM call fails):
  - regex equations `extract_equations_simple` covering equation, align, align* and `\[\]`, capped at 20 (`753-778`); the better `_extract_equation_blocks` (`800-827`) adds `*`/gather variants and dedupes, but is only used by audit
  - a metadata summary with section headings (`1090-1127`)
  - a tldr made of the title plus the first sentence of the abstract (`1079-1087`)
- Without LaTeX, the PDF text is extracted for the LLM with pymupdf4llm, falling back to fitz when that output is less than half as long (`952-1008`). In that case no equations are generated.

**Step 9. Write and index** (`paper.py:1984-2030`)
- Writes `summary.md`, `equations.md`, `tldr.md`, `meta.json` and a `notes.md` template (`core.py:78-104`).
- Any exception, including Ctrl-C, `rmtree`s the half-built directory (`2005-2009`).
- Then updates `index.json` with an atomic tmp+replace (`core.py:407-411`), with **no file lock**, so two concurrent `papi add` runs can lose an update [INFERENCE].
- Finally upserts `search.db` if it exists (`search.py:580-594`).

**Versions (vN).** Not modelled:
- `meta.arxiv_id` is whatever the user typed; the abs fallback strips the version (`paper.py:216,240`).
- `updated`, `doi`, `journal_ref` and `pdf_url` are fetched but **dropped** from `meta.json`.
- The PDF is always the latest version while the e-print follows the typed ID, so the two can come from different versions.
- No checksum and no fetch timestamp per artifact.

## 3. Schemas

`index.json` is a dict keyed by paper name:
```json
{ "nerf": { "arxiv_id": "2003.08934", "title": "...", "tags": ["computer-vision", "..."], "added": "2026-..T.." } }
```
`rebuild-index` (`cli/rebuild.py:18-55`, `_scan_paper_directory`) rebuilds it from the `meta.json` files and may copy extra fields: authors, doi, year, venue, tldr, abstract, url, semantic_scholar_id, citation_count, categories.

`papers/<name>/meta.json` for arXiv papers (`paper.py:1991-2002`):
```json
{ "arxiv_id", "title", "authors": [], "abstract", "categories": [], "tags": [], "published", "added", "has_source": bool, "has_pdf": bool }
```
For local PDFs or URLs (`paper.py:2033+`, meta dict at 2147-2161): `arxiv_id: null`, `published: null`, plus `year`, `venue`, `doi`, `url`, `source_url`. A second paper with the same `source_url` is blocked (`papers.py:57-97`).

Files per paper: `paper.pdf`, `source.tex`, `summary.md`, `equations.md`, `tldr.md`, `meta.json`, `notes.md`, `figures/`.

`search.db` (`search.py:290-327`):
- `search_meta(key, value)` with `include_tex` set to 0 or 1
- `papers_fts` = `fts5(name UNINDEXED, title, authors, tags, abstract, summary, equations, notes, tex, tokenize='porter')`
- Queries rank with `bm25(papers_fts, 0,10,3,5,2,1,1,0.5,0.2)`. If FTS5 cannot parse the query, each word is re-quoted and the words are AND-ed (`search.py:426-523`).

## 4. Other commands

- **`papi search`** (`cli/search_cli.py:61-395`). Modes:
  - `--rg/--grep`: shells out to `rg --fixed-strings -i --context 2 --max-count 200` (or grep) over `**/{summary.md,equations.md,notes.md,meta.json}`, adding `source.tex` with `--tex`; `--json` output is supported (`search.py:23-134`)
  - default: FTS5 BM25 when `search.db` exists, otherwise an in-memory fuzzy scan
  - `--hybrid`: FTS plus a grep boost
  - `-p` limits the search to named papers
  - `papi index --backend search` builds `search.db`
- **`papi export --to DIR`** (`cli/export.py:151-251`): **`shutil.copy`** of one file per paper into a flat directory as `<name>_summary.md`, `<name>_equations.md` or `<name>.tex`; `--figures` adds `copytree <name>_figures/`. No symlinks, no manifest, no INDEX, no bib, no provenance. The default directory is `./paper-context`.
- **`papi docs`** prints `AGENT_INTEGRATION.md`: an AGENTS.md snippet with a command list, decision tree and search-escalation ladder (rg → BM25 → hybrid → `leann_search` → `retrieve_chunks` → `papi ask`). Skill `papi-init` tells the agent to splice that snippet into AGENTS.md/CLAUDE.md under `## Paper References (PaperPipe)`.
- **Skills**:
  - `papi`: the CLI-first decision tree; check existence via `papi search "<id>"`
  - `papi-curate`: the agent writes the project note (claims, method, eval, limitations, ≤15-word quotes with citations)
  - `papi-verify`, `papi-compare`, `papi-ground`, `papi-ask`: thin prompt skills
  - The repo already embodies "agent writes notes, CLI is deterministic" for curation, but **not** for summary and equations, which the CLI produces via its own LLM calls.
- **MCP** (`paperqa_mcp_server.py:305-505`): FastMCP tools `retrieve_chunks`, `list_pqa_indexes`, `get_pqa_index_status`, all over the PaperQA2 index; it has a hardened unpickler (`133-160`). LEANN ships its own `leann_mcp`. `papi install mcp [--repo]` writes `mcpServers` into the claude/gemini/codex configs (`install.py:185+`).
- **`rebuild-index`**: scans `papers/*/meta.json` and validates the directories (`cli/rebuild.py`); it backs up the old index as `index.json.backup.*`.
- **`backup`** (`backup.py`): an uncompressed tar of the DB including the PQA/LEANN indexes but excluding `search.db`. Optional MuPDF image downsampling (`--level high|medium|text`) runs in killable worker processes, and the LEANN manifest sizes are patched afterwards.

## 5. Project health (as of 2026-12-05)

- 278 commits from 2025-12-21 to 2026-11-25. 270 are by the maintainer (hummat); 3 are by an external contributor (szabgab, adding the Dependabot config) and 5 by dependabot. **Bus factor 1.**
- Commits per month: 27 (Dec), 131 (Jan), 51 (Feb), 10, 3, 11, 20, 5, 1, 11, 4, 4 (Nov). That is a burst followed by a steady trickle, with 45 commits in the last 6 months.
- Releases: 39 tags (v0.1.0 on 2025-12-23 to v1.13.0 on 2026-10-06) and 29 PyPI releases. 23 tags fell in Dec–Jan, then roughly one minor release a month or less.
- GitHub: 39 stars, 1 fork, 6 open issues/PRs.
- Issues: 32, all opened by the maintainer, i.e. self-tracking. Open ones: #48 `papi expand` (citation graph), #26/#25 LEANN, #8 verified BibTeX via `papi show -l bib`, #7 `papi attach`.
- PRs: 33, all merged except dependabot #62. The only non-bot outside PR is #2 (Dependabot config).
- PyPI (pypistats): about 210 downloads/month, 36/week.
- Process: heavily AI-assisted (Claude review workflows; `AGENTS.md`/`CLAUDE.md`/`GEMINI.md`). Conventional commits are enforced and a security-audit PR (#57) landed. Small oddity: `ROADMAP.md` is listed in hatch `only-include` but does not exist.

## 6. Fit against refpipe requirements

| refpipe needs | paperpipe status |
|---|---|
| Canonical-ID store key (`arxiv:<id>v<n>`) | ✗ store keyed by a human/LLM slug; version not recorded |
| Raw LaTeX e-print tree `src/` | ✗ tarball discarded; only a concatenated, truncated `source.tex` |
| arXiv HTML (MathML alttext) | ✗ absent |
| alphaXiv markdown | ✗ absent |
| PDF plus markdown for non-arXiv | ~ PDF kept; text extracted on the fly for the LLM only and not stored (pymupdf4llm, not xberg) |
| `metadata.atom` raw | ✗ parsed and partly dropped |
| SOURCE.md provenance and equation fidelity | ✗ only `has_source`/`has_pdf` |
| Verbatim equations | ✗ LLM-rewritten `equations.md`; the regex fallback is verbatim but capped at 20 |
| Repos pinned by commit | ✗ out of scope |
| Per-project manifest, overlay NOTES, INDEX.md, references.bib | ✗ (bib is an open issue, #8) |
| Materialize via symlink/clonefile | ✗ `export` copies flat files |
| CLI with no LLM calls | ✗ LLM by default; `--no-llm` exists |
| Agent skill and AGENTS snippet | ✓ good prior art |
| arXiv politeness (UA, 3s pacing, Retry-After, API breaker → abs scrape) | ✓ solid, worth copying |
| rg-friendly on-disk layout plus FTS5 | ✓ |

## 7. Options

**(a) Depend on paperpipe (as a library or by calling `papi`)**
- Pros: arXiv fetching, an FTS index and skills for free; on PyPI.
- Cons:
  - No stable library API (private `_add_single_paper` etc., star-import `__init__`).
  - The import-time global `PAPER_DB` forces env-var juggling per call.
  - `cli()` creates `~/.paperpipe` as a side effect.
  - The store layout lacks every raw layer refpipe needs, and its slug keys conflict with canonical IDs.
  - The LLM is on by default, and `paper-qa`-sized extras invite dependency bloat. The core install is light (arxiv, click, requests).
  - Python-only; a Rust refpipe could only shell out to `papi`.
  - We would still have to build manifests, repos, materialisation, INDEX/bib and raw layers alongside it, ending up with two stores.
- **Verdict: no.**

**(b) Contribute upstream**
- Pros: the global store already exists; the maintainer is active and responsive to his own issues.
- Cons:
  - The project's identity is "paper DB + PaperQA2/LEANN RAG + LLM summaries". refpipe's core (canonical-ID keys, raw-layer retention, per-project manifests, git repos pinned by SHA, symlink materialisation, no-LLM CLI) would mean changing the storage key and the meta schema, a breaking migration for existing users.
  - Repos are clearly out of scope.
  - There is no precedent of merging substantive outside PRs (the only external PR is a Dependabot config) [INFERENCE: acceptance of large features is uncertain; small ones like `export --link`, keeping `src/` from the tarball, or persisting `updated`/version in meta.json look plausible].
  - Release cadence would gate us.
- **Verdict: file small, independent upstream PRs as goodwill (store tarball/version, `/html/` URL parsing, PDF size cap). Do not base refpipe on landing them.**

**(c) Fork or copy specific files.** A full fork is not worth it: about 45% is RAG/LLM to delete and the storage model is wrong. Cherry-picking functions is worthwhile. MIT obligation: keep "Copyright (c) 2025 Matthias Humt" and the MIT permission notice with the copied portions, e.g. a `THIRD_PARTY_NOTICES` file plus a header comment in each copied file. No other conditions, and no patent clause (unlike Apache-2.0 opensrc). The code quality is good: typed, pyright basic, ruff, tested, defensive (size caps, no extractall, path-safe names). It is verbose because of `echo_*` UI calls interleaved with logic, and globals are used for pacing and the breaker.

Worth copying (Python refpipe), or porting as a reference (Rust):
| What | path:line | LOC | Note |
|---|---|---:|---|
| arXiv ID regexes, `arxiv_base_id`, `_arxiv_base_from_any`, `normalize_arxiv_id` | core.py:107-131, 152-195 | ~70 | add `/html/` and `arxiv.org/abs/..vN` version capture |
| `_is_safe_paper_name`, `_slugify_title`, `_looks_like_pdf`, atomic `save_index` | core.py:198-214, 32-43, 69-75, 407-411 | ~45 | |
| UA, global 3s pacing, `Retry-After` parse, `_request_arxiv_content` retry | paper.py:58-184 | ~125 | best part of the repo |
| `_fetch_arxiv_metadata_abs` (abs-page citation_* scrape) and API→abs breaker | paper.py:210-273 | ~65 | keep raw Atom too |
| `download_source` streaming, size caps, gzip/plain fallbacks, main-file heuristic | paper.py:338-466 | ~130 | rewrite the tail: extract the tree safely to `src/`, do real `\input` resolution, no 1.5 MB truncation |
| `_extract_figures_from_latex` | paper.py:519-661 | ~140 | only if we want a `figures/` view; with `src/` kept it is mostly redundant |
| `_extract_equation_blocks`, `_extract_section_headings`, `_extract_name_from_title` | paper.py:800-827, 784-797, 830-845 | ~60 | deterministic verbatim equations |
| `_extract_pdf_text` pymupdf4llm-vs-fitz ratio heuristic | paper.py:945-1008 | ~60 | idea only (refpipe plans xberg) |
| Semantic Scholar fetch with retry | cli/helpers.py:226-380 | ~150 | replace the sloppy ID heuristic at 159-185 |
| FTS5 schema plus query-quoting fallback | search.py:290-327, 426-523 | ~140 | only if refpipe ships its own search (vs qmd/rg) |
| rg invocation and `--json` parsing | search.py:23-175 | ~150 | thin; easy to rewrite |
| Skill install by symlinking into claude/agents/gemini skill dirs | install.py:62-166 | ~100 | pattern reference |
| Prompt and skill text: AGENT_INTEGRATION.md, skills/papi*, `papi-curate` | — | ~400 lines md | MIT; adapt for the refpipe SKILL.md |
| Grounded summary/tldr/equation prompts | paper.py:1699-1803 | ~100 | reuse inside the SKILL.md (agent-side), not in the CLI |

Total copied code: roughly 800-1,000 LOC, of which about 300 (pacing, metadata, source download) carries most of the value.

**(d) Reimplement**
- Pros: the right data model from day one (canonical IDs, raw layers, versions, checksums, repos, manifests, symlink/clonefile materialisation, no LLM). Language choice stays open; a Rust version can port the arXiv-politeness logic in about 200 lines.
- Cons: re-discovering arXiv quirks (API 429 lockouts, the abs fallback, PDF-only e-prints, gzip-not-tar sources, Retry-After as an HTTP date), all of which paperpipe has already encoded and tested (`tests/test_paper.py`, 2,053 LOC).

**Recommendation: (d) with (c) as reference or copy.** If refpipe is Python, vendor the ~300 LOC of arXiv fetch/pacing plus the ID normalisation with the MIT notice. If it is Rust, port the same logic and cite it. Optionally pursue (b) for small upstream fixes. Do not take paperpipe as a runtime dependency.

### Bugs and gaps found (useful for upstream PRs)
1. A version pin is not honoured: the PDF uses the base ID (`paper.py:325`) while the e-print uses the typed ID (`342`); `updated`/doi/journal_ref are dropped from meta.json (`1991-2002`).
2. `download_pdf_from_url` has no size cap and no `%PDF` check (`paper.py:469-502`).
3. `source.tex` concatenates instead of flattening and truncates at 1.5 MB (`paper.py:427-435`); the tarball is discarded.
4. `normalize_arxiv_id` ignores `/html/` URLs (`core.py:171`).
5. `index.json` has no locking under concurrent adds (`core.py:407-411`).
6. The S2 detector treats any string over 40 characters that is >80% hex as an S2 ID (`cli/helpers.py:178-183`).
