# bitbyte's source map and Claude's verification (24 Nov 2026)

Part A is the source map bitbyte pasted into the thread on 24 Nov 2026 (01:43 PKT), kept close to verbatim. Part B is what Claude checked live the same night and what disagreed with our earlier research. Part C is what went into the PRD (v0.6).

## Part A: the source map as pasted

> To effectively automate job hunting in the Pakistani software engineering market, we need to map where companies actually post and determine which sources can be reliably fetched via scripts.
>
> The Pakistani tech market is split across three main segments:
> - Local Software Houses & Enterprise Giants (Systems Ltd, 10Pearls, Devsinc, Arbisoft, NetSol, Contour, etc.).
> - Multinational Tech Centers & Regional Unicorns (Motive, Careem, S&P Global, Afiniti, Educative, FinTechs like Sadapay/NayaPay).
> - Global Remote Employers Hiring from Pakistan (US, UK, European, and Gulf companies paying in USD/EUR/AED).

### 1. Verified sources and automation feasibility (as claimed)

| Source / Platform | Market coverage in Pakistan | Feasibility | Method / endpoint |
|---|---|---|---|
| LinkedIn Guest Search | Highest (90%+ of tech jobs) | Very High (no auth) | `https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=...&location=Pakistan` |
| Direct ATS boards (Greenhouse, Lever, Workable) | High (Motive, Careem, Devsinc, remote hubs) | Highest (free public JSON/MD APIs) | `boards-api.greenhouse.io`, `api.lever.co`, `apply.workable.com/<co>/jobs.md` |
| Remotive API | High for global remote | Highest | `https://remotive.com/api/remote-jobs?category=software-dev` |
| RemoteOK API | High for global remote | Highest | `https://remoteok.com/api` |
| Himalayas API | High for global remote | Highest | `https://himalayas.app/jobs/api` |
| WeWorkRemotely | Medium-high (remote tech) | High (public RSS) | `https://weworkremotely.com/categories/remote-programming-jobs.rss` |
| Indeed Pakistan | Moderate (local software houses, SMEs) | Medium (Cloudflare 403) | python-jobspy or an aggregator API like JSearch |
| Rozee.pk | Moderate (banks, telecoms, legacy IT) | Medium (WAF 403) | Headless browser (Playwright) or realistic session headers |
| Bayt / GulfTalent | High for UAE/KSA remote or relocation | Medium (HTML) | Public search URLs parsed with BeautifulSoup |
| JSearch (RapidAPI) | Aggregates LinkedIn, Indeed, Rozee | High (REST) | "software engineer in Pakistan" (free tier: 500 requests a month) |

### 2. Channels (as claimed)

- **Channel A, LinkedIn:** "Virtually every software company in Lahore, Karachi and Islamabad posts on LinkedIn." Use the public guest search API instead of logging in. Sample: `urllib.request` with a browser User-Agent on `.../seeMoreJobPostings/search?keywords=Software%20Engineer&location=Pakistan&start=0` returns HTML cards with title, company, location and apply URL. Pros: very fresh; catches local and "Remote in Pakistan" roles.
- **Channel B, ATS endpoints:**
  - Greenhouse `https://boards-api.greenhouse.io/v1/boards/<company_slug>/jobs`. Examples given: Motive, Careem, Educative, S&P Global, many US startups hiring in Pakistan.
  - Workable `https://apply.workable.com/<company_slug>/jobs.md` (native Markdown) or API. Examples given: Devsinc, Confiz, Folio3, VentureDive.
  - Lever `https://api.lever.co/v0/postings/<company_slug>?mode=json`. Examples: regional startups, fintech scale-ups.
  - Custom portals: Systems Limited (careers.systemsltd.com), Arbisoft (careers.arbisoft.com), 10Pearls (10pearls.com/careers), Contour Software (contour-software.com/careers): "simple periodic scrapers".
- **Channel C, international remote feeds:** Remotive (JSON with direct apply links and salary bands), Himalayas (filterable stacks and geographic eligibility: Worldwide, APAC, EMEA), RemoteOK (tags like python, react, golang), WeWorkRemotely RSS (feedparser).
- **Channel D, local platforms:** Rozee.pk for banks (HBL, Meezan, MCB), telecoms (Jazz, Zong, Telenor) and legacy IT; raw HTTP gets 403, so Playwright or an aggregator. Indeed Pakistan: good junior-to-mid volume, Cloudflare-protected; python-jobspy or Google Jobs / JSearch.

## Part B: what Claude checked (24 Nov 2026)

**Network note:** both the cloud container and bitbyte's device VM refused direct `curl` to every host (proxy allowlist), so checks were made through a web-fetch tool. The list below is only what that tool loaded.

| Check | Result |
|---|---|
| WeWorkRemotely RSS | Loaded, RSS 2.0. Examples: "A.Team: Senior Independent Software Developer ($90-$170/hr)", "Custom Mechanical Solutions: Quality and Reliability Engineer" |
| `apply.workable.com/devsinc-17/jobs.md` | Loaded, Markdown index, "This company has 36 open positions"; locations Islamabad, Lahore, Riyadh. Lists departments, not job titles |
| `apply.workable.com/10pearls/jobs.md` | Loaded, empty jobs table, "Last updated: 2026-09-04" |
| Greenhouse `careem` | Loaded JSON, 15 jobs, 6 in Pakistan (Karachi x4, Lahore x1, Karachi+Lahore x1). Example: "Software Engineer II - Backend, NextGen Engineering" (Lahore) |
| Lever `educative` | Loaded JSON. Verified postings in Lahore (Community Manager, Content Marketing Associate) and one in Bellevue, WA. Total and PK count not verified |
| Himalayas `/jobs/api` | Loaded JSON, totalCount 120,137, limit 20, cursor pagination (offset deprecated) |
| LinkedIn guest search, Rozee, Bayt, S&P Global Greenhouse, Confiz/Folio3/VentureDive Workable, JSearch quota | Not checked (blocked or not attempted) |

**Disagreements with earlier research (22 Nov notes):**
- Educative is on **Lever**, not Greenhouse (verified above).
- Folio3 had no feed and VentureDive is on **JazzHR** (`venturedive.applytojob.com`) in our notes, not Workable.
- Systems Ltd uses **SAP SuccessFactors** per our notes, not a simple careers page feed.
- "LinkedIn 90%+ of tech jobs" has no source.
- JSearch "500 requests a month" is unconfirmed; our notes found the free quota unstated (jobspipe.dev).
- Rozee via Playwright or "realistic session headers" was against the old no-circumvention rule. bitbyte removed that rule the same night (see `research/DECISIONS.md`).

## Part C: what went into the PRD (v0.6, later v0.7)

WeWorkRemotely RSS; Workable `jobs.md`; JSearch as an optional keyed source; Bayt via JobSpy; GulfTalent and the Systems, Arbisoft and Contour career pages; LinkedIn guest search only through the JobSpy adapter; watchlist corrections (Educative on Lever, 10Pearls empty, Confiz and S&P Global to verify); backlog 018. Rozee via Playwright came in v0.7.
