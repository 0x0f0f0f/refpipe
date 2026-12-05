# QmdXbergStudy: qmd (search) and xberg (extraction) for refpipe

Studied commits:
- qmd: `tobi/qmd` @ `8be0c42395c02ff73bce6d6c2e67d7905b0a771c` (2026-11-20), npm `@tobilu/qmd` 2.9.0 (published 2026-11-18). Clone: `/tmp/refpipe-study/qmd`.
- xberg: `xberg-io/xberg` @ `9b0ac01d9d659f7b4ffb34c565debe3275c06297` (2026-12-05, workspace 1.6.0 unreleased). Clone: `/tmp/refpipe-study/xberg`.
- Local runs: brew CLI `xberg 1.4.2`; PyPI wheel `xberg==1.5.5` in a throwaway venv `/tmp/refpipe-study/xv`; qmd 2.9.0 installed into `/tmp/refpipe-study/qmdrun` with `XDG_CONFIG_HOME`/`XDG_CACHE_HOME` pointed into /tmp. Nothing was written to the user's config or repos.

---

## 1. qmd

### 1.1 Facts
| Item | Value | Source |
|---|---|---|
| Language/runtime | TypeScript, ESM; Node ≥ 22 or Bun ≥ 1 | `package.json` `engines`; README §Requirements (L585-595) |
| LOC | ~28.2k TS in `src/` (largest: `store.ts` 7.7k, `cli/qmd.ts` 5.5k, `llm.ts` 2.7k, `mcp/server.ts` 2.4k) | `wc -l src/**/*.ts` |
| License | MIT, © Tobi Lutke | `LICENSE` |
| Install | `npm i -g @tobilu/qmd` / `bunx @tobilu/qmd`; Claude plugin `claude plugin install qmd@qmd`. Measured local install: **220 MB `node_modules`** (node-llama-cpp 43 MB + prebuilt 19 MB, better-sqlite3 28 MB, tree-sitter grammars ~60 MB, typescript 23 MB as a peer dep) | README L28-37, L110-115 |
| Storage | SQLite (better-sqlite3 13.2), **FTS5** `tokenize='porter unicode61'` over `filepath,title,body`; **sqlite-vec 0.1.9** for vectors | `src/store.ts` L1089-1094; `package.json` deps |
| Models | node-llama-cpp 3.22.3, GGUF, auto-download to `~/.cache/qmd/models/` on first `embed`/`query`: embeddinggemma-300M-Q8_0 (~300 MB, embeddings), qwen3-reranker-0.6b-q8_0 (~640 MB), qmd-query-expansion-1.7B-q4_k_m (~1.1 GB, fine-tuned by tobi). **~2 GB total.** Remote OpenAI-compatible embedding endpoint optional | README L596-606, L630-700; `src/llm.ts` L335 |
| Config / index | `~/.config/qmd/index.yml` (honors `XDG_CONFIG_HOME`, `QMD_CONFIG_DIR`, `--index <name>`); DB `~/.cache/qmd/index.sqlite`. Project-local mode: `qmd init` → `.qmd/index.yml` + `.qmd/index.sqlite`, with a trust gate for hooks, out-of-tree paths, custom models | README L847-866, L948-975; `src/store.ts` L724, L3078; `src/collections.ts` L162 |
| Cadence | 0.9.0 (2026-02-15, first npm) → 2.0.0 (2026-03-10) → 2.9.0 (2026-11-17). About 2 majors and many minors in 9 months | `CHANGELOG.md` headers |

### 1.2 Data model
- **Collection** = name → `{path (absolute), pattern (default **/*.md; comma or brace union), ignore[], update (bash hook run before `qmd update`), includeByDefault, context{prefix→text}}`. Addressed as `qmd://<collection>/<relpath>`. Docs get a 6-hex `#docid` (content-hash prefix). See README L884-915.
- **Context**: free text attached to `qmd://coll/prefix` (longest prefix wins) or `/` (global). It comes back with every hit under that prefix (`"context"` field in JSON). README L45 calls it "the key feature". It is set with `qmd context add qmd://coll/path "text"` and persisted in index.yml as `collections.<n>.context`.
- **Typed metadata**: YAML frontmatter under the namespace `qmd: metadata: {k: scalar|flat array}`. You can filter on it with a JSON AST (`eq/in/all/contains/prefix/exists/...`) from the CLI, MCP, SDK, and HTTP. Discovery: `qmd collection metadata`. README L1060-1131.
- **Processors**: a per-collection argv command (or SDK callback) that converts non-md files into ≥0 markdown index docs, which exist only in the index. Fingerprint/version-gated and timeout ≤60 s. `docs/PROCESSORS.md`. A processor could call `xberg` on PDFs.
- **Chunking** (embeddings only; BM25 indexes the whole doc): 900 tokens ≈ 3600 chars with 15% overlap (540 chars). Break points are scored by regex: h1 100, h2 90, h3/code-fence 80, h4 70, hr/h5 60, h6 50, blank line 20, list 5, newline 1. AST chunking for code is opt-in (`--chunk-strategy auto`; TS/JS/Py/Go/Rust). `src/store.ts` L176-182, L235-248; README L791-822.
- **Incremental**: `file_sync_state(collection, relative_path, mtime_ms, size, content_hash, document_id)` provides an mtime+size fast path, then a content hash. Content is deduplicated across collections, and vectors are keyed by content hash ("a shared content hash is embedded for all its collections"). `src/store.ts` L1466-1480; README L716-720. `qmd update` re-scans, and `qmd embed` embeds only the pending hashes.
- **Search modes**: `qmd search` = BM25 only, no models. `qmd vsearch` = vector. `qmd query` = query expansion (lex/vec/hyde) → BM25 + vector per sub-query → RRF (k=60, original ×2, top-rank bonus) → top 30 → Qwen3 reranker yes/no logprobs → position-aware blend (75/60/40% retrieval weight by rank band). Structured query docs: `intent:`, `lex:`, `vec:`, `hyde:` lines. README L487-583; `docs/SYNTAX.md`.
- **CLI**: query, search, vsearch, get (`path[:from[:count]]` or `#docid`), multi-get (glob/list), collection add/list/remove/rename/show/metadata/include/exclude/update-cmd, context add/list/rm, ls, init, status, update [--pull], trust, embed, pull, cleanup, mcp, bench, skill(s). From `qmd --help`.
- **MCP tools**: `query` (searches[], collections[], filter, intent, limit, minScore, candidateLimit, rerank), `get`, `multi_get`, `status`, `metadata`. Transports are stdio and HTTP daemon (`localhost:8181/mcp`, which keeps models warm). README L89-224.
- **How agents are told to use it**: `skills/qmd/SKILL.md` (365 lines). Loop is search → `get`/`multi-get` the full doc → answer citing docids. It tells the agent to write its own `intent/lex/vec/hyde` instead of relying on the expansion model ("You are a better query expander"). `qmd skill install --yes` symlinks it into `.claude/skills/qmd` (`src/cli/qmd.ts` ~L3900-3960).

### 1.3 Measured locally (BM25 only; models not downloaded)
Setup: copied 30 papers from `newresearch/references/papers` into `/tmp/.../store` (136 MB, 92 `.md` files).
- `qmd collection add store`: **0.38 s** wall for 92 md files (index + FTS; no embeddings).
- `qmd search "information coefficient ICIR" -n 5`: **0.10 s**. `--json` search: 0.09 s. Context text shows up on hits as expected.
- Index size: 15.5 MB for 185 doc rows (4 collections over overlapping content).
- `qmd search mathcal` matches, but FTS5 `unicode61` splits `\mathcal{F}` into `mathcal`, `f`, so equation search is weak. Use rg for exact LaTeX.
- Titles: the first H1 is used. Files without one get the filename stem (`Title: alphaxiv`).
- Vendor latency numbers (old): CHANGELOG 0.9.0 (L1238-1241) gives warm `query` with the MCP daemon at ~16 s → ~10 s, and ~3 s model load (L1360). Full hybrid `query` costs seconds. `search` costs ~0.1 s.

### 1.4 Symlinks: tested
`fastGlob(..., { onlyFiles: true, followSymbolicLinks: false, dot: false })` in `src/cli/qmd.ts` L2219-2225 (and hidden path segments are filtered out after the glob).
| Layout inside the collection | Indexed? |
|---|---|
| `references/papers/<id>` → symlink to store dir | **No**. Skipped (`projsym` got only the real `INDEX.md`) |
| `references/linked-notes.md` → symlink to a file | **No**. Skipped |
| collection **root** is (or passes through) a symlink | **Yes**. The path is resolved to the realpath at `collection add` time (index.yml stored `/private/tmp/.../store/papers`) |
| APFS clonefile (`cp -c -R`) dir | Yes (regular files) |
| hardlinked file | Yes |
| dot-dirs (e.g. `.refpipe/`) | No (`dot:false` + segment filter) |

So qmd behaves like rg without `-L`: per-paper symlinks in a project are invisible to it. clonefile/hardlink materialization is indexed, and content-hash dedupe means no extra embedding cost. However, every collection that contains the same file returns its own hit, so you get duplicate results across collections (seen: the same `#ef3719` from `rootsym` and `store`).

### 1.5 Options for refpipe
**(a) Optional integration (recommended as an add-on, not a dependency).**
- Register the store once: `qmd collection add <store>/papers --name refs --mask "**/{NOTES,SOURCE,paper,alphaxiv}.md"`. Per paper, run `qmd context add qmd://refs/<slug> "<TL;DR>"`. Indexing the store, not the projects, avoids the symlink problem and the duplicate hits.
- Per-project relevance: `consult_for` lives in the project overlay `NOTES.md`, which is a real file in the project. Two ways to use it:
  1. Register `<project>/references` as a second small collection (overlays + INDEX.md only, since store files are symlinked and skipped automatically), and add `qmd context add qmd://<proj>/papers/<slug> "<consult_for joined>"`.
  2. Emit the overlay frontmatter as `qmd: metadata: {consult_for: [...], project: <name>, kind: overlay}`. Then `--filter '{"field":"project","operator":"eq","value":"newresearch"}'` scopes the search.
- Implement this as `refpipe qmd sync`, which shells out to `qmd collection add|context add|update`, idempotently, only if `qmd` is on PATH. Use the CLI, not hand-edited index.yml, because index.yml is qmd's internal and churns.
- Do not put model download or embedding in refpipe's critical path. Leave `qmd embed` to the user.

**(b) Fork/copy: no.** It is a different runtime from either candidate refpipe stack, and ~28k LOC. The parts worth having are RRF+rerank and the fine-tuned expansion model, which depend on node-llama-cpp and GGUF models. The pieces refpipe could reuse are ideas, not code: content-hash dedupe, the mtime+size fast path, heading-scored chunking, and prefix "context" text.

**(c) rg + INDEX.md as the baseline (recommended default).** A refpipe corpus has dozens to a few hundred papers of markdown, LaTeX and HTML. rg is milliseconds on that, needs zero install, and every agent already uses it. INDEX.md with `consult_for` does the routing that qmd "context" does. qmd's real gain is semantic recall when vocabulary differs, e.g. "parent selection" vs "Bayesian Factor Retriever". The cost is ~2 GB of models and seconds per hybrid query.

**qmd recommendation:** default to (c). Ship (a) as an optional `refpipe qmd sync` that indexes the **store** (realpath), plus optional per-project overlay collections carrying `consult_for` as context/metadata. Add one SKILL.md line: "if `qmd status` works, use `qmd query` with intent/lex/vec, else rg". Never fork.

Pros of (a): semantic recall; per-path context comes back with each hit; MCP for agents without shell; frontmatter filters; dedupe across projects. Cons: Node≥22 + 220 MB + ~2 GB models; it ignores the symlinked materialization (so you must index the store); duplicate hits if both store and clones are indexed; weak LaTeX tokenization; fast-moving config schema and trust gates for project-local `.qmd`.

---

## 2. xberg (ex-Kreuzberg)

### 2.1 Identity, license, rename, cadence
- Canonical repo: **https://github.com/xberg-io/xberg** (created 2025-01-31, ~9.7k stars). `kreuzberg-dev/kreuzberg` and `Goldziher/kreuzberg` redirect to it (`gh repo view` returns `xberg-io/xberg`). **MIT** (`LICENSE`; brew formula License: MIT). There is an open-core angle: "Xberg Pro/Enterprise" platform on xberg.io. The engine itself is MIT.
- Rename: "xberg 1.0.0 is the first stable release of the engine previously developed as **Kreuzberg**, succeeding Kreuzberg v4.9. The Kreuzberg v4 line continues as LTS at kreuzberg-dev/kreuzberg-lts" (`CHANGELOG-1.0-1.2.md` L814). Packages were renamed `kreuzberg`→`xberg` in every ecosystem, `KREUZBERG_*`→`XBERG_*` env vars, `xberg.{toml,yaml,json}` config discovery, and the bundled pdfium fork and EasyOCR were removed (L816-822). README L115 says the same. Last Kreuzberg: crates.io/PyPI `kreuzberg` 4.10.4. crates.io `xberg` also has a stray `5.0.0-rc.32` from 2026-06-23 (pre-reset numbering).
- Cadence: 88 non-benchmark GitHub releases since `v1.0.0-rc.1` (2026-06-29). Stable: 1.0.0 (2026-07-28) … 1.4.2 (11-19), 1.5.0 (11-23) … **1.5.5 (2026-11-30)**, and 1.6.0 is in progress. That is several patch releases a week, plus breaking renames inside minors (e.g. `OutputFormat::Structured`→`DocTags` "shipped unannounced in 1.1.0", CHANGELOG-1.0-1.2 L290/L400). **Pin exact versions.**
- Core language: Rust (workspace MSRV **1.99**, `Cargo.toml` `rust-version`). `crates/xberg/src` is ~789k lines of `.rs` (≈605k excluding test-named files), `crates/xberg-native-pdf` ~473k. Bindings are generated by `alef` (Python/PyO3, Node/napi, WASM, Go, Java, C#, PHP, Ruby, Elixir, Dart, Kotlin, Swift, Zig, C FFI).

### 2.2 Distribution forms
| Form | Name | Size / deps | Notes |
|---|---|---|---|
| CLI | `brew install xberg-io/tap/xberg` (also Scoop, Docker `ghcr.io/xberg-io/xberg`) | **124 MB** single binary; runtime deps `libheif`, `openssl@3`, `tesseract` | 14 subcommands: extract, batch, detect, formats, version, cache, tree-sitter, doctor, serve (REST), mcp, api, embed, chunk, completions |
| Rust crate | `xberg` on crates.io (1.5.5, 6.4 MB `.crate`, 140 features) | default = `tokio-runtime`,`simd-utf8` only; you must opt into `pdf` (= `pdf-native`: pure-Rust `xberg-native-pdf`+`lopdf`, pulls `html`), `html` (`html-to-markdown-rs` 3.24), `office` (MathML, LaTeX, BibTeX, Typst, org, …), `quality`, `ocr` (`xberg-tesseract`: **builds Tesseract+Leptonica from source via cmake by default**, or `tesseract-dynamic` for system libs), `layout-detection`/`formula-recognition` (ONNX Runtime; models downloaded on first use, e.g. PP-DocLayout-V3 ~131 MB), `pdf-pdfium` (optional, narrower) | `crates/xberg/Cargo.toml` L115-700 (`default` L116, `pdf-native` L141, `office` L166, `html` L202, `ocr` L252, `layout-detection` L475, `formula-recognition` L491, `quality` L653); `crates/xberg-tesseract/Cargo.toml` L40-52 |
| Python | PyPI `xberg` 1.5.5, `cp311-abi3`, Python ≥3.11 | wheels **50 MB** macOS arm64 / 44 MB x86_64 / 83 MB manylinux x86_64 / 56 MB win; **124 MB installed** | async API: `await extract(ExtractInput(kind="uri", uri=...), config=ExtractionConfig(output_format="markdown"))`. Wheels bundle the "common set" of features |
| Others | npm `@xberg-io/xberg` (+wasm), Maven `io.xberg:xberg`, NuGet, Packagist, RubyGems, Hex, pub.dev, SPM, Zig, Go `packages/go` | | README L148-300 |
| MCP | `xberg mcp --transport stdio`, 9 tools (extract, extract_batch, detect_mime_type, …) | | README ~L320 |

### 2.3 Capabilities relevant to papers (tested)
Inputs: `~/src/python/quant/newresearch/references/papers/alphaprobe/` (read-only). Outputs: `/tmp/refpipe-study/xout/`.

**arXiv HTML** (`paper.html` 370 KB, 91 `<math>` lines, 170 `alttext`):
- `xberg extract --content-format markdown`: **0.09-0.13 s**, 38 MB RSS, **146 KB** md (vs 72 KB `alphaxiv.md`; the extra bulk is every citation rendered as a full `https://arxiv.org/html/...#bib.bibN "title"` link). It produces a YAML front matter (title, keywords, base), correct `#`/`##` headings, 29 tables, and authors.
- **Math in markdown is destroyed** (both 1.4.2 and 1.5.5). MathML is flattened to Unicode with invisible operators. For example eq. (2) becomes `|  | Fp∗=arg⁡maxFp∈ℱ⁡𝔼​[Qual​(Fn​e​w)\|parent​(Fn​e​w)=Fp,𝒢] |  | (2) |`, which loses subscripts and superscripts (`F_{new}`→`Fn​e​w`). Cause: the markdown path goes through `html-to-markdown-rs`, which treats `math` like svg/iframe media. The LaTeX converter only runs in the **structure** path (`crates/xberg/src/extraction/html/structure.rs` L542-559, `tag_handlers.rs` L354-369; gated by the `office` feature).
- `--include-structure true -f json` **does** expose LaTeX: `result.formulas[]` has 172 entries (`{"latex":"F_{p}^{*}=\arg\max_{F_{p}\in\mathcal{F}}\mathbb{E}[...]\vskip-5.0pt"}`), and `result.document.nodes` contains 172 `formula` nodes. These are the arXiv alttext, including LaTeXML artifacts like `\vskip-5.0pt`.
- **Workaround validated:** regex-replace each `<math … alttext="X" …>…</math>` with `$X$` (or `$$X$$` when `display="block"`) before extraction. xberg then emits exact LaTeX (`$$F_{p}^{*}=\arg\max_{F_{p}\in\mathcal{F}}\mathbb{E}[\text{Qual}(F_{new})\|\text{parent}(F_{new})=F_{p},\mathcal{G}]\vskip-5.0pt$$`). Remaining warts: equations stay inside LaTeXML equation-table rows (`|  | $$…$$ |  | (2) |`), `|` is escaped to `\|` inside those tables, and `\\` line breaks gain a backslash. It is a ~10-line preprocessor and is language-agnostic.

**PDF** (arXiv 2602.11917v1, 20 pp, 907 KB, Times + CM math fonts):
- 1.4.2 CLI: **0.35 s**, 72 KB md, `--page-markers true` → `<!-- PAGE n -->`, 6 tables, `quality_score 1.0`, `extraction_method "native"`. Math is pandoc-ish and lossy: `F~p~ = arg max E[Qual(F~new~)|parent(F~new~) = F ~p~, G]`.
- 1.5.5 wheel: native **TeX-math rebuild** landed in 1.5.5 (CHANGELOG L123: CMMI/CMSY/CMEX/MSBM glyph geometry → `$…$`/`$$…$$`). 0.25 s. Inline math is now good (`$O_{t}$`, `$(F_{p},F_{c})\in\mathcal{E}$`), but **display equations are truncated**. Eq. (1) came out as `$$\mathcal{A}\subset\mathcal{F}$$` (the `\max` and `\mathcal{J}(\mathcal{A})` are gone), eq. (2) as `$$F_{p}\in\mathcal{F}$$`, and `*` is emitted as `&#42;`. PDF math is therefore still not trustworthy.
- `quality_score` stayed 1.0 with garbled math, so it is **not a math-fidelity signal**. It does go to 0.00 on empty output.

**LaTeX input** (`.tex` is in `xberg formats`): `src/main.tex` produced 2.5 KB (front matter only), because `\input`/`\include` are listed as skipped commands (`crates/xberg/src/extractors/latex/commands.rs` L81). `sections/Methodology.tex` (no `\begin{document}`) gave **empty output, quality 0.00**. Not usable for arXiv multi-file e-prints. Keep raw `src/` and let agents read the LaTeX directly.

Other relevant features: OCR fallback (`--ocr-scanned-pages`, tesseract 5.5.4 found by `xberg doctor`; Paddle/VLM/candle backends optional), layout + TATR/SLANet tables (models download on first use), JATS/`.nxml` input (PubMed Central), `.bib`/`.ris`/`.nbib` input, JSON output with tables/pages/formulas/quality, content-hash result cache (`--no-cache true` to bypass), `batch`.

Published benchmark (vendor-run, xberg.io/open-source, run 2026-10-09, harness `tools/benchmark-harness`): text-layer PDFs (8 docs): Xberg **22 ms median, fidelity 0.987, 43 MB** vs Docling 14.5 s/0.951/1.61 GB, Unstructured 5.1 s/0.984, Tika 1.2 s/0.971, LiteParse 17 ms/0.971. Scanned+OCR (4 docs): Xberg 2.1 s/0.978/359 MB. The test sets are tiny, it is plain-text fidelity only, and the numbers are self-reported, so they say nothing about math.

### 2.4 Rust crate vs Python package vs CLI
Measured Rust build: `/tmp/refpipe-study/xcrate`, `xberg = "=1.5.5"`, `default-features=false`, features `tokio-runtime,pdf,html,office`. **356 unique crates** in the normal dep graph (`cargo tree`). Cold `cargo build --release` (deps already fetched, rustc 1.100, 12-core Apple Silicon) took **1 m 59 s wall / 643 s CPU**. The resulting minimal extract binary is **42.9 MB**, and `target/` is 1.1 GB. It worked: PDF → 73 KB, HTML → 58.6 KB plain text (default output is plain, not markdown). OCR (cmake Tesseract) and ORT layout features were not built; they would add substantially more [INFERENCE].

| Option | Fits | Cost | Risk |
|---|---|---|---|
| **Shell out to CLI** | Both a Rust and a Python refpipe. User already has it (brew). Use `xberg extract --no-config-discovery --no-cache true --content-format markdown --page-markers true -f json` and parse `result.content/quality_score/counts/formulas` | 0 compile cost; 124 MB binary installed separately | flag churn across minors. Gate on `xberg --version` and fail clearly if it is absent |
| **Python package (`xberg` wheel)** | Python refpipe, as an **optional extra** `refpipe[pdf]` | +50 MB wheel / 124 MB installed; abi3 so one wheel per platform | exact pin needed; PyPI keeps only the current minor plus the last patch of older minors (README L155-160; archive index `xberg-io.github.io/python-wheels`) |
| **Rust crate** | Rust refpipe, but only behind a cargo feature | 356 crates; ~2 min cold release build (643 CPU-s); +~40 MB binary; 1.1 GB target dir; MSRV 1.99; OCR needs cmake-built Tesseract or system libs; layout needs ORT | the largest attack surface and build churn. Every xberg bump forces a rebuild of a ~1M-LOC dependency |

Language consequence: xberg does **not** decide Rust vs Python. Its sweet spot for refpipe is non-arXiv PDFs, a minority path. A Python refpipe gets it cheaply as an optional extra. A Rust refpipe should shell out rather than link (or link only behind `--features xberg`). For arXiv, the better layers (LaTeX `src/`, HTML alttext) need no xberg: alttext substitution plus any HTML→md converter (xberg or `html-to-markdown-rs` standalone, MIT) is enough.

**xberg recommendation:**
1. Use xberg only for PDF→md of papers without arXiv HTML/source (and OCR for scans), invoked via the **CLI** (works for both stacks; or the Python extra if refpipe is Python). Store `paper.md` with `<!-- PAGE n -->` markers. Write `SOURCE.md: equation_fidelity: pdf-extracted (lossy; display equations may be truncated)` plus the xberg version. Do not trust `quality_score` for math.
2. For arXiv HTML, run the MathML→`$alttext$` preprocessor first, then convert. Optionally strip the `#bib.bibN` citation links to halve the size. Record `equation_fidelity: exact (arXiv alttext)`.
3. Do not use xberg for LaTeX e-prints; it does not follow `\input` and is empty on fragments.
4. Do not fork, and do not link the crate by default. Pin the exact version and re-test the alphaprobe fixture on upgrades (math handling changes almost weekly).

---

## 3. Bottom line for refpipe
- **qmd:** optional `refpipe qmd sync` adapter that shells out to qmd and indexes the store's realpath, with per-paper context from the TL;DR and per-project `consult_for` as an overlay collection or `qmd.metadata`. Default retrieval stays rg + INDEX.md. No fork.
- **xberg:** optional external converter (CLI, or Python extra) for non-arXiv PDFs and scans. The arXiv path relies on LaTeX src + HTML alttext. No fork; crate linking only behind a feature flag.
- Neither tool tips the Rust-vs-Python decision. Both integrate best as subprocesses.
- Symlink materialization stays compatible with qmd only if qmd indexes the store, not the project dirs. clonefile/hardlink would be indexed but produce duplicate hits.
