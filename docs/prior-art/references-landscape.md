# references/ for coding agents: landscape, evidence, packaging (2026-12-05)

Detail reports (every claim linked to its primary source):
- `local://PaperIngestTools.md`: 32 paper tools and 10 conversion engines; the closest competitors.
- `local://CodeContextTools.md`: 25 repo and docs context tools; the files-on-disk subset.
- `local://GrepVsVectorEvidence.md`: 28 retrieval claims, 14 paper benchmarks, the gap, and a RefBench sketch.
- `local://MarketAndLegal.md`: 19-row pricing table, licensing clauses, buyer segments, skill distribution.

Spot-checked against the primary source: arXiv API ToU ([tou](https://info.arxiv.org/help/api/tou.html)), Context7's source-code post ([blog](https://upstash.com/blog/context7-source-code)), the paperpipe README ([repo](https://github.com/hummat/paperpipe)), the DCI paper ([2605.05242](https://arxiv.org/abs/2605.05242)), and the Cursor forum thread on semantic search.

## 1. Local inventory (measured 2026-12-05)

| Repo | Papers | Repos | Size | How ingested | What git tracks |
|---|---|---|---|---|---|
| python/quant/newresearch | 133 + 98 ml4t-selected + 2 books | 1 (submodule) | 1.2G | Layers per paper: alphaXiv 122, arXiv HTML 114, LaTeX `src/` 117; xberg for 27 non-arXiv PDFs. `gen_index.py` builds INDEX.md and the .bib, importing `metafreq/scripts/gen_bib.py` from another repo. No ingest skill in this repo. | `references/*` ignored except `repos/` |
| python/metatheory | 80 | 12 (shallow clones, mathlib4 gitlink) | 415M | `read-arxiv-paper` skill (458 lines, alphaXiv-first); INDEX appended by hand | **6,112 full-text files committed** |
| python/metatheory-refresh | 116 | 16 | 443M | Skill variant (480 lines; adds a `gen_bib.py` step) | **6,243 full-text files committed** |
| python/ehypergraph-experiments | 114 (NOTES only) | 15 (`repos.toml`: url, commit pin, SPDX license) | 2.7M | Pointer model: NOTES, SOURCE and metadata only. `scripts/fetch_references.py` (stdlib, 3 s arXiv delay) restores the PDF and `src/`; `gen_bib.py --check`. | Nothing yet (no commits) |
| python/metaphysics | 6 | 0 | 8.5M | arXiv layers; `SUMMARY.md` synthesises across papers | No remote |
| julia/Metatheory.jl | 1 | 0 | 20K | HTML and atom only, **no NOTES.md** (ingest unfinished) | Untracked (public upstream repo) |
| rel-int/pyfaust | 0 | 1 (goethe) | 2.1M | Clone only; no INDEX | Ignored |

Duplication across repos, counting `papers/` folders only:
- 369 paper folders hold 211 distinct arXiv IDs.
- 86 IDs sit in two or more repos, about 165 MB of duplicate files.
- 54 of those 86 have **diverged NOTES.md**. Part of that is wanted (`consult_for` is specific to each project); the rest is drift.
- Repos cloned twice: egg, egglog, discopy, pyzx, polars, mathlib4, chyp, rewalt, yarrow-diagrams, foresight.

Skill drift: 5 copies of `read-arxiv-paper` in 3 versions (458, 480 and 248 lines).
- The published version is alphaXiv-first; your stated rule is LaTeX-first.
- xberg appears in no skill.
- `fetch_references.py` fetches only the PDF and `src/`.

Legal exposure today:
- metatheory and metatheory-refresh commit alphaXiv text, PDFs and LaTeX for papers under arXiv's default license.
- That is fine while the repos stay private. If one goes public, it breaks arXiv's "store and serve" clause and alphaXiv's terms.
- ehypergraph-experiments' pointer model is the form you can publish.

## 2. Who else does this

Nobody combines all six of:
1. a LaTeX-first source ladder,
2. provenance and equation-fidelity records (SOURCE.md),
3. agent routing notes (`consult_for`),
4. a generated INDEX and .bib,
5. pinned repos with their licenses,
6. one deduplicated cache per machine.

Closest:
- **hummat/paperpipe** (MIT, 39★, pushed 2026-11-25).
  - One global `~/.paperpipe/papers/<name>/` holding `source.tex`, `equations.md`, `summary.md`, `tldr.md` and `notes.md`, plus `index.json`.
  - Reaches agents through a skill, an MCP server, and an AGENTS.md snippet.
  - `papi export --to` *copies* papers into a repo; optional RAG through PaperQA2 or LEANN.
  - Lacks: `consult_for`, the HTML and alphaXiv layers, code repos, links into repos instead of copies.
- **estevesjh/mcp-ads-arxiv** (MIT, 28★). A global LaTeX library plus per-project symlinks ("no data duplication"). Access is MCP only, there are no notes, and it targets astrophysics.
- **blazickjp/arxiv-mcp-server** (Apache-2.0, 3.3k★). Reads LaTeX by section and keeps a global `~/.arxiv-mcp-server/papers`. Access is MCP-mediated, with no notes or index.
- **vercel-labs/opensrc** (Apache-2.0, 3.0k★, 91k npm downloads/month). Version-pinned source clones in one cache, `~/.opensrc/repos/<host>/<owner>/<repo>/<version>/`. The idiom is `rg x $(opensrc path pkg)`. This is your `repos/` half, already solved.
- **andrewyng/context-hub** (`chub`, MIT, 14k★). Curated markdown with frontmatter in a global `~/.chub`. Agent annotations persist locally.
- Hosted, all answering through tool calls rather than files on disk:
  - Context7: free tier of 1,000 calls; Pro $10/seat. It added grep, glob and read tools for source code on 2026-12-02.
  - alphaXiv MCP (26 tools), Nia ($15–99/seat; also indexes arXiv), Asta (Semantic Scholar snippet search).
  - Paid paper tools: Consensus, Elicit, scite.
  - Edison / PaperQA2, which is vector RAG.
- Hosted docs-for-agents services are thinning out in 2026:
  - Docfork shut down.
  - Chroma Cloud is closing.
  - Exa deprecated its exa-code endpoint.
  - Smithery's hosted proxy closed.

## 3. Evidence

See `GrepVsVectorEvidence.md`. Grep over good files matches or beats vector retrieval at your scale; indexes mostly cut tokens rather than raise accuracy. Grep degrades as the corpus grows: in the DCI paper, going from 100K to 200K documents cost 13.6 points of accuracy and more than doubled tool calls. Two things are unmeasured:
- local corpus vs MCP paper tools vs web search, on tasks about papers;
- LaTeX source vs PDF-extracted text, on downstream accuracy.

That benchmark is open; you would be the one to publish it.

## 4. Recommendation

- **Open source: one CLI plus one thin skill**, the opensrc/qmd pattern.
  - A skill alone cannot deduplicate across repos; only a process that owns a cache can.
  - Measured adoption: qmd's CLI gets 331k downloads/month against 6.5K skill installs; opensrc 91k against 4K. Your bundle has 87 installs in total; `read-arxiv-paper` has 8.
- **No hosted full-text service.**
  - arXiv's ToU forbids storing and serving e-prints without the copyright holder's permission or a license that allows it.
  - About 48% of all arXiv papers, and about 73% in q-fin, use the default license (agent's samples of ~1,300 records each).
  - alphaXiv's terms forbid scraping and commercial use.
  - What could be hosted later: metadata, notes and `consult_for`, links, and CC-BY full text. Only teams or enterprises with private corpora show a paying need.
- Design, taken from your own data:
  - **Global cache**, keyed by canonical ID (`arxiv:<id>v<n>`, `doi:`, `gh:<owner>/<repo>@<sha>`). It holds the raw layers plus SOURCE.md, and the notes that belong to the paper itself: TL;DR, method, verbatim equations.
  - **Per-project manifest**: `references.toml`, which is ehypergraph's `repos.toml` extended to papers.
  - **Per-project overlay NOTES**: `consult_for` and notes about this project.
  - **Generated INDEX.md and .bib.**
  - **Materialisation** by APFS `cp -c` (clonefile: real files, shared blocks) or by symlinks.
- Symlink caveat: ripgrep does not descend into symlinked directories without `-L`. Test each agent's grep tool before choosing symlinks.
- Fetch ladder: e-print `src/`, then arXiv HTML, then PDF converted with xberg. alphaXiv only as an opt-in layer for personal use, because of its terms.
