# refpipe

Design and decisions: `SPEC.md`. Evidence behind them: `docs/prior-art/`.

## Layout

```
src/refpipe/
  ids.py        inputs -> canonical Ref (arxiv, doi, ssrn, url, file, git)
  net.py        HTTP lanes: per-host spacing, per-user cross-process lock, Retry-After
  store.py      ~/.refpipe: config, layout, atomic writes, private git, locks
  fetch.py      arXiv layers (atom, OAI arXivRaw, e-print, HTML, md, pdf, alphaXiv), published version, owner PDFs, meta.toml
  published.py  doi:/ssrn: (doiRA -> Crossref/DataCite), url: (citation_* landing meta), title search, meta suggest
  repos.py      git entries at an exact SHA: ls-remote, shallow/sparse checkout, SPDX license, repo meta
  convert.py    xberg: arXiv HTML -> Markdown with exact $alttext$ math; PDF -> Markdown with page markers
  notes.py      NOTES.md / PROJECT.md front matter; refpipe owns the metadata fields
  index.py      INDEX.md tables and the BibTeX emitter (fail loud)
  project.py    manifest references/refpipe.toml, materialization (clone/symlink/hardlink/copy), ledger, hook
  maint.py      status, promote, audit, doctor, outdated, upgrade, diff, attach, gc, render
  search.py     store-wide search, similar titles, tags and tag audit
  bibimport.py  BibTeX parsing for `add --from-bib`
  cli.py        click commands (thin: every command calls the modules above)
skills/refpipe/ the agent skill (SKILL.md, NOTES-TEMPLATE.md); .claude-plugin/ lists it
```

## Commands

- Tests: `uv run pytest tests -q` (offline; HTTP is monkeypatched, git runs against local repos).
- Live check: `REFPIPE_HOME=/tmp/x uv run refpipe add 2004.03082 --as egg` inside a scratch dir after `refpipe init`.

## Rules

- Every request goes through `net.get` and its lane; arXiv allows one request every 3 s per user.
- The CLI never calls an LLM; notes are agent work.
- xberg is pinned exactly (`convert.XBERG_VERSION`); re-run the alttext gate on upgrade.
