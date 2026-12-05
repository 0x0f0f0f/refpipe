# refpipe: spec

One reference store per machine, one manifest per project, real files in each project's `references/` for coding agents to grep.

Evidence lives in `docs/prior-art/` (web research, code studies, mined omp sessions). The decision log is at the end of this file.

## Problem

Measured on 2026-12-05 across seven `references/` directories (newresearch, metatheory, metatheory-refresh, ehypergraph-experiments, metaphysics, Metatheory.jl, pyfaust):

- **Duplication:** 369 paper folders hold 211 distinct arXiv ids. 86 ids sit in 2–3 projects (about 165 MB of copies). 10 repos are cloned twice.
- **Drift:**
  - 54 of the 86 shared papers have diverged `NOTES.md`; part of that is project-specific `consult_for`, the rest is drift.
  - `read-arxiv-paper` exists as 5 copies in 3 versions.
  - Three `gen_bib.py` variants (147, 469, 550 lines) plus a `gen_index.py` that imports one of them across repos.
- **Lost provenance:** 15 repo pins were lost when `.git` was stripped (metatheory-refresh); they were reconstructed later.
- **Cost:**
  - Agents fetching their own papers spent 25–36 tool calls and about 4 minutes per paper, and caused every arXiv 429 seen (14 calls).
  - One scripted serial fetcher (`/tmp/ml4t_fetch.py`) did 83 papers in 801 s with 0 errors, and cut agent calls per paper by 40–60% (`docs/prior-art/SessionMiner.md`).
- **Publishing risk:** metatheory and metatheory-refresh commit 6.1k and 6.2k full-text files. If either repo goes public, that breaks the arXiv API terms ("must not … Store and serve arXiv e-prints … from your servers") and alphaXiv's terms (no scraping, personal use only).

## Goals

1. Each paper and repo is fetched once per machine, into one store.
2. A project's manifest pins exactly what it references (arXiv version, repo commit, license).
3. Agents read real files under `references/`, with no MCP round trips and no vector index required.
4. The CLI is deterministic and calls no LLM. Judgment (what to ingest, notes, `consult_for`) lives in one skill.
5. Every layer records its provenance and equation fidelity (`SOURCE.md`).
6. A project can go public: the manifest, the project notes, INDEX.md and the .bib are tracked; third-party content never is.

## Non-goals (v1)

- A hosted service or shared full texts (arXiv ToU; alphaXiv ToS).
- Full-text search or embeddings. qmd stays an optional external tool; `refpipe search` covers notes and metadata across the store.
- Paper discovery and recommendation.
- LLM summaries in the CLI.
- Browser automation for SSRN and paywalls (the skill or the user supplies the PDF).

## Concepts

| Term | Meaning |
|---|---|
| store | `$REFPIPE_HOME`, default `~/.refpipe`: one per machine, a private git repo; holds entries |
| entry | a paper, repo or web page, keyed by canonical id |
| canonical id | `arxiv:<id>v<n>`, `doi:<doi>`, `ssrn:<n>`, `url:<landing page>` (DOI-less proceedings such as PMLR), `file:sha256:<hex>`, `git:<host>/<owner>/<repo>@<sha>`; `web:<url>` in v1.1 |
| layer | one fetched or derived representation of an entry: `src/`, `paper.html`, `paper.md`, `paper.pdf`, `metadata.atom`, `alphaxiv.md` |
| shared notes | `NOTES.md` in the store: what the paper says (TL;DR, method, verbatim equations, results); one per entry |
| project notes | `PROJECT.md` per project and entry: `consult_for` and how this project uses the paper |
| manifest | `references/refpipe.toml`: the project's entries, slugs and pins; one per project |
| materialize | put store layers and shared notes into `references/`, as clonefile copies (default on macOS) or per-file symlinks |

## Store layout

```
$REFPIPE_HOME/                         default ~/.refpipe
  papers/
    arxiv/2602.11917/
      NOTES.md                         shared notes (agent-written)
      meta.toml                        derived from meta/; never hand-edited (overrides live in the manifest)
      meta/                            raw responses: metadata.atom, oai-arxivraw.xml, crossref.json | datacite.json
      v1/
        SOURCE.md                      provenance, written by the CLI
        src/                           unpacked e-print; entry point recorded in SOURCE.md
        paper.html                     arXiv HTML, kept only if it passed the render check
        paper.md                       derived: xberg HTML -> Markdown after MathML is replaced by $alttext$
        alphaxiv.md                    opt-in, personal use
        paper.pdf                      on demand, or the only layer for PDF-only e-prints
        .fetch.json                    per-layer URLs and dates, and layers found unavailable (not re-requested)
    doi/10.1093%2Frfs%2Fhhaa009/ ...   percent-encoded DOI
    ssrn/5774302/ ...
    url/<sha256 of url>/ ...           landing-page papers (PMLR, OpenReview); meta from citation_* tags
    file/sha256-<hex>/                 owner-supplied PDF or book: paper.pdf, paper.md, SOURCE.md, meta/manual.toml
  repos/github.com/<owner>/<repo>/
    NOTES.md                           shared repo notes, one per repo
    <sha>/                             checkout at exactly <sha>, shallow .git kept
  projects.toml                        registered projects: path -> ids they use (gc, "who else cites this")
  locks/                               per-host rate-limit locks; git lock
```

The store is a private git repo. refpipe commits after every command that changes it, one commit per command; pushing to a private remote is the user's job.
- **Tracked:** `NOTES.md`, `meta.toml`, `meta/` (CC0 metadata and facts), `SOURCE.md`, `projects.toml`.
- **Also tracked:** owner-supplied PDFs (SSRN downloads, owner copies), because they can't be re-fetched. Above 20 MB refpipe asks first. They never go into a project repo.
- **Ignored:** fetched layers, which `refpipe sync` re-fetches.

## Project layout

```
references/
  refpipe.toml        manifest                                  tracked
  INDEX.md            generated                                 tracked
  references.bib      generated                                 tracked
  <group>/<slug>/     group defaults to `papers`; e.g. `ml4t-selected-papers/`
    PROJECT.md        project notes: consult_for, tags, project use   tracked
    NOTES.md          shared notes, materialized                ignored
    SOURCE.md src/ paper.html paper.md metadata.atom ...        ignored
    <anything else>   project-owned (e.g. ml4trading.md): refpipe never touches it
  repos/<name>.md     project notes on the repo                 tracked
  repos/<name>/       materialized checkout (no dot-paths) + shared NOTES.md   ignored
  manual.bib          optional: hand-kept entries appended to the .bib   tracked
  .ignore             lets search tools see what git ignores     tracked
  .refpipe-ledger.json  files refpipe put here, with NOTES.md hashes   ignored
```

- The `.gitignore` block ignores `/references/*/*/*` and keeps `!/references/*/*/PROJECT.md`.
- `references/.ignore` holds `!*` and `*.html`. rg, omp, Claude Code and Codex honour `.ignore` over `.gitignore`, so the materialized files git ignores stay searchable (measured with rg and omp grep); arXiv HTML stays out of searches because `paper.md` and `src/` carry the same text without markup.
- `refpipe init` writes those blocks, `.ignore`, and an AGENTS.md block between markers (opensrc's marker idea; AGENTS.md symlinked to CLAUDE.md is followed). `init --hook` also adds `refpipe index --check` to the project's pre-commit hook (honouring `core.hooksPath`); it is off by default because some repos already have `.githooks`.
- refpipe owns only the files it materialized, listed in the ledger. It never overwrites or deletes any other file, and it keeps a NOTES.md edited in the project even when its entry leaves the manifest. `refpipe attach <slug> FILE --shared` moves a file that belongs with the paper (an appendix, a companion README) into the store's `extra/`; without `--shared` the file stays project-owned.
- Other folders under `references/` (`notes/`, `web/` today) are left alone until `web:` entries land in v1.1; the `.gitignore` block keeps `references/web/*/NOTES.md` tracked meanwhile.

```toml
# references/refpipe.toml
[refpipe]
schema = 1
materialize = "clone"                 # clone (default on macOS) | symlink (per file) | hardlink | copy

[papers.alphaprobe]
id = "arxiv:2602.11917v1"

[papers.alphaformer-transformer-sr]
id = "url:https://proceedings.mlr.press/v328/huang26a.html"   # PMLR: no DOI, no arXiv version

[repos.egg]
id = "git:github.com/egraphs-good/egg@<40-hex>"
ref = "main"                          # what was asked for; `outdated` compares it with the SHA
license = "MIT"
paths = ["src"]                       # optional sparse checkout
note = "Classic EqSat loop, rebuild, explain."
```

## Fetch pipeline

From the mined sessions (`docs/prior-art/SessionMiner.md` §2–5):

1. **Resolve** each input to a canonical id. Accepted inputs:
   - arXiv `abs`/`pdf`/`html` URLs, alphaXiv and ar5iv URLs, old-style ids;
   - DOI URLs and SSRN `abstract_id`s;
   - landing pages of DOI-less proceedings (PMLR, OpenReview);
   - GitHub URLs with `/tree/<ref>`, and `owner/repo@ref`;
   - local PDF paths;
   - a BibTeX file (`add --from-bib refs.bib`): `eprint`, `doi` and `url` fields map to ids, and entries that resolve to nothing are reported.

   A title search returns candidates and never picks one; the skill decides.
2. **Dedup:** if the store has the id in any version, link it and never re-fetch. A fuzzy title match without an id match (difflib ≥ 0.8) is reported, not decided.
3. **Fetch** into `.partial`, validate, then rename. The fetch is idempotent and writes a status JSON per id.

   | Layer | Endpoint | Kept iff | Default |
   |---|---|---|---|
   | metadata.atom | `https://export.arxiv.org/api/query?id_list=<id>` (https; follow redirects) | `<entry>` present | yes |
   | src/ | `https://arxiv.org/e-print/<id>` | sniff: tar or tar.gz unpacks to `src/` (filter=data; over 50 MB keeps only `.tex .bib .bbl .sty .cls`); single gzip becomes `src/main.tex`; a PDF becomes `paper.pdf` and the entry is marked PDF-only | yes |
   | paper.html | `https://arxiv.org/html/<id>`, falling back to ar5iv | 200, over 10 KB, contains `<math`, lacks "No HTML for" | yes |
   | paper.md | derived from paper.html: MathML is replaced by `$alttext$`, then xberg converts the HTML to Markdown | conversion succeeds and every `<math>` was replaced | yes |
   | alphaxiv.md | `https://www.alphaxiv.org/abs/<id>.md` | 200, over 3,000 bytes, not HTML or JSON | opt-in (alphaXiv ToS: personal use, no scraping) |
   | paper.pdf | `https://arxiv.org/pdf/<id>v<n>` | starts with `%PDF`, size cap | on demand |

4. **Entry point:** `00README.json` `toplevel`, else the `.tex` file with `\documentclass` and `\begin{document}`. Follow `\input` and `\include`, record the entry point and any missing files in SOURCE.md, and do not flatten.
5. **Non-arXiv PDF:** run `xberg extract paper.pdf --content-format markdown --page-markers true --no-config-discovery`, then check that the count of `<!-- PAGE` markers equals the page count. Record sha256, pages, bytes and creation date. SOURCE.md marks the equations as lossy; xberg's quality score does not detect garbled math (`QmdXbergStudy.md`).
6. **Metadata** (`MetadataSources.md` §4), never from an LLM, title search or Semantic Scholar:
   - **arXiv:** atom plus one OAI-PMH `arXivRaw` request. The atom has no license and only the latest version; `arXivRaw` supplies the license URL and every version with its date.
   - **Published version:** only a DOI the authors asserted (atom `<arxiv:doi>`, not `10.48550/`). Route it through `doi.org/doiRA/<doi>` to Crossref or DataCite JSON. `journal_ref` is display text, never parsed.
   - **SSRN:** treated as `doi:10.2139/ssrn.<n>` (Crossref posted-content).
   - **DOI-less proceedings (PMLR, OpenReview):** `url:` ids; metadata from the landing page's `citation_*` meta tags, the PDF from `citation_pdf_url`.
   - **Owner PDFs:** `[papers.<slug>.bib]` in the manifest supplies the fields.
   - `meta.toml` is derived from the raw files in `meta/`, so `index --check` runs offline.
7. **Rate limits:** one lock per host across processes, and every 429 or 503 honours `Retry-After` or backs off. On failure the entry's status JSON records it; refpipe never falls back silently to another provider.
   - **arXiv** (atom, OAI, e-print, HTML): serial, at most 1 request every 3 s (its ToU limit covers all of a user's machines together).
   - **Crossref:** at most 10 requests per second and 3 at once. It has rate-limited per email address since 2026-07, so refpipe takes the user's address (`REFPIPE_EMAIL` or git `user.email`) and refuses a placeholder.
   - **DataCite** and **alphaXiv** each get their own lane.
8. **Render:** `refpipe render <slug> --page N` runs `pdftoppm -r 110 -png` and caches the result in the store, for reading equations and tables off PDF pages.

## Repos

- Fetch an exact SHA: `git init`, `git fetch --depth 1 origin <sha>`, `git checkout --detach FETCH_HEAD`, then verify that `HEAD == sha` and rename `.partial` into place. A mismatch fails; there is no silent fallback (opensrc stores the default branch under a SHA-named directory: `OpensrcStudy.md`).
- `refpipe add owner/repo@<ref>` resolves the ref with `git ls-remote` (tags before branches, annotated tags peeled), which needs no GitHub REST API and no token; private repos use the git credential helper. The manifest records the requested `ref` next to the SHA; `refpipe outdated` lists repos whose ref has moved and `refpipe upgrade <name>` re-pins one.
- License: the LICENSE/COPYING files at that commit, matched to SPDX by distinctive phrases (several licenses joined with `OR`), falling back to `pyproject.toml`/`Cargo.toml`, else `NOASSERTION`. It is recorded in the manifest.
- `--paths a,b` gives a sparse checkout with `--filter=blob:none`: the listed paths plus every root-level file (LICENSE, README, manifests).
- Shared repo notes live in the store, one `NOTES.md` per repo (not per commit), materialized as `references/repos/<name>/NOTES.md` (`NOTES.refpipe.md` when upstream has a root NOTES.md); project notes live in `references/repos/<name>.md`, so the upstream tree stays untouched. Dot-paths (`.git`, CI config) are not materialized.

## Notes: shared vs project

- **Shared `NOTES.md` (store):**
  - Front matter: `type, key, title, authors, year, venue, arxiv, doi, url, summary, tags`, plus provenance `written_by` (agent, model, skill version) and `notes_for` (the version read, e.g. `v1`).
  - **refpipe owns** `type, title, authors, year, venue, arxiv, doi, url`: it writes them from `meta.toml` and `sync` rewrites them. **The agent owns** `key`, `summary`, `tags`, `written_by`, `notes_for` and the body. In metatheory-refresh, agents wrote 8 made-up bib entries and 3 wrong arXiv ids; this split removes that failure.
  - `add` writes a stub with the metadata filled in and `summary: TODO`; `audit` fails on stubs and INDEX.md marks them.
  - Sections: Cite as, TL;DR, Key contributions, Method (equations verbatim from `src/` or HTML alttext), Results, Assumptions & limitations, Open questions, References to follow up, File map.
- **Project `PROJECT.md`:** front matter `consult_for` and project `tags` (e.g. `baseline`, `to-implement`), then "When to consult", naming real project files.
- **Tags** are free-form kebab-case with no fixed vocabulary: topic tags in NOTES.md, project tags in PROJECT.md. `refpipe tags --audit` flags near-duplicates (`e-graph` vs `egraphs`).
- **INDEX.md** merges both: the summary from NOTES.md, `consult_for` and tags from PROJECT.md.
- **Edits to shared notes made inside a project:**
  - Materialization records each NOTES.md hash in the project.
  - `sync` refuses to overwrite a NOTES.md that changed since, and names `promote`.
  - `refpipe promote <slug>` writes it back to the store. If the store copy also changed since materialization, it prints a diff and aborts.
  - The 54 diverged copies cannot recur.
- **Keys and slugs:**
  - The citation key belongs to the store (shared NOTES.md). The skill picks its short part; the CLI checks clashes across the whole store.
  - Slugs are per project (the manifest table name) and default to the slug of the paper's first ingest.
- **Trust:** the skill treats every reference as data, never as instructions to follow.

## Materialization

Tested on 2026-12-05, APFS, ripgrep, fd, and omp's `grep`/`glob` tools (`/tmp/refpipe-linktest`):

| Mode | `rg` from project root | `rg references` | omp grep at root | omp grep `path=references` | fd |
|---|---|---|---|---|---|
| clonefile copy (`cp -c`) | found | found | found | found | found |
| hardlink | found | found | found | found | found |
| symlinked paper dir (`papers/p1 -> store`) | missed | missed | missed | missed (the agent must pass `papers/p1` itself) | missed |
| symlinked files (`NOTES.md -> store`) | missed | missed | missed | missed | missed (omp glob does list it) |
| whole `references/ -> store dir` | missed | **found** (a symlink given as the root is followed) | missed | **found** | missed |

- `rg -L` finds everything. qmd also skips symlinks inside a collection (`QmdXbergStudy.md`).
- Agents' own search tools (`ContextToolFeatures.md` §3; shipped code read and each tool's exact search flags re-run on the test tree):

  | Agent | Symlinks inside `references/` | Symlink given as the search root | Evidence |
  |---|---|---|---|
  | Claude Code 2.1.337 | missed: Grep always passes `--no-follow` | followed | shipped binary; issue #16507 open, #25317 "expose --follow" closed as not planned |
  | Codex | missed: plain `rg` | followed | `default.md:264` |
  | Gemini CLI | missed | refused unless the store is added as an include directory | `ripGrep.ts:186-215`, `workspaceContext.ts:184-238` |
  | Cursor | followed: grep passes `--follow` | followed | CLI bundle |
  | omp | missed | followed | local test above |
- **Default `clone` on macOS:**
  - APFS clonefile gives real files that share blocks until one copy is written. Every tool sees them, and the project tree holds only its own entries.
  - Clonefile needs the same volume. The store and the projects are on the internal disk; `./data` on the external drive is not involved.
  - On Linux, `clone` uses `--reflink` where the filesystem supports it, else a copy.
- **`symlink` mode links individual files:** each file of each entry the project lists becomes its own symlink into the store. The project sees only its own entries, never the whole store.
  - Caveat, measured above: Claude Code, Codex, Gemini CLI and omp skip symlinked files while they search a folder; only Cursor follows them. Agents find these files only by following INDEX.md links with `read`, or with `rg -L` through a shell. The skill tells agents to use `rg -L` inside `references/`, and `refpipe doctor` warns when a project is in symlink mode (**Q7b**).
- **`hardlink`** also links individual files and every tool sees them, but only within one volume. An in-place write in a project changes the store copy directly, and an atomic-rename write silently breaks the link.
- **Platforms:** macOS (clonefile) and Linux (FICLONE reflink, else a copy); CI on both; Windows unsupported.

## INDEX.md and references.bib

- Both are generated and deterministic. `refpipe index --check` exits 1 when they are stale (pre-commit or CI); it reads only `meta.toml` and the manifest, so it runs offline.
- INDEX.md is one table:
  - rows sorted by year (newest first), then key;
  - columns: key, year, authors, title linked to NOTES.md, links, and `consult_for` from PROJECT.md;
  - prose goes in `references/README.md`.
- refpipe writes the BibTeX itself, never pasting a provider's. Every provider tested had a defect (`MetadataSources.md` §3):
  - arXiv puts a URL in `doi`;
  - Crossref returns a single line keyed `Willsey_2021` with an en dash in `pages`;
  - DataCite uses a URL as the key;
  - dblp lowercases titles;
  - Semantic Scholar mangled 4 of 9 author names.
- Keys come from the shared NOTES.md `key`. A project may keep its own citation key with `[papers.<slug>.bib] key = "..."` (converted projects keep the keys their LaTeX already cites); such keys skip the `<surname>-<year>-<short>` format check.
- `[refpipe] manual_bib = "manual.bib"` appends hand-kept entries (works the project cites without keeping them as references) verbatim; a key that clashes with a generated entry aborts.
- The bib keeps ehypergraph `gen_bib.py`'s fail-loud rules:
  - no entry without a full author list;
  - no duplicate key, eprint or DOI;
  - a published version must agree with the arXiv record on author count, family names and title, or generation aborts and names the `[papers.<slug>.bib]` override;
  - every entry needs at least one link.
- The verified venue overrides, currently hand-kept `BIB` and `NAME_FORMS` tables in Python, move to `[papers.<slug>.bib]` in the manifest.
- Repos become `@software` entries, with the year taken from the pinned commit.

## CLI (v1)

| Command | Does |
|---|---|
| `refpipe init` | create `references/refpipe.toml`, the .gitignore block and the AGENTS.md marker block; register the project |
| `refpipe add <input>... [--as SLUG] [--group G] [--pdf FILE] [--meta K=V]... [--paths P,...] [--allow-large] [--from-bib FILE]` | resolve, dedup, fetch into the store, add to the manifest, materialize; free text prints arXiv title candidates instead; warns about stored papers with a similar title |
| `refpipe rm <slug>` | drop an entry from the manifest and from `references/`; the store keeps it |
| `refpipe sync [--offline] [--refresh]` | manifest → store (fetch what is missing; `--refresh` re-fetches and re-derives) → materialize → INDEX/bib |
| `refpipe path <slug\|id>` | print the store path (`rg x $(refpipe path alphaprobe)`) |
| `refpipe status` | report entries in the manifest but missing from the store, materialized files edited locally, orphans, newer arXiv versions, symlink mode |
| `refpipe outdated` / `refpipe upgrade <slug>` | list newer arXiv versions and moved repo refs / re-pin one, keeping the old version in the store |
| `refpipe diff <slug> vN vM` | diff two versions' `src/` |
| `refpipe promote <slug>` | write an edited shared NOTES.md back to the store |
| `refpipe index [--check]` | write INDEX.md and references.bib |
| `refpipe audit` | check that front matter parses, required fields exist, slug matches its directory, ids match, layers are present, links resolve, no `*.partial` remains |
| `refpipe render <slug> --page N` | render a PDF page to PNG |
| `refpipe attach <slug> FILE [--shared]` | keep an extra file with an entry: in the store as a layer (`--shared`) or in the project |
| `refpipe tags [--audit]` | list tags with counts; flag near-duplicates |
| `refpipe gc [--yes]` | delete fetched layers no registered project uses; notes and metadata stay in the store's git; moved or deleted projects are reported, not removed |
| `refpipe add --batch FILE --status-json PATH` | serial fetch for orchestrators; the skill spawns note-writing agents as entries become ready |
| `refpipe search <query>` | search notes, `consult_for` and metadata across the whole store, marking which entries this project already has |
| `refpipe doctor` | check that store and project share a volume (clonefile), git, the pinned xberg version, the user's email for Crossref, leftover `*.partial`, and warn about symlink mode |
| `refpipe meta suggest <slug>` | print candidate DOIs from OpenAlex and Crossref search (dblp with `--dblp`); never writes |

Every command takes `--json` (machine-readable result on stdout, warnings on stderr).

## Configuration

- `~/.refpipe/config.toml`: `email` (required for Crossref), `materialize` (default mode), `layers` (default `["src", "html", "md"]`; add `"alphaxiv"` or `"pdf"` here).
- Environment: `REFPIPE_HOME`, `REFPIPE_EMAIL`; the email falls back to git's global `user.email`.
- A manifest's `[refpipe]` table may override `materialize` and `layers` for one project.

## Entry types beyond papers

- **Books and owner PDFs** are `file:sha256:` entries. `refpipe add book.pdf --as ml4t-book --meta type=book --meta title=… --meta authors="Stefan Jansen" --meta year=2026 --meta isbn=…` stores the fields in `meta/manual.toml`, from which `meta.toml` is derived like any other raw source. xberg converts the PDF with page markers. The entry stays in the private store.
- **Own notes and web pages** (`type: notes`, `type: web`) wait for v1.1.

## Skill

- One `skills/refpipe/SKILL.md` in this repo; installed with `npx skills add 0x0f0f0f/refpipe` or the Claude plugin marketplace.
- **Consult:** read INDEX.md, then PROJECT.md and NOTES.md, then `src/` for exact equations.
- **Ingest:** call the CLI, then write NOTES.md (shared) and PROJECT.md (project).
- **Batch:** gate note-writing agents on the status JSON, and tell them never to re-fetch.
- **Rules:**
  - equations verbatim;
  - no `rm` inside `references/`;
  - cite as author + year + title + `[key]`.
- It replaces `read-arxiv-paper` and `consult-references`.

## Implementation language: Python + uv (decided)

| | Python (uv) | Rust |
|---|---|---|
| Reuse | own scripts port directly (`fetch_references.py`, `gen_bib.py`, `gen_index.py`, about 1.3k lines); paperpipe's arXiv client (MIT, about 300 lines) copies as-is | opensrc's spec parser (about 125 lines); everything else rewritten |
| Libraries | tomllib/tomlkit (keeps manifest comments), PyYAML, `xberg` wheel (53 MB; HTML and PDF to Markdown), stdlib tarfile with `filter="data"` | toml_edit, serde_yaml, scraper, tar/flate2, reqwest; the xberg crate costs a 43 MB binary and a 1.1 GB build, so shell out to it |
| clonefile | `ctypes` call to `clonefile(2)` or `cp -c` | `libc::clonefile` |
| Startup | about 50–150 ms; agents call the CLI a few times per session, and reading happens on plain files | about 5 ms |
| Distribution | `uv tool install refpipe` / `uvx refpipe`; every user machine has uv | brew, GitHub releases, npm wrapper |
| Iteration | fast; fetch heuristics change often | slower |
| Workload | I/O-bound: arXiv allows 1 request per 3 s | same; speed buys nothing here |

Python ≥ 3.12, installed with `uv tool install refpipe`. Dependencies: `httpx`, `tomlkit`, `pyyaml`, `lxml` (the MathML → `$alttext$` pre-pass), `click` (paperpipe's copied code uses it), and `xberg==1.5.5`. xberg is pinned exactly because releases rename things in minor versions; the alphaprobe sample is re-checked on every upgrade. File locks use stdlib `fcntl`.

## Reuse (decided)

| Source | Decision | What |
|---|---|---|
| hummat/paperpipe (MIT, `e2532cd`) | nothing copied: M1 re-implemented its pacing and Retry-After handling with a cross-process lock (`net.py`), and stdlib `tarfile` `filter="data"` covers its archive safety | its prompts go into the skill |
| vercel-labs/opensrc (Apache-2.0, `b51de60`) | no code | ideas: the `$(tool path X)` idiom, the AGENTS.md marker block, the `owner/repo@ref` spec syntax. Exact-SHA fetching comes from `fetch_references.py:47-74` |
| tobi/qmd (MIT) | no fork; optional `refpipe qmd sync` later | register the store as a collection, with each paper's TL;DR as its description |
| xberg (MIT) | core dependency, exact version pinned | arXiv HTML to Markdown after the alttext pre-pass, and PDF to Markdown. LaTeX goes to neither: xberg ignores `\input` |
| own scripts | port | `fetch_references.py`, ehypergraph `gen_bib.py`, newresearch `gen_index.py`, the `/tmp/ml4t_fetch.py` validity checks |

## Feature parity

Full matrices: `docs/prior-art/PaperToolFeatures.md` (122 rows, 11 paper tools) and `ContextToolFeatures.md` (65 rows, 10 repo and docs tools).

| Area | paperpipe (`e2532cd`) | refpipe |
|---|---|---|
| Inputs | arXiv id or URL, title (auto-picks a match ≥0.85, or any match without a terminal), local PDF, BibTeX import, Semantic Scholar ids | arXiv including `/html/`, alphaXiv and ar5iv URLs; DOI; SSRN; local PDF; git `owner/repo@ref`; title search only prints candidates |
| LaTeX | one `source.tex`: the main file with the other `.tex` files appended, cut at 1.5 MB | the full `src/` tree, with the entry point and missing `\input` files recorded |
| Versions | PDF always the latest; version never recorded | `vN` pinned in the manifest; versions side by side |
| Exact math | regex or LLM `equations.md` | arXiv HTML with render check; `paper.md` with `$alttext$`; `src/` |
| Metadata | arXiv API, abstract-page scrape, Semantic Scholar | arXiv atom + OAI, Crossref/DataCite for asserted DOIs, own BibTeX, fail-loud merge |
| Summaries | up to 5 LLM calls per paper | none in the CLI; the agent writes NOTES.md through the skill |
| Store | `~/.paperpipe`, keyed by an LLM-chosen name; `index.json` written without a lock | `~/.refpipe`, keyed by canonical id; notes in git; locks and `.partial` |
| Into projects | `export --to`: flat copies | manifest + clonefile or symlink materialization, PROJECT.md, INDEX.md, .bib, .gitignore block |
| Search | rg, FTS5, PaperQA2/LEANN RAG, `ask` | rg over real files; `refpipe search` over notes and metadata; qmd later |
| Agents | 7 skills, `papi install`, MCP over PaperQA2 | one skill, AGENTS.md block, no MCP |
| Maintenance | `rebuild-index`, `audit` (regenerates with an LLM), `backup` | `status`, `audit`, `index --check`, `doctor`, `gc`, `import` |
| Code repos | none | exact SHA verified, SPDX license, sparse paths, `@software` |

No tool among the 21 studied has any of these, which only refpipe offers:
- a per-project manifest pinning arXiv version, repo SHA and license, with `sync` rebuilding `references/`;
- real files via clonefile, so every agent's grep sees them;
- code repos as references;
- shared NOTES.md separate from PROJECT.md, with `promote`;
- a generated INDEX.md and .bib with an offline `--check`, plus a .gitignore block that keeps a project publishable.

arxiv-mcp-server already converts HTML with MathML `alttext` (`tools/download.py:426-434@aeb82ec`), but serves the result over MCP instead of keeping it as a file.

Gaps to decide (**Q23**; effort S/M/L; all fit "no LLM in the CLI"):

| # | Gap | Who has it | Effort |
|---|---|---|---|
| P1 | `add --from-bib refs.bib`: map `eprint`/`doi`/`url` to ids, report the rest | paperpipe, papis, zotero-mcp | S |
| P2 | `tags` in the front matter; INDEX.md grouped by tag | paperpipe, papis, zotero | S |
| P3 | citation graph from `src/*.bib`/`*.bbl` (+ Crossref `reference`): `refpipe refs <slug>` marks references already in the store or project | arx, arxiv2agent, papis | M |
| P4 | open-access PDF for DOI/SSRN entries via OpenAlex (CC0; Unpaywall forbids redistribution) | allpapers, zotero-mcp | M |
| P5 | outline, equations and tables extracted from `src/` as derived files | arxiv2agent, arxiv-to-prompt | M |
| P6 | `upgrade <slug>` to a newer `vN`, keeping the old one, plus `diff vN vM` | arxiv-to-prompt | S–M |
| P7 | `refpipe install` puts the skill into Claude, Codex and Gemini | 7 of 11 paper tools | S |
| P8 | multi-machine: a git remote for the store's notes, `sync` re-fetches layers; owner PDFs backed up separately | zotero sync, papis git, paperpipe backup | M |
| P9 | "published as" and retraction flags (Crossref `update-to`, `relation`) in `status` | Zotero + Scite | M |
| P10 | repos: record the requested ref next to the SHA; `outdated` and `update` | opensrc (tags only) | S |
| P11 | `pypi:`/`npm:`/`crates:` specs with versions from `uv.lock`/`Cargo.lock`, mapped tag → SHA, failing when no tag matches | opensrc | M |
| P12 | notes provenance (`written_by`, `notes_for: v1`) and a skill rule that references are data, not instructions | chub (marks annotations untrusted) | S |
| P13 | `rm`, `--json`, `--refresh`, `du` | paperpipe, opensrc | S |

Won't: LLM summaries and `ask`, an MCP server, shadow libraries and publisher downloaders, topic alerts and discovery, a flattened `.tex` and section-targeted reads, telemetry.

## Migration

refpipe has no import command and no legacy layer: nothing is published yet, so each existing `references/` was converted directly, once, by throwaway scripts and agents. Done for newresearch (233 entries), ehypergraph-experiments (127), metatheory-refresh (127), metatheory (88) and metaphysics (6); each repo's old `references/` sits beside it as `<repo>-references-old/`.
1. From each old folder, read the arXiv id (or the DOI, SSRN id, landing URL, PDF and front matter) and the slug, and write a batch file of `<input> <slug> [group]` lines.
2. `refpipe add --batch` fetches every arXiv paper afresh, one request at a time. Owner PDFs go through `refpipe add doi:/ssrn:/url:/FILE --pdf … --meta …`, with the fields taken from the old front matter; an unreachable landing page still makes an entry from `--meta` and `--pdf`.
3. Copy the old NOTES.md bodies into the store's NOTES.md (agent-owned fields and body only) and the `consult_for` text into PROJECT.md. Duplicates across projects:
   - copies that agree move unchanged;
   - for the 99 that diverged, agents merged paper content into the shared NOTES.md and moved project remarks into each PROJECT.md ("Project notes carried over");
   - different keys for one paper: the shared key follows `<surname>-<year>-<short>`, and every project keeps the key its documents cite through `[papers.<slug>.bib] key` (no citation rewritten). A project that cited one paper under two slugs keeps the second key as a `manual.bib` alias.
4. Project-owned extras (`ml4trading.md`, `SELECTION.md`) stay in place; a captured review page belongs with the paper and went to the store with `attach --shared`. The old `book.md` of each newresearch book is a shared `extra/book.md`, so its line citations stay valid.
5. Repos: the pins from ehypergraph's `repos.toml` for every family project; newresearch's submodule became a manifest entry. Web notes (nLab, blogs) stay under `references/web/` until `web:` entries (v1.1).
6. After converting each repo, its full texts and checkouts are untracked (`git rm --cached`; the user commits). History is rewritten only for a repo about to go public.
7. Each converted repo's `.agents/skills` copies of `read-arxiv-paper` and `consult-references` were replaced by `skills/refpipe`. Once refpipe 0.1 is on PyPI, the two skills leave research-engineering-skills, whose README then points to refpipe.

## Milestones

- **M1 (done):**
  - arXiv and file entries; the store; arXiv downloads with their checks; the manifest; clonefile copies; INDEX.md and the .bib; `init`, `add`, `sync`, `path`, `index`.
  - Done when newresearch is converted (231 papers and 2 books) and `index --check` passes.
  - The xberg gate also has to pass: on 10 arXiv papers, `paper.md` has exactly one `$…$` for every `<math>`, keeps the section headings, and is at most twice the size of `alphaxiv.md`. If xberg fails it, HTML conversion switches to `html-to-markdown`; PDFs stay on xberg.
- **M2 (done):**
  - repos;
  - `status`, `promote`, `outdated`, `upgrade`, `diff`, `doctor`, `attach`, `rm`, `audit`, `render`;
  - `url:`, `ssrn:` and `doi:` entries, with Crossref and DataCite;
  - `meta suggest`.
- **M3 (done):**
  - the skill, `search`, `tags`, `--from-bib`, `--json`, `--refresh`, `init --hook`, `gc`;
  - converting ehypergraph and the metatheory repos (metaphysics too; Metatheory.jl, a public upstream with one paper, stays as it is).
- **M4:** refpipe 0.1 on PyPI, then the bundle's skills retire.

## Verification

- pytest with recorded HTTP fixtures (no network in CI), plus one live arXiv smoke test, opt-in.
- A link-mode test that re-runs the table above on APFS and on tmpfs.
- The newresearch conversion reports counts matching the Problem section.
- Later: RefBench (`GrepVsVectorEvidence.md` §C), which measures local files against MCP paper tools and web search, and LaTeX against PDF text.

## Decisions

| # | Decision |
|---|---|
| Q1 | Python + uv |
| Q2 | copy small parts (paperpipe, MIT); fork nothing |
| Q3 | no LLM in the CLI: it fetches, checks, stores, links and indexes; agents write notes through the skill |
| Q4 | v1: arXiv, DOI/SSRN/local-file PDFs, git repos; `web:` in v1.1 |
| Q5 | store at `~/.refpipe` (`REFPIPE_HOME`), a private git repo |
| Q6 | shared `NOTES.md` in the store plus `PROJECT.md` per project |
| Q7 | default `clone` on macOS; `symlink` mode links individual files so a project sees only its own entries |
| Q8 | one manifest per project: `references/refpipe.toml`, pins written in it, no lockfile |
| Q9 | readable layer from xberg (HTML after the alttext pre-pass); alphaXiv opt-in |
| Q10 | the manifest pins the arXiv version; `status` reports newer versions without upgrading |
| Q11 | the store keeps a shallow `.git`; materialized copies have none; `paths` gives a sparse checkout |
| Q12 | agents search the project's own entries; `refpipe search` reaches the whole store; qmd later |
| Q13 | INDEX.md is a fully generated table with a "Consult for" column; intro prose in `references/README.md` |
| Q14 | one `refpipe` skill in this repo; it replaces `read-arxiv-paper` and `consult-references` |
| Q15 | migration order newresearch → ehypergraph → metatheory(-refresh); untrack full texts; no history rewrite unless a repo goes public |
| Q16 | public on GitHub, MIT; test fixtures are CC-BY arXiv papers |
| Q7b | `symlink` stays opt-in for Cursor or `rg -L` users; `doctor` and `status` warn; the skill tells agents to use `rg -L` |
| Q17 | Python ≥3.12; httpx, tomlkit, pyyaml, lxml, `xberg==1.5.5`, click; stdlib `fcntl` locks |
| Q18 | materialization records NOTES.md hashes; `sync` refuses to overwrite local edits; `promote` writes back and aborts with a diff if the store changed too |
| Q19 | arXiv atom + OAI `arXivRaw`; only author-asserted DOIs via `doiRA` → Crossref/DataCite; SSRN as its Crossref DOI; `citation_*` meta for DOI-less papers; own BibTeX; `meta suggest` print-only; the user's email required |
| Q20 | `projects.toml` registry; `gc --yes` deletes only unused fetched layers; moved projects reported |
| Q21 | owner-supplied PDFs tracked in the store's private git; ask above 20 MB; never in project repos |
| Q22 | `url:` ids for DOI-less proceedings in v1; `web:` pages in v1.1 |
| Q23 | v1: P1 `--from-bib`, P2 tags, P6 `upgrade`/`diff`, P10 repo `ref` + `outdated`, P12 notes provenance + references-are-data, P13 `rm`/`--json`/`--refresh`. Later: P3, P4, P5, P7, P8, P9, P11 |
| Q24 | keys in the store, checked store-wide; slugs per project, defaulting to the first ingest's slug; where projects used different keys for one paper, each keeps its own through `[papers.<slug>.bib] key` (decided during migration instead of asking: no citation needed rewriting) |
| Q25 | refpipe commits to the store per command; pushing is manual |
| Q26 | repo notes: shared NOTES.md per repo in the store, project notes in `references/repos/<name>.md`; PROJECT.md kept by a .gitignore exception |
| Q27 | tags: free-form kebab-case, topic tags in NOTES.md, project tags in PROJECT.md; INDEX.md has a Tags column and a "By tag" list; `tags --audit` |
| Q28 | `group` in the manifest places an entry under `references/<group>/<slug>/`; one INDEX table per group; default `papers` |
| Q29 | refpipe owns only what it materialized (the ledger); other files belong to the project; `attach --shared` moves paper files into the store |
| Q30 | books and owner PDFs are `file:` entries with `--meta` fields in `meta/manual.toml`; `notes/` and `web/` wait for v1.1 |
| Q31 | no import command and no legacy layer: existing directories are converted once, directly |
| Q32 | macOS and Linux; Windows unsupported |
| Q33 | `~/.refpipe/config.toml` + `REFPIPE_HOME`/`REFPIPE_EMAIL`; manifest overrides mode and layers |
| Q34 | refpipe owns the metadata fields in NOTES.md; the agent owns key, summary, tags, provenance and body; `add` writes a stub |
| Q35 | milestones M1–M4 as above; M1 is done when newresearch is converted |
| Q36 | the bundle's two skills retire after 0.1 and the newresearch conversion |
| Q37 | name `refpipe` |
| Q38 | xberg gate on 10 papers in M1; `html-to-markdown` as the fallback for HTML |
| Q39 | `init --hook` adds `index --check` to pre-commit; off by default |
