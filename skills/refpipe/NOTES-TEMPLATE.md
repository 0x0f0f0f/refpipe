# Notes templates

## Paper: shared NOTES.md

`refpipe add` writes the stub. The fields marked *refpipe* are rewritten from the paper's metadata on every `sync`: leave them exactly as they are, even when they look wrong (fix wrong metadata through `[papers.<slug>.bib]` in `refpipe.toml`). You fill the rest.

```markdown
---
type: paper                                    # refpipe
title: "Relational E-Matching"                 # refpipe
authors: [Zhang, Wang, Willsey, Tatlock]       # refpipe
year: 2022                                     # refpipe
venue: "POPL 2022"                             # refpipe
arxiv: "2108.02290"                            # refpipe
doi: "10.1145/3498696"                         # refpipe
url: "https://arxiv.org/abs/2108.02290"        # refpipe
key: zhang-2022-relational-e-matching
summary: >
  1-3 sentences: problem, method, result. INDEX.md and `refpipe search` show it.
tags: [e-graphs, query-optimization]
written_by: "<harness>/<model>, refpipe skill"
notes_for: v1                                  # the version you read; the stub sets it
---
```

- **key:** `<first-author-surname>-<year>-<short>`, lowercase ASCII, surname spaces and hyphens removed (Sobociński → `sobocinski`, Van der Cruysse → `vandercruysse`). `<short>` reuses the slug words; on a clash with another paper, add a distinguishing word or `-i`/`-ii`.
- **tags:** topic tags, kebab-case; reuse the spellings `refpipe tags` lists.

Body, 100–250 lines, these sections in order:

```markdown
# <Title>

## Cite as
<Surname> et al. (<year>), *<title>* [<key>]

## TL;DR
2-4 sentences: problem, method, result.

## Key contributions

## Method
Enough to re-implement from this section alone. Equations verbatim, copied from `src/*.tex` or the `$...$` in
`paper.md`, with their equation numbers. For diagram-heavy papers, copy the load-bearing TikZ block from `src/`.

## Results
What was measured, on what, with which numbers. Numbers come from the LaTeX tables in `src/`.

## Assumptions & limitations

## Open questions
What is unclear, or what a user of the paper should check empirically.

## References to follow up
Cited works worth reading: author, year, title, id.

## File map
The layers this entry has (from SOURCE.md) and what each is good for; the `src/` entry point.
```

Rules:

- **Verbatim** math: copy, never paraphrase or retype from memory. A PDF-only entry has lossy math in `paper.md`; take equations and tables from `refpipe render <slug> --page N` and say so in the text.
- Anything the paper does not state (your reading, a connection, a judgement) carries `[INFERENCE]`.
- Read the whole paper before writing; a summary of half a paper does not say it is partial.

## Paper: PROJECT.md

```markdown
---
consult_for: >
  One sentence: when to re-read this paper in this project.
tags: [baseline, to-implement]                 # project tags: the paper's role here
---

## When to consult
Concrete situations, each naming real project files (search the project first):
- Changing the walk-forward scorer in `src/eval/walkforward.py`: the DSR correction, eq. 9.
```

## Repo: shared NOTES.md (`references/repos/<name>/NOTES.md`)

Same front matter rules: refpipe owns the metadata fields; you fill `key` (the originating paper's key, e.g. `willsey-2021-egg`, else the repo name), `summary`, `tags`, `written_by`. Body:

```markdown
# <name>

## Cite as
<Authors> (<year>), *<title>* [<key>]; the paper it implements, if any, with its key.

## TL;DR

## Entry points
Paths to start from, one line each on what lives there.

## Key APIs and modules

## Relation to papers
Which functions implement which equations or algorithms, with the paper's key and equation numbers.

## Caveats
Build quirks, deviations from the paper, license limits.
```

## Repo: project notes (`references/repos/<name>.md`)

Same shape as PROJECT.md: `consult_for`, `tags`, then "When to consult" naming real project files.
