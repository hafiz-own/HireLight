# Component 3: Job scout

| | |
|---|---|
| Status | Draft v1.0 for review (3 Dec 2026) |
| Build step | 4 |
| Depends on | Foundation, Profile vault (or `profile.json`) |
| Agent shape | Recommended: source adapters, dedupe and pre-score as plain Python; triage as an agent (deep agent if it plans multi-source searches). Decide at the start of the cycle |

## 1. Purpose

Find real, current jobs that fit the user, from as many sources as possible, clean them up, triage them against the profile, and store them, so the user can see every role and choose which to pursue.

## 2. What it does

1. **Search** every enabled source with queries built from the profile: target roles and skills, city from the profile (Lahore for bitbyte), remote, experience level from the profile.
2. **Normalise** into `JobPosting` with `source` and `source_url`.
3. **Dedupe** by URL, then fuzzy match (company + city + title similarity); the company's own ATS copy wins.
4. **Parse** each job into `JobRequirements` (must-haves, nice-to-haves, knockouts, apply method).
5. **Pre-score** deterministically (keyword and skill overlap, title match; no LLM), then **triage** with the LLM: score 0 to 100, matched, missing, one-line reason, flags.
6. **Store** jobs and triage results; keep freshness (posted, first seen, last seen, reposts).
7. **Show all roles**: knockouts and low scores are flagged and sorted lower, not hidden, unless the user filters them out. The user chooses what to apply to.

Salary floor comes from settings and is **unset by default**; when set, jobs below it are flagged.

## 3. Standalone interface

```bash
uv run hirelight scout run [--source jobspy,mustakbil]   # search, dedupe, triage, store
uv run hirelight scout add --text job.txt                 # or --url <link>, or --chat-export chat.txt
uv run hirelight scout list [--min-score 60] [--remote] [--city Lahore] [--show-knocked-out]
uv run hirelight scout show <job_id>
uv run hirelight scout pick <job_id>                      # mark as chosen (shortlisted) for tailoring
uv run hirelight scout sources                            # enabled sources, last run, errors
uv run hirelight scout eval
```

Python API: `run(sources=None) -> ScoutReport`, `add_job(text|url|file) -> list[JobPosting]`, `list_jobs(filters) -> list[TriagedJob]`, `pick(job_id)`.

## 4. Sources in the first cycles

Pasted jobs (text, URL, file, WhatsApp chat export), JobSpy (LinkedIn guest search, Indeed Pakistan, Glassdoor, Bayt; Google is down per its FAQ), Mustakbil RSS, Himalayas and Remotive APIs. More sources come in later cycles: Rozee through the Playwright fetcher, company ATS watchlist (Greenhouse, Lever, Workable), WeWorkRemotely, Jobicy, RemoteOK, Telegram channels, Jobz.pk newspaper ads, optional WhatsApp watcher (wacli, read-only), JSearch. Appendix A keeps the full catalogue and the access notes from v0.11.

Shared fetcher with three tiers for public pages: `requests`, then `curl_cffi` (Chrome impersonation), then Playwright headless. Polite per-site delay, cache, 24 h backoff on repeated 429, proxy ladder in config (home IP, hotspot, Webshare free, ScraperAPI free). Notes: `research/notes/2026-11-24_free_proxies.md`, `research/notes/2026-11-24_caveats_failure_modes.md`.

## 5. Functional requirements

- JS-1 Must build search queries from the profile and preferences (roles, skills, city, remote, level).
- JS-2 Must normalise every source into `JobPosting` with `source` and `source_url`.
- JS-3 Must dedupe by URL and fuzzy match (`rapidfuzz`, title similarity >= 0.85 within the same normalised company and city).
- JS-4 Must parse `JobRequirements`, including eligibility knockouts (work authorisation, sponsorship, timezone overlap: regex first, LLM second).
- JS-5 Must compute a deterministic pre-score before any LLM call, and skip the LLM below a configurable threshold.
- JS-6 Must triage with score, matched, missing, reason and flags (knockout, repost, possibly stale, agency, anonymous, below salary floor).
- JS-7 Must keep freshness fields and repost counts.
- JS-8 Must show all stored roles with flags; filtering is the user's choice.
- JS-9 Must accept pasted jobs and WhatsApp chat exports (extract every job post, Roman Urdu and English, strip members' numbers that are not the recruiter's).
- JS-10 Must keep each source's rate limit and cache; a failing source never stops the run.
- JS-11 Must let the user pick jobs (shortlist) for the Tailor and Writer.
- JS-12 Should run on a schedule (from the CLI now, the Orchestrator later).

## 6. Specs

| Spec | Goal | Acceptance (summary) |
|---|---|---|
| `S-001-store-and-pasted` | Job store, pasted text / URL / file intake | A pasted JD becomes a stored `JobPosting` |
| `S-002-jobspy` | JobSpy adapter with caps, delays, backoff | Saved `scrape_jobs` DataFrame fixture maps correctly; no live calls in tests |
| `S-003-feeds` | Mustakbil RSS, Himalayas, Remotive adapters | Saved responses map correctly, attribution kept |
| `S-004-dedupe-freshness` | URL + fuzzy dedupe, freshness, repost and stale flags | The same job on three boards becomes one record with three URLs |
| `S-005-requirements-knockouts` | `JobRequirements` + eligibility knockouts | US-only "remote" fixtures are flagged |
| `S-006-prescore-triage` | Deterministic pre-score + LLM triage | Triage agrees with hand labels (thresholds below) |
| `S-007-chat-export` | WhatsApp export and pasted chat intake | Mixed fixture chat yields exactly the job posts |
| `S-008-fetcher-rozee` | Three-tier fetcher + Rozee adapter | Saved HTML fixtures parse; tier memory per site |
| `S-009-more-sources` | ATS watchlist, WWR, Jobicy, RemoteOK, Telegram channels | One fixture test per adapter |
| `S-010-eval` | Triage eval dataset + evaluators | Thresholds below |

`TriageResult` is added to `src/hirelight/contracts/` at version 1 by the Scout spec that first needs it (D31). `JobPosting` and `JobRequirements` already exist (F-003).

## 7. Judgment criteria and thresholds

- **Triage agreement:** on ~30 jobs hand-labelled by bitbyte (good / maybe / no), Spearman correlation >= 0.6 and no "no" job in the top 5.
- **Knockouts:** >= 0.9 recall on planted eligibility knockouts.
- **Dedupe:** >= 0.9 of duplicates merged on the three-board fixture, 0 false merges.
- **Freshness:** no expired job (past deadline) ranked in the top 10.
- **Robustness:** a source raising an error leaves the run complete with an error line.

## 8. Out of scope

Tailoring, writing, sending; any UI.

## 9. Open questions

- The ~30 hand-labelled jobs: bitbyte labels them during S-006 (needed for the eval).

---

## Appendix A. Source catalogue (carried over from PRD v0.11 section 7)

"Phase" here means: 1 = the first Job scout cycles (S-002 to S-004), 2 = later scout cycles. The full register with status and decisions is `research/RESOURCES.md`.

| Source | Access | Rules to follow | Phase |
|---|---|---|---|
| Mustakbil RSS (`rss.mustakbil.com/jobs-rss?c=...`) | RSS 2.0, lenient parser (feedparser) | Polite rate, keep link; ToS still to check | 1 |
| Himalayas API | Keyless JSON (`/jobs/api/search`, `worldwide`, `country`) | Credit Himalayas, use its apply link, no redistribution | 1 |
| User-pasted job (text, URL, image) | Paste / upload | Any site, since the user brings it | 1 |
| Jobicy API | Keyless JSON (`geo=anywhere`, `apac`) | Poll at most hourly, keep URL and attribution | 2 |
| Remotive API | Keyless JSON | Max 4 fetches a day, link back, no redistribution | 2 |
| RemoteOK API | JSON (`remoteok.com/api`, tags like python, react) | Visible link back | 2 |
| WeWorkRemotely | RSS 2.0 (`weworkremotely.com/categories/remote-programming-jobs.rss`, verified 24 Nov 2026), feedparser | Keep link and attribution; poll at most hourly | 2 |
| JSearch (RapidAPI) | REST API key; aggregates Google Jobs listings (LinkedIn, Indeed, Rozee and others) | Free tier quota to confirm (bitbyte's note: 500 requests a month); key in `.env`; optional | 2 (optional, needs key) |
| Bayt (Gulf + Pakistan) | Via the JobSpy adapter (F2.11) | Same caps as JobSpy | 2 |
| GulfTalent | Public search pages, HTML; Playwright if blocked | Polite rate | 2 |
| Company ATS watchlist (Greenhouse, Lever, Ashby, Workable) | Keyless per-company JSON: `boards-api.greenhouse.io/v1/boards/<slug>/jobs`, `api.lever.co/v0/postings/<slug>?mode=json`; Workable also serves Markdown at `apply.workable.com/<slug>/jobs.md` (verified 24 Nov 2026 for `devsinc-17`: 36 open roles, Pakistan + Riyadh) | Read-only; apply on the employer's site | 2 |
| Company career pages without an ATS feed (Systems careers.systemsltd.com, Arbisoft careers.arbisoft.com, Contour contour-software.com/careers) | Small periodic scraper per site, slow rate; Playwright for JS-only pages (Arbisoft's Hirestream) | Polite rate | 2 |
| Rozee.pk | **Playwright headless browser** (shared browser fetcher, F2.12): search and job pages, slow rate. Plain requests get a WAF 403 | Polite rate; run from the home connection; no login | 2 |
| Jobz.pk newspaper ads | HTML + image, vision model or OCR | robots allows all; government ads apply offline | 2 |
| Tavily search (`site:` queries) | Free 1,000 credits a month | Fetching the result page follows that site's rules | 2 |
| WhatsApp groups and Channels | Phase 1: user pastes or shares a post, or drops a WhatsApp "Export chat" .txt file; the agent extracts every job post from it | No official API reads groups a user joined (Cloud API groups are business-created, max 8 members). Unofficial linked-device clients (wacli, whatsapp-web.js, Baileys) break WhatsApp's terms and risk the number being banned, so they are opt-in only, read-only, never default | 1 (export/paste), 2 (optional wacli read-only, user's own risk) |
| Telegram channels and groups | A bot the user adds to a group/channel receives posts; public channels readable via Telethon on the user's own api_id or the `t.me/s/<name>` web preview | Allowed by Telegram API terms; respect FloodWait; terms forbid using the data to train AI models | 2 |
| Facebook groups | Paste, share or screenshot (vision model) | Groups API removed April 2024; logged-in scraping breaks Meta terms | 1 (paste) |
| LinkedIn "we're hiring, send CV to" posts | Paste only; agent drafts the email | No feed API; scraping banned | 1 (paste) |
| Reddit r/PakistanTechJobs, r/developersPak | Reddit Data API with PRAW, **only if Reddit approves an API application** (self-service keys ended 11 Nov 2025; new public access requests closed 31 Oct 2026; public Data API closing March 2027, per TechCrunch). Fallback: user forwards posts to the bot | Approval needed; 100 queries/min per client; no-login `.json` reportedly shut | 1 (forward), 2 (API if approved) |
| Discord dev servers | Bot added by a server admin, Message Content intent | Intent needs review only above 10,000 users | 2 (optional) |
| Pakistani company watchlist | Greenhouse: `careem`, `gomotive`, `speechify`; Lever: `educative`, Smart Working Solutions; Workable: `devsinc-17`, `remotebase`, `10pearls` (board empty since Sep 2026), `pakistan-single-window`, Confiz (slug to verify); to verify: S&P Global (bitbyte's list says Greenhouse). Checked 24 Nov 2026: Careem Greenhouse 15 jobs, 6 in Karachi/Lahore; Educative is on Lever (not Greenhouse); JazzHR: VentureDive, Carbonteq (HTML); Hirestream (Arbisoft) is JS-only. No feed: Systems (SAP SuccessFactors), Daraz, NetSol, Folio3, Afiniti, Tkxel (posts on Rozee), Securiti (on Veeam careers) | Read-only boards; apply on the employer's site (Motive's form asks for CNIC: user fills it) | 2 (seed list in Phase 1 config) |
| Wellfound Pakistan startups | `/location/pakistan-asia` and sitemap; Playwright if blocked | Polite rate; no login | 2 |
| Glassdoor PK | Via the JobSpy adapter (F2.11) | Same caps as JobSpy | 2 |
| Hired.pk, Qureos | HTML; Playwright if blocked | Carry more tech roles than general boards; polite rate | 2 |
| PUCIT career-opportunities (WordPress) | Category RSS feed (`/category/career-opportunities/feed/`, untested) | University posts, 100+ pages | 2 |
| Turing, Arc.dev, Toptal | Profile and vetting platforms, no job feed | The agent can only help with profile and test prep | n/a |
| JobSpy (`python-jobspy`): LinkedIn guest search (`/jobs-guest/jobs/api/seeMoreJobPostings/search`), Indeed (Pakistan), Glassdoor, Bayt and others in one call (its Google Jobs scraper is currently unavailable, per the JobSpy FAQ, checked 24 Nov 2026). Also ships an MCP server, `mcp-jobspy`, which the agent could load with `MCPAdapter` (Lab 7). LinkedIn is the biggest single source of Pakistani tech jobs, so this is the main way to cover it | Normal source, on by default. Guest access only (no login, no accounts), capped searches, listings only | Expect 429 rate limits: back off; proxies allowed later if needed (config). Applying is a handoff pack (see Apply and track) | 1 |
| LinkedIn, Indeed (anything needing a login: Easy Apply, messaging, profile) | Not built in v1. Since D18 a user may add such a connector themselves; any submit still needs approval | User's own account and risk | later |
| NJP, FPSC, PPSC, NTS | Paste or Jobz.pk, then remind | Portal automation not planned (see open question) | 2 |

LinkedIn guest search goes through the JobSpy adapter only (it calls the same endpoint), so there is one place that enforces the caps. No separate LinkedIn scraper.

Every source is an adapter that returns `list[JobPosting]` and stores `source` and `source_url`.
