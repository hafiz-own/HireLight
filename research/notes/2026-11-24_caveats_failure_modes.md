# Real-world caveats, failure modes and hidden blockers: bitbyte's report and Claude's verification (24 Nov 2026)

Part A is the report bitbyte pasted on 24 Nov 2026 (02:04 PKT), kept close to verbatim (diagrams simplified to text). Part B is Claude's verification. Part C is what went into the PRD.

## Part A: the report as pasted

### Executive summary

Building job automation looks simple (scrape -> filter -> apply), but production hits non-obvious failure modes: TLS-level anti-bot protection, silent shadowbans, data pollution (ghost jobs, timezone mismatch) and multi-step ATS authentication walls. The report says it compiles lessons from GitHub issues of JobSpy, AIHawk, Crawl4AI and browser-use, plus newer libraries.

### 1. Network and anti-bot: why scrapers fail

Flow: your Python script sends a raw TLS ClientHello -> Cloudflare / Akamai / DataDome WAF. JA3/JA4 fingerprint mismatch -> 403. Datacenter IP range (AWS/DO) -> Cloudflare Turnstile challenge. More than 2 requests/sec on Glassdoor -> temporary IP ban. Success only with curl_cffi, Crawl4AI or a residential IP.

**1.1 TLS fingerprint trap (JA3/JA4).** A realistic User-Agent is not enough. WAFs (Cloudflare on Indeed and Rozee, Akamai on Glassdoor) check the TLS handshake signature and HTTP/2 SETTINGS frames before reading headers. `urllib`, `requests` and `aiohttp` use Python's OpenSSL, which has a recognisable bot fingerprint, so they get an immediate 403 (as in "our direct test against Indeed PK and Rozee"). Community solution: "JobSpy relies directly on curl_cffi" (binding for curl-impersonate, mimics Chrome 120+ cipher suites, TLS extensions, HTTP/2 settings). Custom scrapers must use curl_cffi or a modern headless crawler.

**1.2 Datacenter vs residential IPs.** Hosting on AWS EC2, DigitalOcean, Hetzner or GCP gets blocked almost at once by LinkedIn, Glassdoor and Indeed (real-time ASN blocklists). Running locally on a Pakistani residential connection (PTCL, Nayatel, StormFiber, Transworld) is an advantage: high trust. Caveat: more than ~30 requests/min from home without throttling gets a 24-hour 429 lock.

**1.3 LinkedIn guest API throttling.** `/jobs-guest/jobs/api/seeMoreJobPostings/search` needs no auth but rate-limits hard: maximum burst ~25-50 paginated queries; beyond that a 429 lasting 60 seconds to 15 minutes. Fix: jittered sleep (e.g. `random.uniform(3.5, 7.2)` seconds) between pages, batches of 10-25 jobs per run.

### 2. Data quality traps

**2.1 Ghost jobs and perpetual reposts.** Claim: 30%-45% of tech postings on LinkedIn and Indeed are ghost jobs (kept open to build pools, signal growth, or forgotten). Red flag: "Reposted 2 days ago" on LinkedIn while the ATS requisition has been open 9 months. Defence: (1) check whether the job exists on the company's own career page/ATS; if on LinkedIn but missing from Greenhouse/Workable, it is "almost certainly stale or closed"; (2) store `first_seen_at` vs `posted_at`; a job that disappears and reappears with a new ID every 30 days from the same company is a persistent repost.

**2.2 The "Remote Pakistan" illusion.** "Remote" + worldwide/Pakistan targeting, but buried in the description: "Must be authorized to work in the US without sponsorship", "Must overlap 100% with US Pacific Time", "Only candidates residing in EU/UK". A title/location filter is not enough; run an entity extractor (regex or small local LLM) over the description for timezone and nationality/visa constraints.

**2.3 Staffing agency spam.** Agencies and spam bots re-upload legitimate postings under generic titles ("Urgent Requirement: Senior Fullstack Engineer") without naming the client. Defence: blacklist known agencies, prefer direct company boards.

**2.4 Cross-board dedupe.** Same role on LinkedIn, Indeed PK, Rozee and the career site with different titles ("Senior Python Engineer (Lahore / Remote)", "Sr. Software Engineer - Python / Django", "Python Developer - Senior Level"). Fix: normalise company names (lowercase, strip "Pvt Ltd", "Inc", "Limited"); fuzzy title match (Jaro-Winkler or Levenshtein >= 0.85) within the same normalised company.

### 3. Auto-apply pitfalls

Diagram: fully autonomous bot (AIHawk) -> rapid Easy Apply -> platform telemetry -> silent shadowban (recruiter sees spam) or account checkpoint/ban. Smart hybrid (JobSpy + ATS + autofill) -> pre-screened, deduped -> human review / one-click fill -> direct ATS submission ("10x higher callback rate").

**3.1 LinkedIn shadowban and bot detection.** Claim: LinkedIn client-side telemetry (internally "Castle" and "Shield") tracks pointer trajectory, tab focus and keystroke timing. When flagged, it keeps showing "Application Sent" but routes the application to a hidden "Archived / Spam" filter in LinkedIn Recruiter.

**3.2 Workday authentication wall.** `*.myworkdayjobs.com` has no unified login: each company needs its own account, email verification and an ~8-page form with dynamic widgets. Claim: autonomous scripts break on more than 80% of attempts; use assisted autofill (Simplify) instead.

**3.3 Knockout questions.** Mandatory screening questions (UK work authorisation, expected salary in USD). If an LLM answers wrongly (hallucinated "Yes" to visa, out-of-band salary), the ATS auto-rejects without a recruiter.

### 4. Open-source tools named

- **browser-use** (claim ~120,000 stars): LLMs driving a real browser with visual perception and DOM parsing; handles dynamic forms; best for supervised form filling.
- **Crawl4AI** (claim ~87,000 stars): async AI crawler, "engineered to evade" Cloudflare/Akamai, renders JS, outputs clean Markdown or JSON; suggested for Rozee, Systems, Arbisoft.
- **curl_cffi**: binding for curl-impersonate; Chrome-identical TLS and HTTP/2 without a browser.

### 5. Proposed pipeline

1. Ingestion: JobSpy (LinkedIn PK, Indeed PK, Glassdoor via curl_cffi); ATS JSON (Greenhouse, Lever, Workable); remote APIs (Remotive, Himalayas, RemoteOK); Crawl4AI for protected local portals (Rozee).
2. Cleansing: dedupe (company normalisation + fuzzy title), ghost-job filter (cross-reference ATS), requirement parser (US/EU-only timezone and visa).
3. SQLite state: NEW -> NOTIFIED -> REVIEWED -> APPLIED.
4. Telegram/Discord push with apply link and match score.
5. Safe apply: one-click autofill (Simplify / FormFilla); no LinkedIn account risk.

### 6. Checklist (as pasted)

| Risk | Severity | Mitigation |
|---|---|---|
| TLS fingerprinting (403) | Critical | curl_cffi or crawl4ai instead of requests/urllib |
| Datacenter IP block | High | Run locally on a residential network; no cheap VPS |
| LinkedIn guest API 429 | Medium | Random sleep 3-7 s, batches of 25 per run |
| LinkedIn Easy Apply shadowban | Critical | Never run autonomous bots on your main LinkedIn account |
| Workday multi-accounts | High | No autonomous bots on Workday; browser autofill |
| Ghost jobs and reposts | High | Cross-check against company ATS portals |
| Misleading "Remote" | High | LLM/regex extraction of US/EU residency or timezone requirements |
| Cross-board duplicates | Medium | Fuzzy company + title match in SQLite |

## Part B: verification (24 Nov 2026, GitHub pages via web-fetch)

| Claim | Check | Result |
|---|---|---|
| "JobSpy relies directly on curl_cffi" | JobSpy `pyproject.toml` | **True.** Dependencies: `requests>=2.31.0`, `beautifulsoup4>=4.12.2`, `pandas>=2.1.2`, `pydantic>=2.3.0`, `curl_cffi>=0.16.2`, `markdownify>=1.1.0`. No tls-client |
| LinkedIn guest burst 25-50 queries, 429 for 60 s to 15 min | JobSpy README | Partly. README: "LinkedIn rate limits bursts of requests with a 429, which clears within about a minute. Use proxies for larger searches." No page count given |
| Glassdoor bans above 2 req/s | JobSpy README | True: "Glassdoor rate limits above about 2 requests a second." Also: "Indeed is the best scraper currently with no rate limiting" |
| curl_cffi mimics Chrome TLS/JA3 + HTTP/2 | Repo page | True. Now at **lexiforest/curl_cffi** (yifeikong URL serves it), 6.8k stars, MIT. "`curl_cffi` can impersonate browsers' TLS/JA3 and HTTP/2 fingerprints"; `impersonate="chrome"` |
| browser-use ~120k stars | Repo page | 121.8k, MIT. "The open-source browser agent. Give it a task and the model does it in a real browser by writing Python: one persistent REPL ... raw Chrome DevTools Protocol" |
| Crawl4AI ~87k stars, "engineered to evade Cloudflare/Akamai" | Repo page | 84.6k, Apache-2.0. README: "turns any website into clean, LLM-ready Markdown". Has "Stealth mode: `enable_stealth`, and an undetected-browser adapter for sites that detect automation." Does **not** name Cloudflare or Akamai; "bot walls: handled automatically" is said of the **paid Crawl4AI Cloud**, not the open-source library |
| 30-45% of tech postings are ghost jobs | none | **No source given; not verified** |
| LinkedIn "Castle"/"Shield" telemetry, silent shadowban to Recruiter spam | none | **No source given; not verified.** Irrelevant to us: we never use a LinkedIn account |
| Workday bots fail on >80% of attempts; per-company accounts | none | Per-company Workday accounts match common experience; the 80% figure has **no source** |
| "10x higher callback rate" for the hybrid stack | none | **No source.** Our sourced figure: Huntr, tailored 5.75% vs generic 2.68% |
| Residential IP advantage; cloud ASN blocks | consistent with our 22 Nov notes (Rozee blocks datacenter IPs; research proxy got 403s everywhere) | Plausible; matches our "run from the home connection" rule |

## Part C: what went into the PRD (v0.9)

- F2.2 fuzzy dedupe: normalised company + title similarity >= 0.85 (rapidfuzz), direct ATS copy wins as the canonical record.
- F2.11 JobSpy: jittered 3.5-7 s delays, small batches; README rate-limit facts recorded.
- F2.12 fetcher tiers: plain requests -> curl_cffi `impersonate="chrome"` (already installed with JobSpy) -> Playwright. Crawl4AI and its stealth mode noted as a candidate, not adopted (bitbyte chose Playwright for now).
- New F2.13 freshness and ghost-job signals; new F2.14 staffing-agency flag.
- F3.1 eligibility knockouts: work authorisation, residency and timezone-overlap requirements (regex first, then LLM).
- F6.4 screening-question rule: never pre-fill visa, work-authorisation, salary, notice-period or relocation answers unless they are confirmed profile facts or preferences. Workday jobs: handoff only.
- Data model: freshness fields and flags on `JobPosting`; eligibility on `Knockouts`.
- Risks: ghost jobs, misleading "remote", agency spam, cloud IPs.
- Prior art: browser-use (candidate for supervised form fill, Phase 3), Crawl4AI, curl_cffi.
- Backlog 020 data quality.
- Not taken: Discord, FormFilla/Simplify integration, autonomous applying.
