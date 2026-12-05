# Bibliographic metadata APIs: primary-source facts (fetched 2026-12-05)

Conventions: "quoted" text is copied verbatim from the cited page. `[NOT FOUND]` means the cited page(s) did not state it. `[OBSERVED]` means one header probe made on 2026-12-05 (at most one per provider). `[INFERENCE]` means my own reading, not something the page states.

---

## 1. arXiv

**(a) Rate limit / auth**
- Legacy APIs (OAI-PMH, RSS, arXiv API): "make no more than one request every three seconds, and limit requests to a single connection at a time." The limit applies "to all of the machines under your control as a whole." "These limits may change in the future." — https://info.arxiv.org/help/api/tou.html
- No key, token, or mailto is required by the ToU. The ToU says you must "respect limitations on use of arXiv APIs, including rate limits and authorization mechanisms." Circumvention may lead arXiv to "further limit or block your access." — https://info.arxiv.org/help/api/tou.html
- API manual: "incorporate a 3 second delay"; `max_results` "is limited to 30000 in slices of at most 2000 at a time". — https://info.arxiv.org/help/api/user-manual.html
- Custom harvesting of the website: use `export.arxiv.org`; "reasonable rate … bursts at 4 requests per second with a 1 second `sleep`, per burst". "Please do not attempt to download the complete corpus programmatically" (use S3). — https://info.arxiv.org/help/bulk_data.html
- Retry-After behaviour: `[NOT FOUND]` on the ToU or the user manual.

**(b) License / terms**
- Metadata: "You are free to use descriptive metadata about arXiv e-prints under the terms of the Creative Commons Universal (CC0 1.0) Public Domain Declaration." You may "Retrieve, store, transform, and share descriptive metadata." — https://info.arxiv.org/help/api/tou.html
- "A Creative Commons CC0 1.0 Universal Public Domain Dedication will apply to all metadata." — https://info.arxiv.org/help/license/index.html
- OAI-PMH: "Metadata for arXiv articles may be reused in non-commercial and commercial systems." — https://info.arxiv.org/help/oa/index.html
- Full text is not CC0. "The redistribution of e-prints requires permission from the copyright holder." Most e-prints use the arXiv non-exclusive distribution license. — https://info.arxiv.org/help/api/tou.html
- Kaggle metadata mirror: license field "CC0: Public Domain". Version 314 was last updated 2026-11-28. The fields are `id, submitter, authors, title, comments, journal-ref, doi, abstract, categories, versions`, plus "Stay tuned for weekly updates". — https://www.kaggle.com/datasets/Cornell-University/arxiv (read via Kaggle's public dataset-view JSON for the same dataset)
- Per-paper license in metadata:
  - The OAI `arXiv` format "Includes author names separated out, category and license information". `arXivRaw` "Includes history for previous versions of the paper." — https://info.arxiv.org/help/oa/index.html
  - The XSDs declare `license`, `journal-ref`, `doi`, and `version` (arXivRaw) elements. — https://oaipmh.arxiv.org/OAI/arXivRaw.xsd , https://oaipmh.arxiv.org/OAI/arXiv.xsd
  - `[OBSERVED]` `arXivRaw` GetRecord for 0804.2273 returned `<license>http://creativecommons.org/licenses/by/3.0/</license>` and `<version version="v1"><date>…</date><size>…</size></version>`.
- Atom API (`export.arxiv.org/api/query`): the user manual's element list (`title, id, published, updated, summary, author, link, category, arxiv:primary_category, arxiv:comment, arxiv:affiliation, arxiv:journal_ref, arxiv:doi`) has **no license element**. A per-paper license in Atom is `[NOT FOUND]`. — https://info.arxiv.org/help/api/user-manual.html
- OAI-PMH base URL is now `https://oaipmh.arxiv.org/oai`; it was rewritten in March 2025. "Only the most recent version of each article is exposed". Resumption tokens "expire daily". — https://info.arxiv.org/help/oa/index.html

**(c) BibTeX**
- None of the docs read describe an arXiv BibTeX endpoint: `[NOT FOUND]` in the ToU, user manual, OAI, or bulk pages.
- Every arXiv paper has a DataCite DOI (`10.48550/arXiv.<id>`; see §4). DataCite content negotiation serves `application/x-bibtex` for DataCite DOIs (https://support.datacite.org/docs/datacite-content-resolver). `[INFERENCE]` So arXiv DOIs can be resolved to BibTeX through doi.org.

**(d) Coverage**
- Not stated on the pages read: `[NOT FOUND]`. Kaggle's subtitle reads "scholarly papers across STEM".

**(e) Preprint ↔ published linking**
- Atom: "`<arxiv:journal_ref>` A journal reference if present." "`<arxiv:doi>` A url for the resolved DOI to an external resource if present." A `link title="doi" rel="related"` element is present when a DOI exists. — https://info.arxiv.org/help/api/user-manual.html
- Both fields are author-supplied: "If the author has provided a journal reference…", "If the author has provided a DOI…". — same page
- arXiv DOIs: "we will continue to support the existing journal reference and DOI metadata fields for linking to versions of an article outside arXiv." "Replacing an article with a new version will not generate a new DOI". — https://info.arxiv.org/help/doi.html

---

## 2. Crossref REST API

**(a) Rate limit / auth**

Three pools. Public needs nothing. Polite: "Include your email address in the `mailto` parameter or `agent` header." Plus: "`crossref-api-key: Bearer [API key]`". — https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/ (page "Last updated: 2025-October-16")

Current table on the docs page:

| Pool | Request type | Rate (req/s) | Concurrency |
|---|---|---|---|
| Public | DOI lookup | 5 | 1 |
| Public | Filters and queries | 1 | 1 |
| Polite | DOI lookup | 10 | 3 |
| Polite | Filters and queries | 3 | 3 |
| Plus | All requests | 150 | None |

How the numbers got here:
- **Nov 2025 announcement**, effective 1 Dec 2025. It gives the same table: public 5/1 single and 1/1 list; polite 10/3 single and 3/3 list. It says "No changes are being made to the Metadata Plus service or other APIs, such as the XML API and OAI-PMH endpoint." — https://www.crossref.org/blog/announcing-changes-to-rest-api-rate-limits/ (2025-11-05)
- **Dec 2025 implementation** differed from the announcement. Crossref "aren't yet able to make rate limits differentiate between different types of request". It set Public 5 req/s with concurrency 1, and Polite 10 req/s with concurrency **5**. It also removed "a 10 s delay in applying automatic blocking" and added a concurrency response header. — https://community.crossref.org/t/updates-to-rest-api-rate-limits/14872 (2025-12-02)
- **21 Jul 2026**: per-request-type limits went live. "Requests for a single record remain unchanged at 5 requests per second for the public pool and 10 requests per second for the polite pool. Requests that return lists of records are limited to 1 request per second for the public pool and 3 requests per second for the polite pool." This added the new header `x-rate-limit-type`, plus "we will rate-limit by email address", so shared placeholder emails are throttled together. — https://community.crossref.org/t/refining-rest-api-limits-for-improved-stability-and-reliability/16137
- The July 2026 post states no concurrency figure. The docs page says polite concurrency is 3. `[NOT FOUND]` any newer concurrency statement.

Headers and errors:
- Response headers are `x-rate-limit-limit`, `x-rate-limit-interval`, and `x-concurrency-limit`.
- "If you exceed the rate limits, you will receive a 429 HTTP response. In this case, wait a short while". A manual block returns 403. A `Retry-After` header is `[NOT FOUND]`. — access-and-authentication page
- `[OBSERVED]` A HEAD on `api.crossref.org/journals/2640-3498` with no mailto returned `x-rate-limit-limit: 5`, `x-rate-limit-interval: 1s`, `x-concurrency-limit: 1`, `x-api-pool: public-single`, and HTTP 404.

Best practice: "Use the `mailto` parameter and specify a `User-Agent` header that identifies you and your script." — access-and-authentication page

**(b) License**
- "No sign-up is required to use the REST API, and almost none of the metadata is subject to copyright, and you may use it for any purpose. Some abstracts contained in the metadata may be subject to copyright". — https://www.crossref.org/documentation/retrieve-metadata/rest-api/
- "Almost all of the metadata we hold is reusable without restriction, with the exception of abstracts … The majority of metadata is considered to be 'facts' which are not copyrightable and are thus in the public domain (CC0)." — https://www.crossref.org/documentation/retrieve-metadata/ (the old `/rest-api-metadata-license-information/` URL redirects here)
- License table on the same page:
  - Bibliographic metadata, including references: "Facts, not subject to copyright"
  - Crossref-generated data: CC0
  - Open Funder Registry and Retraction Watch: CC0
  - Abstracts: "Copyright held by publisher or author"
- "All Crossref metadata is open and available for reuse without restriction." — https://www.crossref.org/services/metadata-retrieval/

**(c) BibTeX**
- Content negotiation supports "BibTeX citation `application/x-bibtex`". Requests are "handled by the transform route of the REST API": `api.crossref.org/v1/works/{doi}/transform` gives the same result as doi.org. "Only one record at a time is returned by content negotiation." — https://www.crossref.org/documentation/retrieve-metadata/content-negotiation/

**(d) Coverage**
- No discipline restriction is stated. "Our 185 million records include … articles, grants and awards, preprints, conference papers, book chapters, datasets". — https://www.crossref.org/services/metadata-retrieval/
- Only Crossref-registered DOIs are covered. DataCite DOIs (e.g. arXiv's 10.48550) are not in the REST API. `/works/{doi}/agency` returns the registration agency. — https://www.crossref.org/documentation/retrieve-metadata/rest-api/ ; content-negotiation page ("10.23719/1531731 … will not return a result … because the DOI is registered with DataCite")

**(e) Preprint ↔ published linking**
- Intra-work relation types include "Preprint isPreprintOf, hasPreprint", "Version isVersionOf, hasVersion", "Manuscript isManuscriptOf, hasManuscript", and "Identical isIdenticalTo". — https://www.crossref.org/documentation/schema-library/markup-guide-metadata-segments/relationships/
- "Once a posted content item has been published, the posted content publisher must update their publication metadata with the AAM/VoR DOI using the isPreprintOf relation type."
- The journal-side example uses `hasPreprint`.
- "When a posted content item is submitted for a published item that has a registered metadata record, a conflict is created. The conflict is resolved when the posted content item is updated with the relationship metadata". — https://www.crossref.org/documentation/schema-library/markup-guide-record-types/posted-content-includes-preprints/
- Relations are "required for preprints". — https://www.crossref.org/documentation/principles-practices/posted-content/
- In REST JSON, works carry a `relation` field ("Relations to other works"), a hashmap of relation name to Relation. — https://github.com/CrossRef/rest-api-doc/blob/master/api_format.md
- The hyphenated keys `is-preprint-of` and `has-preprint` are cited by OpenAlex: https://help.openalex.org/data/works/matching.md

---

## 3. DOI content negotiation (doi.org / Crosscite)

**(a) Rate limit / auth**
- doi.org: `[NOT FOUND]` on https://citation.crosscite.org/docs.html (now redirects to https://citation.doi.org/docs.html, "Updated November 7, 2024"). It documents only response codes: 200, 204 ("no metadata available"), 404, and 406 ("Can't serve any requested content type").
- Non-HTML requests are redirected to the registration agency's service. They then inherit that agency's limits:
  - Crossref: transform route of the REST API (§2).
  - DataCite: "Requests that come via doi.org Content Negotiation have a rate limit of 1000 requests per 5 minutes per IP address." — https://support.datacite.org/docs/rate-limit

**(b) License**
- Inherits the registration agency's metadata terms: Crossref facts/CC0 (§2), DataCite CC0 (§4).

**(c) Formats**

| Format | Content type | Crossref | DataCite | mEDRA |
|---|---|---|---|---|
| BibTeX | `application/x-bibtex` | Yes | Yes | Yes |
| CSL-JSON | `application/vnd.citationstyles.csl+json` | Yes | Yes | Yes |
| RIS | — | Yes | Yes | No |
| Formatted citation | `text/x-bibliography; style=…; locale=…` | Yes | Yes | Yes |
| Schema.org JSON-LD | — | No | Yes | No |

Source: https://citation.doi.org/docs.html

- DataCite also offers a link-based form, `https://data.crosscite.org/MIME_TYPE/DOI`, which only supports DataCite DOIs. — https://support.datacite.org/docs/datacite-content-resolver

**(d) Coverage**
- "DOI registration agencies such as Crossref, DataCite and mEDRA". — https://citation.doi.org/docs.html

**(e) Linking**
- N/A (single-record serialization).

---

## 4. DataCite REST API

**(a) Rate limit / auth** — https://support.datacite.org/docs/rate-limit (updatedAt 2026-08-07)

| Tier | Qualifying request | Limit |
|---|---|---|
| Authenticated | valid `Authorization` header with DataCite credentials | 3000 requests per 5 minutes per IP address |
| Identified | a `User-Agent` header with an email address, *or* a `mailto=` query parameter | 1000 requests per 5 minutes per IP address |
| Unidentified | neither | 500 requests per 5 minutes per IP address |

- Exceeding a limit returns 429.
- Content negotiation via doi.org: 1000 per 5 minutes per IP. Test system: 750 per 5 minutes.
- Recommended User-Agent: "`MyCustomScript/1.0 (https://mycustomscript.org; mailto:youremail@example.com)`". — https://support.datacite.org/docs/api
- The public API (reads) needs no authentication. — https://support.datacite.org/docs/api
- The older FAQ still says "top level hard limit … of 3000 requests in a 5 minute window, based on IP address". — https://support.datacite.org/docs/is-there-a-rate-limit-for-making-requests-against-the-datacite-apis
- Retry-After: `[NOT FOUND]`. The docs only recommend "incremental backoffs".

**(b) License**
- "DataCite e.V. has waived all copyright and related or neighboring rights to DataCite Data File. The DataCite Data File includes all DOIs and deposited metadata in our database." CC0 1.0.
- "The DataCite Data File is available via the DataCite APIs and the annual public Data File."
- Community norms ask for attribution: "Please give attribution to DataCite as the source". They are not a legal condition.

Source: https://support.datacite.org/docs/datacite-data-file-use-policy

**(c) BibTeX**
- Content negotiation `application/x-bibtex`, plus CSL-JSON, RIS, DataCite XML/JSON, JATS, and others. — https://support.datacite.org/docs/datacite-content-resolver
- The API host also answers `Accept: text/x-bibliography` (test example: `api.test.datacite.org/10.82206/yb55-6d89`). — same page

**(d) Coverage**
- A discipline scope statement is `[NOT FOUND]` on the pages read.
- arXiv: "All articles submitted to arXiv are automatically assigned DOIs … and the associated article metadata is submitted to DataCite". Prefix `10.48550`. Example: `https://doi.org/10.48550/arXiv.2202.01037`. — https://info.arxiv.org/help/doi.html
- "DOI registration of arXiv articles began on January 1, 2022 with DataCite … Update: As of Feb 2022, all arXiv articles now have DOIs." Client query `client.uid:arxiv.content`. — https://blog.arxiv.org/2022/02/17/new-arxiv-articles-are-now-automatically-assigned-dois/
- An arXiv DOI "will always point to the latest version of the article". — https://info.arxiv.org/help/doi.html

**(e) Preprint ↔ published linking**
- The relationType vocabulary (schema 4.6) includes `IsVersionOf`/`HasVersion`, `IsNewVersionOf`/`IsPreviousVersionOf`, `IsIdenticalTo`, `IsVariantFormOf`/`IsOriginalFormOf`, and `IsPublishedIn` ("A is published inside B", example is an ISSN). There is no dedicated `IsPreprintOf`. — https://datacite-metadata-schema.readthedocs.io/en/4.6/appendices/appendix-1/relationType/
- Whether arXiv's DataCite records carry the journal DOI as a relatedIdentifier: `[NOT FOUND]`. No record was fetched.

---

## 5. dblp

**Access note.** dblp.org and its mirrors (dblp.uni-trier.de, dblp.dagstuhl.de) currently serve an **Anubis proof-of-work challenge** to non-browser clients.
- The challenge page states: "the administrator of this website has set up Anubis to protect the server against the scourge of AI companies aggressively scraping websites."
- `[OBSERVED]` A HEAD on `https://dblp.org/search/publ/api?q=test&format=json&h=1` returned **HTTP 202** with Anubis cookies, not JSON. A curl GET with a custom UA got the challenge (`"algorithm":"metarefresh","difficulty":1`). A headless browser had to solve "Difficulty: 5" proof-of-work.
- The FAQ pages below were read through a real browser.

**(a) Rate limit / auth**
- "If your number of requests exceed the certain limit, you will receive an empty document with a HTTP status "429 Too Many Requests" response. In such a case, the response will also carry a "Retry-After" header field specifying the number of seconds to wait".
- "You should always be fine when waiting for at least one or two second between two consecutive requests."
- For many queries: "download the whole dblp dataset as a single XML file instead".

Source: https://dblp.org/faq/Am+I+allowed+to+crawl+the+dblp+website.html

- No key is required.
- Search API: `https://dblp.org/search/publ/api` (also `/author/api`, `/venue/api`). Parameters are `q`, `format` (xml|json|jsonp), `h` ("capped at 1000"), `f`, and `c`. — https://dblp.org/faq/How+to+use+the+dblp+search+API.html

**(b) License**
- "all of dblp's metadata has been released under the CC0 1.0 Public Domain Dedication license … even for commercial purposes, all without asking permission."
- Also dual-licensed: "we will for the foreseeable future continue to release all of our metadata as well under our previous Open Data Commons ODC-BY 1.0 license as a secondary license."

Source: https://dblp.org/faq/Under+what+license+is+the+data+from+dblp+released.html

- XML dump: `dblp.xml`, `dblp.xml.gz`, and `dblp.dtd`. "rebuilt every time a new build of the dblp web pages has been computed." — https://dblp.org/faq/How+can+I+download+the+whole+dblp+dataset.html

**(c) BibTeX**
- Person export: `https://dblp.org/pid/65/9612.bib` (also `.xml/.nt/.rdf/.rss`).
- Search API: `…/search/publ/api?q=…&format=bib`.

Source: https://dblp.org/faq/How+can+I+fetch+all+publications+of+one+specific+author.html

- The note: search-API docs list only xml/json/jsonp formats. `format=bib` appears only in the author FAQ.
- A per-record `/rec/{key}.bib` URL is `[NOT FOUND]` in the FAQs read. Publication keys are found in the "export" drop-down. — https://dblp.org/faq/How+to+find+the+key+of+a+person+a+publication+or+a+stream.html

**(d) Coverage**
- "The dblp computer science bibliography covers publications from computer science only." — https://dblp.org/faq/What+is+the+scope+of+dblp.html

**(e) Preprint ↔ published linking**
- "dblp only indexes arXiv papers which belong to a cs.* subject category (as … CoRR)". These are added "Once per month … in their current state", and later "revisions … will not carry over".
- arXiv and published versions "are never merged in dblp". arXiv papers are labeled "informal publications".

Source: https://dblp.org/faq/How+does+dblp+handle+arXiv+publications.html

---

## 6. OpenAlex

**(a) Rate limit / auth / pricing** (pages "Last updated November 29, 2026" / "November 15, 2026")

Daily budgets:
- No key: $0.10/day. "Without a key you get $0.10/day". — https://help.openalex.org/access/example-costs/
- Free key: "$1 of usage per day", reset at midnight UTC. — https://help.openalex.org/access/pricing/
- Annual plans: Member $20/day ($5,000/yr), Member+ $100/day ($10,000/yr), Partner $200+/day (from $20,000/yr). Prepaid top-ups come in $1 increments. — same

Cost per operation:

| Operation | Cost per 1,000 calls |
|---|---|
| Get single entity | **Free** |
| List + filter | **$0.10** |
| Search (`search=` or any `.search` filter) | **$1** |
| Group by | $0.10 on a list, $1 on a search |
| Rerank | +$1 |
| Semantic search | $1 |
| Content (PDF) download | $10 |

Source: https://help.openalex.org/access/example-costs/

- `/rate-limit` example: `"endpoint_costs_usd": { "singleton": 0, "list": 0.0001, "search": 0.001 }`. — https://help.openalex.org/api/authentication/

Per-second limits:

| Request type | No key | Free key / prepaid | Member | Member+ / Partner |
|---|---|---|---|---|
| All requests | 10 | 30 | 50 | 50 |
| Searches with >5 boolean operators | 1 | 2 | 2 | 5 |
| Wide topic/concept OR filters | 1 | 1 | 1 | 1 |
| Semantic search | 1 | 1 | 1 | 1 |

- Without a key, limits count per IP. With a key, all machines share them.
- "Until 27 June 2026 every caller could send 100 requests per second".
- New accounts spend their first $1 at up to "$0.10 every 5 minutes" (applies to accounts made from 3 Nov 2026).

Source: https://help.openalex.org/api/authentication/

429 and Retry-After:
- Three causes: daily budget, per-second limit, new-account pace.
- Per-second 429: "Wait the `Retry-After` seconds (usually 1) and retry." The body `reason` is one of `requests_per_second`, `broad_boolean_query`, `wide_or_filter`, `semantic_search`, or `daily_budget`.
- Headers: `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Credits-Used`, `X-RateLimit-Reset`.

Source: https://help.openalex.org/api/authentication/

Other limits:
- The key goes in `api_key=` or `Authorization: Bearer`.
- Cursor paging needs a key ("without one, only the first page works").
- `per_page` max is 100. Basic paging stops at 10,000 results.

Source: https://help.openalex.org/api/authentication/

mailto / polite pool:
- "Before February 2026, OpenAlex used a "polite pool" … `mailto=` … **This system has been replaced by API keys.** The `mailto` parameter is ignored". — https://help.openalex.org/api/deprecations/ (section "Historical: Polite Pool")

**(b) License**
- "Every record is released under a CC0 public-domain license, with no "personal use only" carve-out". You may "store it, index it, display it … redistribute it, commercially or not". "Attribution is welcome but not required". The Terms of Service govern the service, "not your reuse of that CC0 data".
- Snapshot: "refreshed every quarter". Daily sync and sync filters are paid (Member+/Partner).

Source: https://help.openalex.org/access/pricing/

**(c) BibTeX**
- The website export offers "BibTeX (.bib)" and RIS. It "needs a free OpenAlex account" and draws on the API budget. — https://help.openalex.org/how-to/integrations/
- An API BibTeX format parameter is `[NOT FOUND]`.

**(d) Coverage**
- "A work is any scholarly document … There are over 320 million works". No discipline restriction. — https://help.openalex.org/data/works/
- Indexes DataCite works. — https://help.openalex.org/access/unpaywall/

**(e) Preprint ↔ published linking (merged into one Work)**

How locations become works:
- "A preprint on arXiv is one location; the same paper published in Physical Review B is a second … The job is to recognize that all three are one work."
- There are two mechanisms. The first is shared PIDs and declared links. The second is a matcher that joins "only when the matcher is at least 99% sure".

Source: https://help.openalex.org/data/works/

Declared links used for merging:
- "DataCite's `IsVersionOf` and `HasVersion`; Crossref's `is-preprint-of` and `has-preprint`; and, between two DOIs of one publisher, Crossref's `is-version-of`, `has-version` and `is-same-as`, Crossmark updates of type `new_version`".
- "An arXiv preprint that names its journal DOI joins the journal article."
- A conference version and a journal article remain two works.

Source: https://help.openalex.org/data/works/matching.md

Locations and versions:
- Each location has a `version` of `publishedVersion`, `acceptedVersion`, or `submittedVersion` (DRIVER), plus `is_accepted` and `is_published`.
- `primary_location` is "the copy closest to the version of record". `best_oa_location` is also provided.

Source: https://help.openalex.org/data/locations.md

DOIs on merged works:
- The arXiv DOI and the journal DOI sit on separate locations. The work's `doi` prefers "A Crossref DOI, with a published version's DOI ahead of a preprint's".
- `/works/doi:10.48550/arxiv.1102.1523` returns the merged work.

Source: https://help.openalex.org/data/works/dois.md

---

## 7. Semantic Scholar (S2)

**(a) Rate limit / auth**
- "Most Semantic Scholar endpoints are available to the public without authentication, but they are rate-limited to 1000 requests per second shared among all unauthenticated users. Requests may also be further throttled during periods of heavy use."
- "The introductory rate limit for an API key is 1 RPS on all endpoints."
- Some endpoints require a key.

Source: https://www.semanticscholar.org/product/api

- The key goes in the header "`x-api-key` (case-sensitive)". — https://api.semanticscholar.org/graph/v1/swagger.json (info.description)
- "429, Too Many Requests. You've hit the rate limit". Users without keys "share a single API key". — https://www.semanticscholar.org/product/api/tutorial
- Retry-After: `[NOT FOUND]`.

**(b) License** — API License Agreement, "Last updated: May 17, 2023": https://www.semanticscholar.org/product/api/license
- §1: a "limited, non-exclusive, non-transferable, non-sublicensable and terminable license to use the API solely in operation with compatible third-party platforms … to access and display" S2 Data.
- §2: "Licensee's use of S2 Data accessed via the API are separately governed by the licenses that accompany such S2 Data, such as CC BY-NC or ODC-BY". Third-party content may carry its own terms.
- §4 Attribution (mandatory): "Licensee will include an attribution to "Semantic Scholar" on its website or in any published materials". Scientific publications must cite "The Semantic Scholar Open Data Platform".
- §6.1 Use Restrictions: will not "repackage, sell, rent, lease, lend, distribute, or sublicense the API". §6.6: will not "use the API in a way that exceeds reasonable request volume".
- §7: "AI2 and its licensors own and will retain all right, title, and interest in and to S2, including … S2 Data".
- Datasets API: each release has a README with "License and usage". — https://api.semanticscholar.org/datasets/v1/swagger.json

**(c) BibTeX**
- Paper field `citationStyles`: "The BibTex bibliographical citation of the paper." Example `{"bibtex": "@['JournalArticle', 'Conference']{Ammar2018ConstructionOT, …"`.
- The example shows the entry type rendered as a Python-list string, not a valid BibTeX type.

Source: https://api.semanticscholar.org/graph/v1/swagger.json

**(d) Coverage**
- "214 Million Papers". The S2AG dataset has "records for research papers published in all fields". — https://www.semanticscholar.org/product/api

**(e) Preprint ↔ published linking**
- `externalIds` "external sources are limited to: ArXiv, MAG, ACL, PubMed, Medline, PubMedCentral, DBLP, and DOI". Also `journal` (name/volume/pages) and `publicationVenue`. — https://api.semanticscholar.org/graph/v1/swagger.json
- An explicit merge or versioning policy is `[NOT FOUND]`.

---

## 8. NASA ADS

**(a) Rate limit / auth**
- A token is required: "All API requests must pass your token in an `Authorization: Bearer <token>` HTTP header".
- Headers: "`X-RateLimit-Limit: 5000`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`" (UTC epoch). "Each endpoint is individually rate-limited." Reset happens "at midnight UTC".

Source: https://github.com/adsabs/adsabs-dev-api/blob/master/README.md

- "All registered users, including API users, are subject to the same rate limit (currently 5000 regular requests/day for most request types)."
- Increases are by email request. "We may track daily request counts, 429 error occurrences".

Source: https://adsabs.github.io/help/policies/rate-limits (mirror of https://ui.adsabs.harvard.edu/help/policies/rate-limits)

- Retry-After: `[NOT FOUND]`.

**(b) Terms** — https://adsabs.github.io/help/policies/terms
- Not an open license. "You also shouldn't redistribute any data you obtain from our services to third-parties."
- "You won't try to create a partial or full copy of the data maintained and made available by the API, either by systematically downloading or crawling our content. If you need to download and store ADS data returned by the API on a regular basis, you should contact us first."
- "Full-text articles and abstracts … are copyrighted by the respective publishers".
- A CC0 or open metadata license is `[NOT FOUND]`.

**(c) BibTeX**
- `POST https://api.adsabs.harvard.edu/v1/export/bibtex` with `{"bibcode":[…]}`.
- Also `/bibtexabs`, `/ris`, `/aastex`, `/custom`, and others.

Source: https://github.com/adsabs/adsabs-dev-api/blob/master/API_documentation_UNIXshell/Export_API.ipynb

**(d) Coverage**
- Core collection: "astronomy, astrophysics, and closely related fields". Inner ring: "closely related disciplines". Outer ring: "Includes content from multidisciplinary journals (e.g. Nature) or repositories (arXiv) No curation applied". — https://adsabs.github.io/help/data_faq/ads_curation_model
- Collections are "astronomy or physics". "We ingest from arXiv daily". — https://adsabs.github.io/help/data_faq/data-faq
- Whether ADS ingests *all* arXiv categories: `[NOT FOUND]`.

**(e) Preprint ↔ published linking**
- "We automatically merge the arXiv and published versions of papers, including citations."
- "Author metadata from the published version takes precedence".
- "Occasionally that doesn't work; let us know".

Source: https://adsabs.github.io/help/data_faq/data-faq

---

## 9. INSPIRE-HEP

**(a) Rate limit / auth**
- "every IP address is allowed 15 requests in a 5s window. If you exceed those limits, you will receive a response with HTTP status code 429 … requests that are blocked due to exceeding the rate limit count towards the quota, so you'll need to wait at least 5s when receiving a 429 response".
- No key is required.
- A search cannot retrieve "more than 10000 results".

Source: https://github.com/inspirehep/rest-api-doc (README)

- Retry-After header: `[NOT FOUND]`.

**(b) License**
- "most of the metadata is available under a CC0 license, but restrictions apply to some fields, and bulk collection of email addresses is not allowed." — https://github.com/inspirehep/rest-api-doc
- ToU §5 says "All of the metadata from the INSPIRE HEP collection may be reused in accordance with the CC0 waiver", with these caveats:
  - "The download of email addresses is not permitted"
  - `abstracts` are reusable only "If abstracts.source is "arXiv" or "CERN""
  - `keywords` are reusable only if their source is "author" or absent, or their schema is "INSPIRE"

Source: https://help.inspirehep.net/knowledge-base/terms-of-use/

**(c) BibTeX**
- `https://inspirehep.net/api/literature/4328?format=bibtex`, or `Accept: application/x-bibtex`. Literature lookup by arXiv ID: `/api/arxiv/1207.7214`.
- The bibliography generator accepts `format=bibtex|latex_eu|latex_us`.

Source: https://github.com/inspirehep/rest-api-doc

**(d) Coverage**
- "maintained for the benefit of High Energy Physics professionals".
- arXiv e-prints "from hep*, gr-qc, nucl*, quant-ph, astro-ph.CO, astro-ph.HE, physics.acc-ph, physics.data-an and physics.ins-det arXiv.org categories", plus selected others.
- "only papers in the core topical areas listed above receive full data curation".

Source: https://help.inspirehep.net/knowledge-base/content-policy/

**(e) Preprint ↔ published linking**
- A single literature record carries `arxiv_eprints` ("Contains metadata of an arXiv eprint contained in this record … copied over from arXiv"), `publication_info` (MARC 773, journal/conference), and `dois`. — https://github.com/inspirehep/inspire-schemas/blob/master/inspire_schemas/records/hep.yml

---

## 10. Unpaywall

**(a) Rate limit / auth**
- "Requests must include your email as a parameter at the end of the URL, like this: api.unpaywall.org/my/request?email=YOUR_EMAIL."
- "Please limit use to 100,000 calls per day."
- Endpoint: `GET /v2/:doi`.
- `GET /v2/search` was "Retired 18 September 2026. This endpoint now returns 410 Gone. Use OpenAlex search instead".

Source: https://unpaywall.org/products/api (JS-rendered; read via browser)

- Retry-After: `[NOT FOUND]`.

**(b) License / terms (conflicting sources)**
- Unpaywall ToS ("Last Revised: 5 November 2020"): "Any unauthorized use, reproduction, modification, distribution or republication of the Data or Database without Impactstory's prior written consent is strictly prohibited." — https://unpaywall.org/legal/terms-of-service
- OpenAlex: "Unpaywall and OpenAlex come from the same team, and they now run on the same database … In late 2025 we moved Unpaywall onto the OpenAlex database. Since then there has been one set of data." — https://help.openalex.org/access/unpaywall/
- OpenAlex data is CC0: https://help.openalex.org/access/pricing/
- An explicit CC0 statement on unpaywall.org pages: `[NOT FOUND]`.
- `[INFERENCE]` Same data is CC0 via OpenAlex. The Unpaywall-branded ToS text has not been updated.
- "We're no longer creating semi-annual Unpaywall snapshots … downloading the latest snapshot from OpenAlex." — https://unpaywall.org/products/snapshot

**(c) BibTeX**
- `[NOT FOUND]`. The response is a JSON DOI Object. — https://unpaywall.org/data-format

**(d) Coverage**
- "The Unpaywall dataset covers articles issued by one [RA]: Crossref."
- "DataCite DOIs aren't included", so arXiv 10.48550 DOIs are excluded.

Source: https://help.openalex.org/access/unpaywall/

**(e) Preprint ↔ published linking**
- Each OA Location has `version` (DRIVER: submitted/accepted/published) and `license`. `best_oa_location` prioritizes "PublishedVersion over AcceptedVersion". — https://unpaywall.org/data-format
- "Each of those DOIs returns the record of the work OpenAlex returns for it … So a bioRxiv DOI for a paper later published in a journal answers with the journal article's open-access status." — https://help.openalex.org/access/unpaywall/

---

## 11. PubMed E-utilities / Europe PMC (brief)

**PubMed E-utilities**
- (a) "Without an API key, any site (IP address) posting more than 3 requests per second to the E-utilities will receive an error message. By including an API key, a site can post up to 10 requests per second by default."
  - Register `tool` and `email` parameters. Large jobs should run on weekends or 9 PM–5 AM ET.
  - Source: https://www.ncbi.nlm.nih.gov/books/NBK25497/ (behind reCAPTCHA for plain HTTP; read via browser)
- (b) "NCBI's Disclaimer and Copyright notice … must be evident to users of your product." "abstracts in PubMed may incorporate material that may be protected by U.S. and foreign copyright laws." — same page
- (c) BibTeX: `[NOT FOUND]` (not checked in depth).
- (d) "PubMed contains more than 40 million citations and abstracts of biomedical literature." — https://pubmed.ncbi.nlm.nih.gov/about/
- (e) `[NOT FOUND]` (not checked).

**Europe PMC**
- (a) Rate limit: `[NOT FOUND]` on https://europepmc.org/RestfulWebService. That page says only that use implies accepting the Privacy Notice.
  - Formats: `format=xml|json|dc`. `resultType=idlist|lite|core`.
  - The DC output includes `dcterms:isVersionOf`. — same page
- (b) "Almost all of it is protected by U.K. and/or foreign copyright laws". Automated retrieval is allowed only via the "OAI, RESTful, SOAP, and bulk download services". — https://europepmc.org/Copyright
  - A metadata-specific license (CC0 etc.): `[NOT FOUND]`.
- (c) BibTeX: `[NOT FOUND]`.
- (d) "comprehensive access to life sciences literature … 49.4 million abstracts … from … PubMed, PubMed Central (PMC), Agricola, and 34 life science preprint servers including biorxiv". — https://europepmc.org/About
- (e) "Preprints versions are linked to each other, and to the journal published version, when possible." — https://europepmc.org/About
  - "If a preprint has been published in a journal indexed in Europe PMC, the preprint and published article are linked." — https://europepmc.org/Preprints

---

## 12. PMLR (brief)

- **DOIs: no statement found.** The PMLR FAQ, the proceedings spec ("Version 1.4 – Nov 21st, 2026"), and the home page contain no mention of DOIs or Crossref: `[NOT FOUND]`. — https://proceedings.mlr.press/faq.html , https://proceedings.mlr.press/spec.html , https://proceedings.mlr.press/
- Identifiers: the home page lists "ISSN: 2640-3498". The old JMLR W&CP ISSN was 1938-7228. — https://proceedings.mlr.press/
- `[OBSERVED]` Crossref HEAD on `api.crossref.org/journals/2640-3498` returned HTTP 404 (no Crossref journal registered under that ISSN).
- BibTeX: paper metadata is YAML (citeproc-style) in `_posts/`, including `bibtex_author`. Per-volume BibTeX files are generated ("Do not edit the bib file, this has no effect on the generated pages or the generated bibfiles."). — https://proceedings.mlr.press/faq.html
- JMLR home page lists ISSNs 1533-7928 (electronic) and 1532-4435 (print). A DOI statement is `[NOT FOUND]` on https://jmlr.org/. jmlr.org/faq.html and author-info.html returned no DOI matches.

---

### Probes made (one per provider max)
- arXiv: OAI-PMH GetRecord 0804.2273, `arXivRaw` + `arXiv` formats. This was 2 small GETs on the same record, used to confirm the `license`/`version` elements.
- Crossref: 1 HEAD `api.crossref.org/journals/2640-3498`.
- dblp: 1 HEAD on the search API (returned the Anubis 202). The other dblp reads were FAQ pages in a browser.
- Kaggle: 1 GET of dataset-view metadata.
- No data requests to DataCite, OpenAlex, S2, ADS, INSPIRE, Unpaywall, NCBI, or Europe PMC (docs only).
