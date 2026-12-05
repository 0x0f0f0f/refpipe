# refpipe

One store of papers and repos per machine; each project gets its entries as real files in `references/`, so agents can grep them instead of re-fetching.

- **One store, `~/.refpipe`** (a private git repo): every paper once, with its LaTeX source, arXiv HTML, exact-math Markdown, and shared reading notes. Projects materialize entries with APFS clonefile (or symlink/hardlink/copy), so 100 papers in 5 projects cost one copy.
- **Projects** declare entries in `references/refpipe.toml` (`arxiv:`, `doi:`, `ssrn:`, `url:`, `file:`, `git:` at a pinned SHA). `refpipe sync` fetches what is missing and materializes; `INDEX.md` and `references.bib` are generated and checked in CI.
- **Notes, not noise**: shared `NOTES.md` per paper in the store (what the paper says), tracked `PROJECT.md` per project (why it matters here). Edit a note in a project, `refpipe promote` writes it back; divergence is detected, not silent.
- **Agent-native**: the CLI never calls an LLM. A skill (`skills/refpipe`) teaches Claude/Codex/omp agents the workflow; `.ignore` keeps git-ignored third-party text visible to ripgrep and agent search.

## Install

Python 3.12+, [uv](https://docs.astral.sh/uv/), git; `pdftoppm` (poppler) for `render`.

```sh
uv tool install git+https://github.com/0x0f0f0f/refpipe
```

## Quickstart

```sh
cd your-project
refpipe init                      # manifest, .gitignore block, agent-instructions block
refpipe add 2004.03082 --as egg   # arXiv id, DOI, ssrn:<n>, landing URL, local PDF, owner/repo@ref
refpipe sync                      # fetch into the store, materialize, INDEX.md + references.bib
rg rebuilding references/         # agents read and cite real files
```

`refpipe --help` lists the rest: `status`, `promote`, `outdated`/`upgrade`, `diff`, `audit`, `doctor`, `attach`, `render`, `search`, `tags`, `rm`, `gc`. Every command takes `--json`.

## Docs

- `SPEC.md` — design, decisions and the evidence behind them (`docs/prior-art/`).
- `AGENTS.md` — module layout and rules for contributors.
- `skills/refpipe/SKILL.md` — the agent skill (also listed in `.claude-plugin/marketplace.json`).

## Development

```sh
uv run pytest tests -q    # offline; HTTP is monkeypatched
```

Milestones M1–M3 are done and in use across five research repos. M4: 0.1 on PyPI.

## License

MIT — see `LICENSE`.
