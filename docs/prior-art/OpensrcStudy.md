# opensrc (vercel-labs) — deep study for refpipe's repo half

Studied commit: `b51de60867e806da1839b33dd29c29424f12521b` (HEAD of `main`, 2026-09-16, "Add Labs status badges to README (#70)"), clone at `/tmp/refpipe-study/opensrc`.
Released version at that commit: 0.7.3 (npm + GitHub release 2026-06-23). All paths below are relative to `packages/opensrc/cli/` unless noted.
Empirical runs: built `cargo build --release` locally (rustc 1.100, 30 s); `cargo test` → 113 passed; ran the binary against an isolated `OPENSRC_HOME=/tmp/refpipe-study/oshome`.

---

## 1. Architecture

### Repo layout
Turborepo/pnpm monorepo: `packages/opensrc/` (Rust CLI + npm shim), `apps/docs/` (Next.js docs site opensrc.sh, with an "Ask AI" chat route), `skills/opensrc/SKILL.md`, root `AGENTS.md` (contains the agent snippet between `<!-- opensrc:start -->`/`<!-- opensrc:end -->`).

### Rust crate (`cli/`, single binary crate, **no `lib.rs`**)

| Module | LOC | Role |
|---|---:|---|
| `src/main.rs` | 124 | clap derive CLI: `fetch`, `path`, `list [--json]`, `remove|rm`, `clean [--packages|--repos|--npm|--pypi|--crates]` |
| `src/commands/fetch.rs` | 67 | loop specs → `ensure_cached`, prints summary |
| `src/commands/path.rs` | 11 | loop specs → `ensure_cached`, print abs path to stdout (progress → stderr) |
| `src/commands/list.rs` | 104 | pretty/JSON dump of `sources.json` |
| `src/commands/remove.rs` | 123 | remove package (refcounted on shared repo dir) or whole repo |
| `src/commands/clean.rs` | 121 | bulk removal by class/registry |
| `src/core/fetcher.rs` | 198 | orchestration: cache check → resolve → clone → index upsert |
| `src/core/git.rs` | 257 | `git` CLI subprocess: shallow clone at tag/ref, delete `.git` |
| `src/core/cache.rs` | 362 | `~/.opensrc` layout, `sources.json` (serde), atomic write, removal, empty-dir GC (6 tests) |
| `src/core/registries/mod.rs` | 440 | registry prefix detection, host allow-list, URL normalize, HTTP client, token injection (18 tests) |
| `src/core/registries/repo.rs` | 420 | `owner/repo[@ref|#ref]`, `github:`/`gitlab:`/`bitbucket:`, URLs; default-branch lookup via host REST API (8 tests) |
| `src/core/registries/npm.rs` | 206 | registry.npmjs.org packument → `repository.url` + `repository.directory` |
| `src/core/registries/pypi.rs` | 163 | pypi.org JSON API → `project_urls` / `home_page` |
| `src/core/registries/crates.rs` | 154 | crates.io API → `repository` / `homepage` |
| `src/core/version.rs` | 1423 (~570 code, ~850 tests; 70 tests) | npm installed-version detection: node_modules > package-lock > pnpm-lock (with transitive BFS) > yarn v1/berry > package.json |
| `src/core/error.rs` | 46 | `thiserror` enum |
| **Rust total** | **≈4,025** | (incl. ~1,100 lines of tests) |
| `bin/opensrc.js` | 94 | npm shim: picks `opensrc-<os>-<arch>[-musl]` and spawns it |
| `scripts/postinstall.js` | 260 | downloads binary from GH release if missing, verifies `CHECKSUMS.txt` sha256, replaces npm's JS symlink with direct link to native binary |

### Dependencies (`cli/Cargo.toml`)
`clap 4 (derive)`, `reqwest 0.12` **blocking** + `rustls-tls-webpki-roots` + json (pulls hyper/tokio 1.51 internally; no async in app code), `serde`/`serde_json`, `dirs 5`, `chrono`, `regex`, `url`, `thiserror 2`, `urlencoding`. 194 crates in `Cargo.lock`.
- **Git: shells out to the `git` CLI** (`std::process::Command`, `src/core/git.rs:25-31`). No gix/git2.
- **No async runtime** in app code; strictly sequential, one spec at a time.
- **MSRV: not declared** (no `rust-version`). Uses `std::sync::LazyLock` → needs Rust ≥ 1.80 `[INFERENCE from std API stabilization]`. CI uses `dtolnay/rust-toolchain@stable`.
- TLS: webpki roots baked in → fails behind TLS-intercepting proxies (issue #71; PR #72 to trust OS store, unmerged).
- Release profile: `lto=true, codegen-units=1, strip=true`.

### License
Apache-2.0 (`LICENSE`, "Copyright 2025 Vercel Inc."). **No `NOTICE` file**; no per-file license headers.

### Tests / CI
- `.github/workflows/ci.yml`: version-sync check (package.json ↔ Cargo.toml), `cargo fmt --check`, `clippy -D warnings`, `cargo test`, docs build + type-check. Ubuntu only.
- Tests are pure unit tests (parsers, URL handling, lockfile fixtures in `cli/tests/fixtures/`). **No tests for `git.rs` or `fetcher.rs`**, no network/integration tests.

### Distribution
- **npm only**: `npm install -g opensrc` (needs Node ≥ 24 per `package.json` engines). npm tarball bundles all 7 platform binaries (unpacked size 32.2 MB); postinstall downloads from GH release if absent.
- GitHub Releases: 7 binaries (linux gnu/musl x64/arm64, darwin x64/arm64, win x64) + `CHECKSUMS.txt`. Sizes (v0.7.3): darwin-arm64 4.18 MB, linux-x64 5.07 MB. Local macOS arm64 build: 4,181,072 bytes.
- **Not on crates.io** (`crate 'opensrc' does not exist`), no Homebrew. `cargo install --git … --path packages/opensrc/cli` works in principle `[INFERENCE: not run]`.
- Release workflow (`.github/workflows/release.yml`): on push to main, if package.json version ≠ npm version → zigbuild cross-compile → `npm publish --provenance` → GH release.

---

## 2. Fetch pipeline trace (`opensrc path <spec>` ≡ `opensrc fetch <spec>` minus printing)

`commands/path.rs:4-10` → `core/fetcher.rs:192-198 ensure_cached(spec, cwd, verbose)`.

### 2.1 Spec classification
- `registries/mod.rs:236-251 detect_input_type`: registry prefix (`npm: pypi: pip: python: crates: cargo: rust:`, table at `mod.rs:59-67`) ⇒ package; else `repo.rs:121-159 is_repo_spec` ⇒ repo; else package (npm default).
- `is_repo_spec`: `github:|gitlab:|bitbucket:` prefix, `https?://(github.com|gitlab.com|bitbucket.org)/`, `<host>/…`, or bare `owner/repo[@ref|#ref]` matching `^[a-zA-Z0-9][a-zA-Z0-9-]*$` / `^[a-zA-Z0-9._-]+$`. `@scope/pkg` is npm.
- `repo.rs:33-119 parse_repo_spec` → `RepoSpec{host, owner, repo, git_ref}`. Ref from `@ref` or `#ref`; from URL `/tree/<ref>` or `/blob/<ref>` (first path segment only, so `tree/feature/x` → ref `feature`; the trailing subpath is dropped).
- Packages: `npm.rs:34-54` (`@scope/name@ver`, `name@ver`), `pypi.rs:27-43` (`name==ver` or `name@ver`), `crates.rs:29-39` (`name@ver`).

### 2.2 Package path (`fetcher.rs:31-123 ensure_package_cached`)
1. **Cache check only if a version is known** (`fetcher.rs:37-50`): looks up `sources.json` entry by `(name, registry)` and compares version string. No version ⇒ no cache short-circuit ⇒ always network.
2. **npm lockfile detection** (`fetcher.rs:52-69` → `version.rs:94-100`): node_modules/<pkg>/package.json → package-lock.json (v7 `packages["node_modules/x"]`, v6 `dependencies`) → pnpm-lock.yaml (hand-rolled indentation parser, importers + snapshots BFS for transitive, `version.rs:253-476`) → yarn.lock v1/berry (`version.rs:478-567`) → package.json range with `^~>=<` stripped (best-guess). Only reads `<cwd>/…`, no upward walk. **npm only**; PyPI/crates use explicit or latest (no uv.lock / Cargo.lock support).
3. **Registry lookup** (`registries/mod.rs:104-110`):
   - npm `npm.rs:110-161`: `GET https://registry.npmjs.org/<urlencoded name>` (full packument). Version = explicit or `dist-tags.latest`; must exist in `versions`. Repo URL = per-version `repository` else top-level (`npm.rs:86-108`), normalizing `git+`, `git://`, `ssh://git@`, `github:` shorthand; keeps `repository.directory` (monorepo subpath). String-shorthand `repository` field unsupported (PR #62 open).
   - PyPI `pypi.rs:116-137`: `GET https://pypi.org/pypi/<name>[/<ver>]/json`; repo URL from `project_urls` keys `Source, Source Code, Repository, GitHub, Code, Homepage` then `home_page` then any project_url, filtered to github/gitlab/bitbucket exact hosts (`pypi.rs:75-114`, `mod.rs:116-137`).
   - crates `crates.rs:107-135`: `GET https://crates.io/api/v1/crates/<name>` (+ `/<ver>` to verify); `repository` else `homepage`. No subdirectory for workspace crates.
4. **Clone** (`git.rs:155-213 fetch_source`): target `~/.opensrc/repos/<host>/<owner>/<repo>/<version>` (version **without** `v`; docs page claims `v3.24.1`, code uses bare `3.24.1`). If dir exists → return immediately (no integrity check). Else `git.rs:37-93 clone_at_tag`: try `git clone --depth 1 --branch v<ver> --single-branch`, then `--branch <ver>`; **on failure silently clones the default branch** and returns a warning string, but still stores it under `<version>/`. Tag heuristic is only `v{ver}` / `{ver}` — monorepo tags like `@ai-sdk/openai@4.0.130` or `pkg-v1.2.3` never match (verified: `vercel/ai` has only `refs/tags/@ai-sdk/openai@4.0.130`; opensrc stored default-branch HEAD under `4.0.130/`, coincidentally correct only because it was latest). `ResolvedPackage.git_tag` is computed but only used for log text (`fetcher.rs:82`).
5. **`.git` deleted** (`git.rs:148-153`) ⇒ the resolved commit SHA is never recorded and cannot be recovered.
6. Path returned = `repos/<host>/<owner>/<repo>/<ver>[/<repository.directory>]`.
7. **Index upsert** (`fetcher.rs:97-113`): replaces the entry with the same `(name, registry)` ⇒ only one version per package in the index (issue #48 / PR #49 open).

### 2.3 Repo path (`fetcher.rs:125-188 ensure_repo_cached`)
1. Cache check only if `@ref` given and index entry for `host/owner/repo` has `version == ref` (`fetcher.rs:131-144`).
2. `repo.rs:181-192 resolve_repo` → **always calls the host REST API** (`api.github.com/repos/o/r`, GitLab v4, Bitbucket 2.0) to read `default_branch`, **even when a ref is supplied** (`repo.rs:194-237`). Unsupported hosts skip the API and default to `main`. Any GitHub 403 is reported as "rate limit exceeded" (`repo.rs:219-221`). Verified: unauthenticated runs hit `GitHub API rate limit exceeded` immediately on this machine; worked with `GITHUB_TOKEN`.
3. `git.rs:95-146 clone_at_ref`: `git clone --depth 1 --branch <ref> --single-branch`; on failure **falls back to default branch** and stores it under `<ref>/`.
4. `.git` deleted; index upsert keyed by `name` only (`fetcher.rs:173`) ⇒ one ref per repo in the index; other ref dirs remain on disk but become invisible to `list`.

### 2.4 Arbitrary commit SHA pinning — **NOT supported (silently wrong)**
`git clone --branch` accepts only branch/tag names. Verified:
```
$ opensrc fetch vercel-labs/opensrc@9d90efd5ab563b67c526252f8f90d62626f0445f
  ⚠ Could not find ref "9d90efd5…", cloned default branch instead
  ✓ Fetched github.com/vercel-labs/opensrc@9d90efd5… (…/opensrc/9d90efd5ab563b67c526252f8f90d62626f0445f)
```
The directory named after the SHA contains HEAD (`b51de60`) content (README has the Labs badge added only in `b51de60`). Exit code 0. Same for short SHA `11c361a`. SKILL.md nevertheless says "use `@ref` or `#ref` to pin a branch, tag, or commit". Fix would be `git init; git fetch --depth 1 origin <sha>; git checkout FETCH_HEAD` (works on GitHub — verified manually; it is exactly what `ehypergraph-experiments/scripts/fetch_references.py:63-74` already does).

### 2.5 Auth
`GITHUB_TOKEN`/`GITLAB_TOKEN`/`BITBUCKET_TOKEN` env; token injected into the HTTPS clone URL as basic auth (`mod.rs:175-234`) after exact-host check (fix #66, 0.7.3). Token thereby appears in the `git` process argv `[INFERENCE: visible to ps on multi-user hosts]`.

### 2.6 Concurrency / locking
None. No file lock on `~/.opensrc`, no lock per target dir.
- `sources.json` write is atomic (temp + rename, `cache.rs:124-154`) but read-modify-write is unlocked ⇒ lost updates between concurrent processes; the temp file name is fixed (`.sources.json.tmp`) so two writers can clobber each other's temp.
- Clone goes straight into the final dir; no `.partial`. Concurrent clones of the same target: second `git clone` fails on non-empty dir, then `clone_at_tag` runs `fs::remove_dir_all(target)` (`git.rs:61`) — can delete the first process's in-progress checkout `[INFERENCE from code; not reproduced]`.
- A crash mid-clone leaves a dir that later counts as "cached" (`git.rs:165` only checks `exists()`).
- Corrupt `sources.json` → backed up to `sources.json.bak` and treated as empty (`cache.rs:92-114`).

### 2.7 Cleanup / GC
Only explicit: `remove` (refcounts packages sharing a repo base path, `cache.rs:177-210`; `remove owner/repo` deletes **all** refs, `cache.rs:212-230`), `clean` with filters, empty-dir pruning (`cache.rs:232-267`). No size/age-based GC, no `update`/refresh (PR #10 open). Mutable refs (`main`, default branch) are frozen at first fetch forever.

### 2.8 Offline behaviour (verified with `HTTPS_PROXY=http://127.0.0.1:9`)
- `path pypi:hypernetx@2.4.3` (exact version in index) → works offline.
- `path pypi:hypernetx` (no version) → fails (PyPI request).
- `path vercel-labs/opensrc@v0.7.0` → **fails offline** even though `v0.7.0/` is on disk, because the index entry for that repo had been overwritten by a later ref and `resolve_repo` always calls the GitHub API.

### 2.9 Monorepo subpaths
npm only, via `repository.directory` appended to the returned path (whole repo still cloned: `vercel/ai` = 122 MB for `@ai-sdk/openai`). No sparse checkout. Repo specs: no subpath (issue #27 open).

### 2.10 Agent instructions
- `skills/opensrc/SKILL.md` (frontmatter `allowed-tools: Bash(opensrc:*)`): core pattern `rg "x" $(opensrc path zod)`, `cat $(opensrc path zod)/src/types.ts`; when to fetch (internal behaviour, debugging, edge cases) vs not (API questions answerable by types/docs).
- AGENTS.md snippet (root `AGENTS.md`, between markers): "Source code for dependencies is cached at `~/.opensrc/`… See `~/.opensrc/sources.json` for the list…", plus `opensrc fetch` / `opensrc path` usage. The 0.7.0 rewrite dropped the earlier per-project `opensrc/` folder + automatic AGENTS.md/.gitignore/tsconfig editing; issue #45 / PR #73 (open) ask for a project-local `--local` cache again. Prompt-injection concern raised in issue #59 (no mitigation).

---

## 3. Cache layout and `sources.json` schema

```
$OPENSRC_HOME (default ~/.opensrc)
├── sources.json
├── .sources.json.tmp          (transient)
├── sources.json.bak           (only after corruption)
└── repos/<host>/<owner>/<repo>/<version-or-ref>/   # .git removed
```
Rust types `cache.rs:19-46`:
```jsonc
{
  "updatedAt": "RFC3339",              // optional
  "packages": [                        // optional; omitted when empty
    { "name": "hypernetx", "version": "2.4.3", "registry": "npm|pypi|crates",
      "path": "repos/github.com/pnnl/HyperNetX/2.4.3[/subdir]",   // relative to OPENSRC_HOME
      "fetchedAt": "RFC3339" }
  ],
  "repos": [
    { "name": "github.com/vercel-labs/opensrc", "version": "11c361a",
      "path": "repos/github.com/vercel-labs/opensrc/11c361a", "fetchedAt": "RFC3339" }
  ]
}
```
Absent: commit SHA, repo URL, requested-vs-resolved ref, fallback flag, license, size, checksum. Uniqueness: `(name, registry)` for packages, `name` for repos. File deleted entirely when both lists empty.

---

## 4. Project health (as of 2026-12-05)

| Metric | Value |
|---|---|
| Repo created | 2026-01-06 |
| Commits on main | 60 |
| Contributors | 2 (Chris Tate/ctate 59 commits, Railly 1) — effectively single-maintainer |
| Last code commit | 2026-06-23 (`9d90efd` host-validation fix); last commit at all 2026-09-16 (README badge) |
| Releases | 18 npm versions; tags v0.1.0…v0.7.3; Rust rewrite = 0.7.0 (2026-04-09); latest 0.7.3 (2026-06-23) |
| Stars / forks | 3,044 / 202 |
| Open issues / PRs | 10 open issues, 13 open PRs (oldest PR #2 from 2026-01-08; community PRs for Go, NuGet, RubyGems, bun.lock, multi-version, local cache, OS cert store, path sanitising all unmerged) |
| npm downloads | 91,123 last month; 25,339 last week |
| Status | README badge "Vercel Labs — EXPERIMENT" (added in HEAD commit) |

Signals: high adoption, but ~5½ months with no code merged and a growing queue of unreviewed community PRs; one TS→Rust rewrite already broke the per-project layout and CLI surface.

---

## 5. Assessment for refpipe's repo half

refpipe needs: store id `gh:<owner>/<repo>@<sha>`; exact SHA pin; SPDX license captured at that commit; materialize into `<project>/references/repos/<name>` (clonefile/hardlink/symlink); deterministic, offline-friendly, concurrency-safe.

What opensrc gives vs needs:

| Requirement | opensrc 0.7.3 |
|---|---|
| Pin arbitrary commit SHA | **No** — silently clones default branch into a dir named after the SHA (verified) |
| Record resolved SHA | **No** — `.git` deleted, SHA never captured |
| License / SPDX | **No** — not looked up, not stored |
| Multiple pins of same repo | On disk yes; index keeps only last one |
| Offline repeat access | Only for exact-version packages; repos always hit host API |
| Concurrency safety | No locking; partial clones look cached |
| Registry → repo URL resolution (npm/PyPI/crates) | Yes (useful, but not core to refpipe's paper-centric repos) |
| Project-local materialization | No (global cache only; `--local` PR unmerged) |
| Library API | No (`main.rs` only, `mod core` private, not on crates.io) |

### (a) Shell out to the `opensrc` binary
- Pros: zero code; registry resolution (`pypi:hypernetx` → `github.com/pnnl/HyperNetX`) for free; `path` subshell idiom is agent-friendly.
- Cons (blocking): cannot honour `gh:…@<sha>` correctly — returns exit 0 with wrong content; no SHA or license output to record; installs via npm + Node ≥ 24; second store (`~/.opensrc`) to reconcile with refpipe's store; GitHub API call on every repo fetch (rate limited without token); output format unversioned/human (only `list --json` is structured). Experiment-status and possible future layout changes (already happened once at 0.7.0).
- Verdict: **reject** for the repo store. At most an optional "resolve package name → repo URL" helper, and even that is ~150 lines to reimplement.

### (b) Use as a Rust library crate
- **Not possible as-is**: binary-only crate (no `[lib]`, no `lib.rs`; `src/main.rs:2 mod core;` private), not published to crates.io. Would require a git dependency on a fork with a `lib.rs` added — i.e. this collapses into (c).

### (c) Copy specific modules (only if refpipe is Rust)
Worth copying (Apache-2.0, total ≈ 1,000 non-test LOC):
| Piece | Location | LOC | Use in refpipe |
|---|---|---:|---|
| Repo-spec parser | `src/core/registries/repo.rs:33-159` (`parse_repo_spec`, `is_repo_spec`) | ~125 | parse `owner/repo@ref`, `github:`, URLs incl. `/tree/<ref>` |
| Host allow-list + URL normalize | `src/core/registries/mod.rs:112-149` | ~40 | exact-host check (#66 fix), strip `.git`/`/tree/`/`/blob/` |
| Token-in-clone-URL | `src/core/registries/mod.rs:160-234` | ~75 | private repos (prefer `GIT_ASKPASS`/credential helper to avoid argv token exposure) |
| HTTPS/SSH URL → host/owner/repo | `src/core/cache.rs:10-13,62-78` | ~20 | store path derivation |
| Atomic JSON index write + corrupt-backup | `src/core/cache.rs:92-154` | ~60 | pattern only; needs a lock and unique tmp name |
| npm/PyPI/crates → repo URL | `npm.rs:86-161`, `pypi.rs:75-137`, `crates.rs:93-135` | ~170 | optional "cite a package" feature |
| npm lockfile version detection | `src/core/version.rs:1-567` | ~570 | **not relevant** to refpipe |
Must **not** copy: `src/core/git.rs` (wrong for SHAs, deletes `.git`, no partial-dir), `src/core/fetcher.rs` (index semantics), `src/commands/*` (opensrc UX).
Apache-2.0 obligations when copying: ship a copy of the Apache-2.0 license text; keep Vercel's copyright attribution ("Copyright 2025 Vercel Inc.") for the copied files; add prominent "modified" notices in changed files (§4(b)); no NOTICE file exists, so nothing extra to propagate (§4(d)). Compatible with an MIT or Apache-2.0 refpipe; if refpipe is MIT, the copied files stay Apache-2.0-licensed (mixed-license repo, list them in a THIRD_PARTY file). Includes patent grant/termination clause. If refpipe is Python, nothing is copyable verbatim; translations of ~150-line parsers are a re-expression, still attribute as a courtesy `[INFERENCE: legal nuance, not advice]`.

### (d) Reimplement (recommended)
Core of refpipe's repo half is small and the local baseline already beats opensrc on the key property:
`~/src/python/ehypergraph-experiments/scripts/fetch_references.py:47-74` (28 lines) does SHA-exact fetch (`git init` → `fetch --depth 1 origin <sha>` → `checkout --detach FETCH_HEAD`) into a `.partial` dir then `rename` — atomic and correct, which opensrc is not.
Spec for refpipe (each item addresses an opensrc gap):
1. Store path `store/repos/<host>/<owner>/<repo>/<sha40>/`; resolve `@tag|@branch` → SHA with `git ls-remote` (no REST API, no rate limit) and record both `requested_ref` and `sha`.
2. Fetch by SHA into `<sha>.partial-<pid>`, verify `git rev-parse HEAD == sha`, rename; per-target `flock` (or `fcntl`) + store-wide lock for the index. Fail hard if the SHA cannot be fetched — never fall back.
3. Keep or tar the `.git` minimal metadata, or at least write `ORIGIN.toml` (url, sha, requested ref, fetched_at, tree hash) — permalinks need the SHA.
4. License: read `LICENSE*`/`COPYING*` at the pinned tree and classify to SPDX (GitHub `GET /repos/{o}/{r}/license?ref=<sha>` gives `license.spdx_id`; or offline `askalono`/`licensee`-style matching); record `NOASSERTION` when absent (matches existing `repos.toml` convention).
5. Immutable entries ⇒ cache hits need no network; mutable refs only re-resolved on explicit `refpipe update`.
6. Materialize into `references/repos/<name>` via `cp -c` clonefile / hardlink / symlink per project policy (opensrc offers no project-side view at all).
7. Optional: sparse checkout (`git sparse-checkout set <subdir>`) for monorepo subpaths (opensrc clones whole 122 MB `vercel/ai` for one package).
Estimated size: ~300-500 LOC in either Python or Rust `[INFERENCE]`.

### Stability / risk summary
- "Vercel Labs EXPERIMENT" label; single active maintainer; code idle since 2026-06; 13 unmerged PRs. Already rewrote CLI + storage layout once (0.6 → 0.7: per-project `opensrc/` → global `~/.opensrc/`). No stability promise on CLI output or cache format.
- Correctness bugs relevant to pinning: silent default-branch fallback for both package tags and repo refs (`git.rs:66-92`, `git.rs:118-145`), index collapses versions (`fetcher.rs:105-107,173`), no locking.

**Recommendation:** do not depend on opensrc (neither binary nor crate). Reimplement the repo half (option d), borrowing ideas — spec grammar (`owner/repo@ref`, `github:` prefix, URL `/tree/<ref>`), exact-host token injection, `$(tool path X)` agent idiom, the `AGENTS.md` marker-block convention — and, only if refpipe is Rust, copy `repo.rs:33-159` + `mod.rs:112-149` with Apache-2.0 attribution. Treat opensrc as a complementary tool agents may already have for *dependency* source (npm/PyPI/crates by version), not as refpipe's store for pinned research repos.
