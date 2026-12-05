# References-for-agents: market, willingness to pay, licensing

All pages were checked on 2026-12-05 unless a different date is given. Repo stats come from the GitHub API, npm stats from api.npmjs.org (last month = 2026-11-05..2026-12-04), and install counts from skills.sh. Anything I could not open at the primary source is marked `[unverified]`. Anything that is my own reasoning is marked `[INFERENCE]`. None of this is legal advice.

## 1. Pricing / adoption table (hosted + OSS)

Legend for "Out": **FS** = files on local disk; **MCP** = MCP tool responses; **API**; **Vec** = vector/semantic search on their side. "LaTeX" = whether they say they ingest LaTeX source. "Dedup" = a shared cache or index used by many users/repos.

| # | Product | OSS / hosted | Ingests | Out | LaTeX | Dedup / shared cache | Pricing (checked 2026-12-05) | Adoption signal (date) | Last activity | Overlap with user |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Upstash **Context7** — [plans](https://context7.com/plans), [repo](https://github.com/upstash/context7) | Hosted service. Repo is MIT (MCP/CLI/SDK); the self-hosted backend is Enterprise-only | Library docs and code from public/private repos | MCP + API + `ctx7` CLI + skills | No (code docs) | Yes: one global pre-parsed library index | Free 1,000 calls/mo. Pro $10/seat/mo (2,000 calls/seat, then $5/1k). Private repo parsing $5/1M tokens. Enterprise from $30 down to $2.50/user/mo | 65.9k★. `@upstash/context7-mcp` 5.30M npm dl/mo. `ctx7` CLI 234k dl/mo (Dec 2026) | push 2026-12-04 | **Med.** Same "context for agents" job and a global shared index, but for code docs, not papers, and delivered through tool calls rather than files |
| 2 | **Nia** (Nozomio) — [pricing.md](https://www.trynia.ai/pricing.md), [repo](https://github.com/nozomio-labs/nia) | Hosted. Repo is MIT (client) | Repos, docs, **PDFs & research papers**, HF datasets, Slack, Drive, local folders | MCP + API, semantic search, plus "doc grep / read source" | Not advertised | Yes: 150M+ pre-indexed packages | Free (50 queries/mo). Builder $15/mo. Team $50/seat. Business $99/seat. Document pages $0.50→$0.25 per page | Homepage says YC-backed, "raised $6.2m" `[unverified: search snippet of trynia.ai]`. Repo 73★ | repo push 2026-04-06 | **High.** Indexes papers and repos for coding agents. Difference: hosted vector search, no LaTeX, no on-disk files |
| 3 | **Ref.tools** — [pricing docs](https://docs.ref.tools/usage/pricing), [repo](https://github.com/ref-tools/ref-tools-mcp) | Hosted. MCP client is MIT | Public docs, private GitHub repos, PDFs | MCP (iterative search + read) | No | Yes: shared public docs index | Free 200 one-time credits. Pro $50/mo (6k credits). Max $200/mo (30k). PAYG $10/1k. Legacy $9 and $19 Basic plans still running | 1,189★. `ref-tools-mcp` 6.1k npm dl/mo | push 2026-12-03 | **Med.** Its "search then read" design is close to grep+read, but it targets docs, not papers |
| 4 | **Greptile** — [pricing](https://www.greptile.com/pricing), [Series A](http://greptile.com/blog/series-a) | Hosted (self-host on Enterprise) | Code repos | Code review + "Knowledge Base MCP" | n/a | Org-level index | Starter free (50 credits). Pro $1/credit (review = 1–10 credits). Free for OSS | $25M Series A (2025-09-23, company blog) | active | **Low.** Code review, not references |
| 5 | **Amp** (spun out of Sourcegraph) — [pricing](https://ampcode.com/pricing), [spin-out](https://ampcode.com/news/amp-frontier-corporation) | Hosted agent | Your repos | The agent itself | n/a | n/a | Hobby free (BYOK/subscriptions). Individual "Megawatt" $20/mo incl. $20 credits. Enterprise custom | Spun out as an independent company 2025-12-02. "$100M+ agent company" is an AI Engineer talk title, [link](https://ai.engineer/talks/Xyb1Bn_L2U4-21-people-built-100m-agent-company) `[unverified figure]` | active | **Low.** A consumer of references, not a provider |
| 6 | **Mintlify** — [pricing](https://www.mintlify.com/pricing), [Series B](https://www.mintlify.com/blog/series-b) | Hosted docs platform | Publishers' own docs | Site + llms.txt + MCP server (free on every plan) | n/a | n/a (per publisher) | Free (5 editors, MCP included). Pro $450/mo annual or $540 monthly. Enterprise custom | 20,000+ companies. $45M Series B, Apr 2026, $500M valuation ([Gunderson](https://www.gunder.com/en/news-insights/client-news/mintlify-raises-dollar45-million-series-b-at-500-million-usd-valuation)) | active | **Low.** Supply side. llms.txt/MCP for docs is now a free commodity |
| 7 | **alphaXiv** — [MCP docs](https://www.alphaxiv.org/docs/mcp), [ToS](https://www.alphaxiv.org/terms), [seed PR](https://www.prnewswire.com/news-releases/alphaxiv-raises-7m-seed-round-to-bridge-the-ai-research-to-practice-divide-302619615.html) | Hosted | arXiv papers (plus PDFs/web pages) and their GitHub code | MCP (26 tools), e.g. `get_paper_content` returns an AI report or the full extracted text | Renders LaTeX in the Assistant ([X post](https://x.com/askalphaxiv/status/2066593448581554364)). It does **not** serve source | Yes: one global corpus | Free with an "assistant quota". `read_files_from_github_repository` capped at 150 calls/hr. No public pricing page (alphaxiv.org/pricing → 404). The ToS mentions "Paid Service" | $7M seed (2025-11-19) | active | **High.** The closest free hosted substitute for papers/ + repos/. But: tool calls, AI-rewritten reports, and the ToS forbids scraping |
| 8 | **Elicit** — [pricing](https://elicit.com/pricing), [Series A](https://blog.elicit.com/series-a) | Hosted | 138M papers + uploads | Web app + API (Pro+) | No | Global corpus | Basic free. Pro $49/user/mo (annual, $588/yr). Scale $229/user/mo. Enterprise custom | $22M Series A (2025-02-26) | page published 2026-12-03 | **Low–med.** Lit review for humans. Only the API overlaps |
| 9 | **Consensus** — [plans in docs](https://docs.consensus.app/get-started/what-is-consensus), [pricing](https://consensus.app/pricing/) | Hosted | 400M+ scholarly articles | Web + API + MCP (one shared usage pool) | No | Global | Free (limited). Pro $20/mo or $144/yr. Deep $65/mo or $540/yr. Teams: 500 API/MCP calls per user/mo | "5 million researchers, students, clinicians" (own pricing page) | active | **Low–med.** Answers questions; does not build a local corpus |
| 10 | **Undermind** — [site/pricing](https://www.undermind.ai/#pricing) | Hosted | Literature full texts + figures. Open-access PDFs fetched, "you upload the rest" | Web + MCP connectors (Claude/ChatGPT) | No | Per-user library | Free. Pro $16/mo (annual). Team $15/person/mo (annual). Enterprise custom | "1,000+ GSK scientists". Members at 9 DOE labs. YC-backed | active | **Med.** Its "living library" plus agent access is conceptually close. Note it pushes paywalled PDFs to the user ("you upload") |
| 11 | **SciSpace** — [pricing](https://scispace.com/pricing) (read through the r.jina.ai proxy) | Hosted | 270M+ papers, PDFs | Web, agents | No | Global | Basic $0 (100 credits). Premium $12/mo annual ($20 monthly). Advanced $70 ($90). Teams $160 ($200) | "1 million+ researchers" (own page) | active | **Low** |
| 12 | **scite** — [pricing.md](https://scite.ai/pricing.md) | Hosted (Research Solutions) | Full-text citation statements, patents, trials | Web + **MCP (paid only)** + API (Pro) | No | Global | Basic $20/mo or $144/yr (250 MCP credits). Pro $50/mo or $480/yr (2,500 MCP credits + API). Team $50/seat | page updated 2026-11-11 | active | **Low–med.** Evidence that agent access to papers is a paid feature |
| 13 | **Semantic Scholar API** — [API page](https://www.semanticscholar.org/product/api), [license](https://www.semanticscholar.org/product/api/license) | Free hosted API (AI2) | Metadata, abstracts, citations, SPECTER embeddings, OA links | API | No | Global | Free. Unauthenticated: 1,000 rps shared across all anonymous users. API key: 1 RPS to start | 278★ community repo (s2-folks) | license dated 2023-05-17 | **Med (as an input).** A good metadata/link source, but its license forbids repackaging the API |
| 14 | **Edison Scientific** (FutureHouse spin-out) — [docs](https://docs.edisonscientific.com/), [$70M](https://edisonscientific.com/news/we-raised-70m-to-accelerate-science), [Incyte post](https://edisonscientific.com/news/building-ai-native-biopharma-announcing-our-partnership-with-incyte-corporation-and-kosmos-for-r-d-teams); OSS [paper-qa](https://github.com/Future-House/paper-qa) | Hosted + OSS (paper-qa, Apache-2.0) | 175M+ papers, trials, patents | Agents / reports | No | Global | 10 free credits/mo for everyone. Academics get a one-time 2,000-credit grant. Kosmos = 200 credits/run. New subscriptions "coming". Pricing page 404 | $70M seed (Dec 2025). paper-qa 9.7k★ | paper-qa push 2026-11-30 | **Low–med.** paper-qa is the OSS paper-RAG baseline (vector) |
| 15 | **Zotero** — [storage](https://www.zotero.org/storage) | OSS app (16.1k★) + paid sync | Any PDFs/refs | Local library + web sync | n/a | **Group libraries share the owner's storage** | 300 MB free. 2 GB $20/yr. 6 GB $60/yr. Unlimited $120/yr. A nonprofit funded by storage subscriptions | 16.1k★ | push 2026-12-04 | **Med.** The canonical "personal paper cache" people already pay for (~$10/mo tier); agents can't use it natively |
| 16 | **Paperpile** — [pricing](https://paperpile.com/pricing) | Hosted | PDFs/refs, BibTeX | Web/Drive | n/a | Shared folders | Regular $8.30/mo, Expert $11.50/mo (billed annually). Academic 50% off ($4.15 / $5.75) | — | active | **Low** |
| 17 | **ResearchRabbit** — [pricing](https://www.researchrabbit.ai/pricing) | Hosted | 320M+ articles, citation graph | Web | n/a | Shared collections | Free forever. RR+ $10/mo annual or $12.50 monthly; country discounts | logos only | active | **Low** |
| 18 | **Exa** — [pricing](https://exa.ai/pricing) (proxy-read), [Series C](https://exa.ai/blog/announcing-series-c), [MCP](https://github.com/exa-labs/exa-mcp-server) | Hosted; MCP MIT | Its own web index (incl. papers, code) | API + MCP | No | Global | Starter free ($10 credits/mo). Search from $4/1k requests. Deep Search $12–15/1k. Growth $1k/mo | $250M Series C at $2.2B (2026-05-20). exa-mcp 5.3k★, 173k npm dl/mo | push 2026-12-02 | **Low–med.** A discovery layer the user's fetcher could call |
| 19 | **DeepWiki** (Cognition) — [MCP blog](https://cognition.com/blog/deepwiki-mcp-server) | Hosted, free | Public GitHub repos | Wiki + MCP (no auth) | n/a | Global | **Free, no login** | OSS clone deepwiki-open has 18.5k★ | blog 2025-05-22 | **Med** for `repos/`. Free repo Q&A makes "hosted repo understanding" hard to charge for |

### Skills / registries economy

| Registry | Link | Charges? | Signal |
|---|---|---|---|
| skills.sh (Vercel) + `npx skills` | [skills.sh](https://skills.sh/), [vercel-labs/skills](https://github.com/vercel-labs/skills) | Free directory and CLI | `skills` npm package: 22.2M dl/mo. 42.4k★. Leaderboard header "All Time (1,662,247)" |
| Tessl | [pricing](https://tessl.io/pricing) | Publish/install **free**. Charges for reviews/evals/agent runs: Free 1,000 credits/mo, Team $100/mo (5×), Enterprise platform fee | Logos: Cisco, JetBrains, ByteDance… |
| Smithery | [future](https://www.smithery.ai/future), [Arcade post](https://www.arcade.dev/blog/smithery-joins-arcade/) | Acquired by Arcade.dev 2026-08-05. Hosted MCP proxy and managed identity **shut down 2026-10-31**. Directory stays up | Evidence that hosting MCP servers for others was not a standalone business |
| Official MCP Registry | [repo](https://github.com/modelcontextprotocol/registry) | Free | 7.5k★, push 2026-12-03 |

**Takeaway:** no registry charges for *distributing* skills. Money sits in (a) hosted retrieval/index (Context7, Nia, Ref, Exa), (b) evals and governance (Tessl), and (c) domain answers (Elicit, scite, Consensus, Undermind).

## 2. Licensing (quoted clauses)

### arXiv
- **Default license** ([text](https://arxiv.org/licenses/nonexclusive-distrib/1.0/license.html)): "I grant arXiv.org a perpetual, non-exclusive license to distribute this article." Per arXiv's [license page](https://info.arxiv.org/help/license/index.html), it "gives limited rights to arXiv to distribute the article, and also limits re-use of any type from other entities or individuals."
- **Reuse FAQ** ([reuse](https://info.arxiv.org/help/license/reuse.html)): "The overwhelming majority of e-prints are submitted using the arXiv perpetual non-exclusive license, which does not grant further reuse permissions directly. In these cases you will need to contact the author." The license is per *version*, and the "license chosen is irrevocable".
- **API Terms of Use** ([tou](https://info.arxiv.org/help/api/tou.html); covers OAI-PMH, RSS, the legacy API, bulk S3):
  - "The redistribution of e-prints requires permission from the copyright holder… arXiv is not the copyright holder."
  - Metadata: "You are free to use descriptive metadata … under the terms of the … CC0 1.0." Footnote: title, abstract, authors, identifiers, classification.
  - Can: "Retrieve, store, and use the **content** of arXiv e-prints for your own personal use, or for research purposes"; "Direct users to arXiv.org to retrieve e-print content (PDF, source files, etc)."
  - Must not: "Store and serve arXiv e-prints (PDFs, source files, or other content) from your servers, unless you have the permission of the copyright holder or are permitted to do so by the license…"; "Represent your project as endorsed or supported by arXiv.org without our permission."
  - Rate limit: "no more than one request every three seconds … single connection", applied to "all of the machines under your control as a whole".
- **Bulk S3** ([bulk_data_s3](https://info.arxiv.org/help/bulk_data_s3.html)): requester-pays buckets `s3://arxiv/pdf/` and `s3://arxiv/src/` ("mostly TeX/LaTeX"), ~9.2 TB total (Apr 2025), refreshed ~monthly. "We are thus unable to grant others the right to distribute arXiv articles. If you build indexes or tools based on the full-text, you must link back to arXiv for downloads." [Bulk page](https://info.arxiv.org/help/bulk_data.html): "Please do not attempt to download the complete corpus programmatically"; it suggests a crawl rate of "bursts at 4 requests per second with a 1 second sleep" on `export.arxiv.org`.
- **LaTeX source** gets no special carve-out. The ToU lists "source files" alongside PDFs under the same store-and-serve prohibition, so source falls under the same license as the PDF.
- **License shares — my own sample** via OAI-PMH `metadataPrefix=arXiv`, 1 page of up to 1,300 records each:

  | Sample | default nonexclusive | CC BY | CC BY-SA | CC0 | BY-NC-SA | BY-NC-ND | Commercially redistributable (BY/BY-SA/CC0) |
  |---|---|---|---|---|---|---|---|
  | all, datestamp 2026-11-02..03 (n=1,298) | 47.6% | 41.4% | 1.4% | 0.9% | 2.8% | 5.9% | **43.7%** |
  | cs, 2026-10-01..02 (n=1,300) | 41.7% | 46.9% | 1.8% | 0.6% | 4.7% | 4.3% | **49.3%** |
  | q-fin, first page from 2026-06-01 (n=1,292) | 73.1% | 19.0% (incl. 3.0) | 1.2% | 0.4% | 2.4% | 4.0% | **~20.6%** |

  Caveat: OAI datestamps reflect when a record was last modified, not when the paper was first posted, so older papers (mostly on the default license) are under-weighted. The arXiv ToU still says "a very small subset" permit redistribution. For the user's quant/ML domain (q-fin), roughly **3 in 4 papers cannot be re-served**.

### Semantic Scholar ([license](https://www.semanticscholar.org/product/api/license), 2023-05-17)
- Licensee "will not … repackage, sell, rent, lease, lend, distribute, or sublicense the API." S2 Data is "governed by the licenses that accompany such S2 Data, such as CC BY-NC or ODC-BY" plus third-party content licenses. Attribution to "Semantic Scholar" is required. Access is "at will".

### alphaXiv ([ToS](https://www.alphaxiv.org/terms), revised 2026-04-17)
- "(k) engage in or use any data mining, robots, scraping, or similar data gathering or extraction methods."
- "…not to display, distribute, … reproduce, … create derivative works from, … sell, resell … any portion of the Service for any commercial purposes. The Service is for your personal use."
- So the user's `alphaxiv.md` fallback is fine when the user's *own* agent pulls it through the official MCP/API with the user's key for personal use. A hosted service may **not** cache and re-serve it.

### EU DSM Directive 2019/790 ([EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32019L0790))
- Art. 3: a mandatory exception "for reproductions and extractions made by research organisations and cultural heritage institutions … for the purposes of scientific research, text and data mining of works … to which they have lawful access."
- Art. 4(1)–(3): an exception "for reproductions and extractions of lawfully accessible works … for the purposes of text and data mining". Copies "may be retained for as long as is necessary for the purposes of text and data mining". It applies only if use "has not been expressly reserved by their rightholders in an appropriate manner, such as machine-readable means" (an opt-out).
- `[INFERENCE]` Arts. 3/4 cover *making copies to analyse them*. They do not cover *communicating full text to the public*. A hosted cache that serves PDFs/LaTeX to other users is outside both exceptions. Per-user local copies made by the user's agent fit Art. 4 (or the arXiv ToU "personal use / research purposes") much better.

### GitHub repos ([GitHub ToS D.5](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service))
- Making a repo public grants other users a license "to use, display, perform and reproduce (by forking) Your Content **through the Service**". Additional rights exist only via a license. "If you post Content you did not create or own, you are responsible for ensuring it is licensed under terms that permit these uses."
- `[INFERENCE]` Mirroring outside GitHub is allowed only by the repo's own license (MIT/Apache/BSD: yes, with notices; GPL: yes, with source and license; no license: no). Pointers (URL + commit SHA, as submodules already are) are always safe. Book-code repos often have no license or a restrictive one.

### What a hosted service may serve vs what must stay client-side `[INFERENCE from the clauses above]`
| Hosted service MAY serve | Must be fetched by the user's own agent and stored locally |
|---|---|
| arXiv metadata (CC0): title, abstract, authors, IDs, categories, license URL | Default-license PDFs, **LaTeX e-print source**, arxiv.org/html renderings |
| Pointers: arXiv abs/e-print URLs, DOIs, git URL + SHA, S2/OpenAlex IDs | NC/ND-licensed full text when the service is commercial |
| Full text/source of CC BY, BY-SA, CC0 versions, with attribution (BY-SA output must stay BY-SA) | alphaXiv content (ToS: no scraping, personal use only) |
| Your **own** notes: `consult_for`, TL;DR, method notes. Factual summaries are safer than close paraphrase. Keep quotes short | Paywalled publisher PDFs (lawful access is per user) |
| Repos with permissive/copyleft licenses, honoring their terms | Unlicensed or "all rights reserved" repos: pointer only |
| Shared *index* (BM25/embeddings) over full text, if hits link back to arXiv (S3 page: "must link back to arXiv") | |

Design consequence: a shared cache can legally be a **shared notes + metadata + pointer layer**. The heavy bytes (PDF/LaTeX) are materialised into a **per-machine cache** (e.g. `~/.cache/references/arxiv/<id>/`) by the user's agent, at arXiv's rate limits. That still solves cross-repo duplication on one machine. Cross-user dedup of full text is legally possible only for the ~20–49% of papers under CC licenses.

## 3. Who would pay (segments and WTP evidence)

| Segment | Evidence of WTP | Price anchor | Risk |
|---|---|---|---|
| Solo researchers using coding agents | Zotero sells storage at $20–120/yr; RR+ $10/mo; Consensus $12–20; scite $12–20 (MCP requires paid); Undermind $16; Nia Builder $15 | **$10–20/mo**, and only for something agents can't do free | The user's own bundle: 87 total skills.sh installs (read-arxiv-paper 8, consult-references 7) |
| Quant / ML teams (small, 2–20) | Context7 Pro $10/seat for *private* repos; Nia Team $50/seat; scite Team $40–50/seat; Undermind Team $15 | $10–50/seat; value = private/internal corpus + shared notes | Teams can share a git repo of `references/` for free |
| Labs / academia | Edison 650→2,000-credit academic grants; Undermind at 9 DOE labs; Elicit/scite institutional deals | Institutional site licenses | Academic budgets; free incumbents |
| Enterprises with internal paper libraries (pharma, funds) | Undermind: 1,000+ GSK scientists; Elicit Enterprise; Nia Enterprise self-host; Context7 Enterprise self-host + SOC-2 | Custom, self-hosted | Needs SOC-2/SSO; long sales cycles; here the value is the *internal* (licensed) corpus, which avoids the arXiv redistribution issue |

**Commoditization:**
- Free/no-auth: DeepWiki MCP, alphaXiv MCP (quota), Semantic Scholar API, Context7 free tier (1,000 calls), Edison 10 credits/mo, Mintlify llms.txt/MCP on the free plan.
- Coding agents can already `curl` arxiv.org e-prints themselves.
- Smithery's hosted proxy shut down (2026-10-31).
- Paid tiers work where vendors own a big proprietary index (Exa $2.2B, Context7 5.3M dl/mo) or domain answers (Elicit, scite). A thin cache of public papers does neither.

## 4. Distribution: single skill vs skill+CLI vs bundle (added scope)

Evidence (skills.sh repo pages, GitHub stars, npm last-month downloads, 2026-12-05):

| Repo | Shape | skills.sh installs | Stars | CLI dl/mo | Install path |
|---|---|---|---|---|---|
| [mattpocock/skills](https://skills.sh/mattpocock/skills) | Bundle, 57 skills | 35.7M total (grill-me 1.7M) | 340k | — | `npx skills add` |
| [obra/superpowers](https://skills.sh/obra/superpowers) | Bundle, 15 | 4.3M | 333k | — | plugin / `npx skills` |
| [anthropics/skills](https://skills.sh/anthropics/skills) | Bundle, 21 | 4.1M | 205k | — | plugin / `npx skills` |
| [vercel-labs/agent-skills](https://skills.sh/vercel-labs/agent-skills) | Bundle | react-best-practices 963k; web-design 946k | 35k | — | `npx skills` |
| [juliusbrussee/caveman](https://skills.sh/juliusbrussee/caveman) | Bundle 25 + local proxy | 5.3M | 125k | — | `npx skills` |
| [multica-ai/andrej-karpathy-skills](https://skills.sh/multica-ai/andrej-karpathy-skills) | **Single** skill | 51.2K | 239k | — | `npx skills add …` |
| [tobi/qmd](https://github.com/tobi/qmd) | **Skill + CLI** (2 skills) | 6.5K | 31.9k | `@tobilu/qmd` **331k** | `npm/bun i -g`, `npx/bunx`, `claude plugin marketplace add tobi/qmd` |
| [vercel-labs/opensrc](https://github.com/vercel-labs/opensrc) | **Skill + CLI** (Rust) | 4.0K | 3.0k | `opensrc` **91k** | `npm i -g opensrc`; `rg … $(opensrc path zod)`, "fetches on first use, then returns the cached path" |
| [davis7dotsh/better-context](https://github.com/davis7dotsh/better-context) (btca) | Skill + CLI/server | 1.8K | 1.1k | `btca` 2.6k | `npx skills add … --skill btca-local` |
| [upstash/context7](https://skills.sh/upstash/context7) | Skills + CLI + MCP | 30.7K (8 skills) | 65.9k | `ctx7` 234k; MCP 5.3M | npm / plugin |
| [0x0f0f0f/research-engineering-skills](https://skills.sh/0x0f0f0f/research-engineering-skills) (user) | Bundle (skills.sh counts **16** skills, incl. vendored marimo ones) | **87** | 1 | — | plugin + `npx skills` |

Caveat: skills.sh counts are inflatable. The leaderboard shows clone "superpowers" repos jumping from 0 to ~200k installs per week (e.g. beltsh/superpowers). Treat counts as relative signals.

**Conclusion (≤8 lines):**
1. Bundles win installs only through the author's brand (mattpocock, obra, anthropics). An unknown bundle stays near zero: the user's has 87.
2. A single skill on its own barely moves. Karpathy's has 239k★ but only 51K installs, because stars follow the persona, not the skill.
3. With skill+CLI, **the CLI is the product**: CLI downloads exceed skill installs 10–80× (qmd 331k vs 6.5K; opensrc 91k vs 4K; ctx7 234k vs 31K).
4. Only a CLI can fix the user's pain (cross-repo dedup via a global cache). A skill alone cannot.
5. opensrc is the template: `refs path arxiv:2401.12345` → cached local dir, then the agent greps it. This is the user's no-MCP thesis.
6. Recommendation: one small CLI (uvx/pipx or npm; brew later) + **one** thin skill in `skills/` of the same repo, listed on skills.sh and in the Claude plugin marketplace.
7. Keep the 6-skill bundle separate. Point it at the CLI rather than re-implementing fetch logic.

## 5. What this means for the user (10 lines)
1. Hosted, paid "papers for coding agents" already exists: Nia ($15–99), Undermind ($16), scite MCP ($12–50), Consensus ($12–65). Free alternatives exist too: alphaXiv MCP, DeepWiki, S2. There is no empty niche to sell into.
2. Their gap is the user's edge: none advertise LaTeX source, on-disk files, or grep-first workflows. Ship that as OSS, not as SaaS.
3. Legally, a hosted service cannot re-serve default-license arXiv PDFs/LaTeX (arXiv ToU "must not store and serve"). That is ~48–73% of papers in my samples (73% in q-fin).
4. So the shareable layer is metadata (CC0) + the user's NOTES.md/consult_for + pointers + CC-BY full text. The bytes get fetched client-side into a per-machine cache.
5. A per-machine global cache (`~/.cache/references`) plus per-repo symlinks or `INDEX.md` solves the duplication pain with zero legal exposure.
6. alphaXiv content must only come through the user's own key, for personal use. Never cache it on a server.
7. Repos: store URL + SHA. Vendor only when the license allows it. Book-code repos are often unlicensed.
8. If he ever charges, the defensible buyers are teams/enterprises with *internal or licensed* corpora (self-hosted, SOC-2). Pharma deals like GSK/Undermind show that budget exists. Individuals anchor at ≤$10–20/mo.
9. Distribution: a CLI + one skill (the opensrc/qmd pattern). The current bundle shows no traction (87 installs). Make adoption visible through npm/PyPI downloads.
10. Commoditization risk is high (free MCPs, agents that can curl arXiv). Treat the OSS as reputation plus a funnel, and test WTP with a team-shared-notes tier before building hosting.
