# refpipe

Design and decisions: `SPEC.md`. Evidence behind them: `docs/prior-art/`.

## Layout

```
src/refpipe/
  ids.py       inputs -> canonical Ref (arxiv:<id>v<n>, file:sha256:<hex>)
  net.py       HTTP lanes: per-host spacing, cross-process lock, Retry-After
  store.py     ~/.refpipe: config, layout, atomic writes, private git, locks
  fetch.py     arXiv layers (atom, OAI arXivRaw, e-print, HTML, md, pdf, alphaXiv), owner PDFs, meta.toml
  convert.py   xberg: arXiv HTML -> Markdown with exact $alttext$ math; PDF -> Markdown with page markers
  notes.py     NOTES.md / PROJECT.md front matter; refpipe owns the metadata fields
  index.py     INDEX.md tables and the BibTeX emitter (fail loud)
  project.py   manifest references/refpipe.toml, materialization (clone/symlink/hardlink/copy), ledger
  cli.py       click commands
```

## Commands

- Tests: `uv run pytest tests -q` (offline; HTTP is monkeypatched).
- Live check: `REFPIPE_HOME=/tmp/x uv run refpipe add 2004.03082 --as egg` inside a scratch dir after `refpipe init`.

## Rules

- Every request goes through `net.get` and its lane; arXiv allows one request every 3 s per user.
- The CLI never calls an LLM; notes are agent work.
- xberg is pinned exactly (`convert.XBERG_VERSION`); re-run the alttext gate on upgrade.
