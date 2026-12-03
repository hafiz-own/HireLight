# PRD: Rizzume

| | |
|---|---|
| Status | Draft v0.11 for review (v0.11: built with LangChain Deep Agents (`create_deep_agent`) with Scout/Tailor/Reviewer subagents from the start; project moved to Lab 10, Phase 1 = Lab 10 demo on 7 Dec 2026) (v0.10: F2.15 proxy ladder from the free-proxy research) (v0.9: caveats review merged: fuzzy dedupe, freshness and ghost-job signals, agency flag, eligibility knockouts, screening-question rule, curl_cffi tier) (v0.8: prior-art review merged: JobSpy Google Jobs is down, deterministic ATS pre-score, Gmail reply tracking, mcp-jobspy option, section 16 prior art) (v0.7: bitbyte removed the "respect blocks" rule: public listings may be fetched past bot blocks (Playwright first); only the user's accounts stay off-limits; JobSpy is a normal source) (v0.6: bitbyte's source map merged: WeWorkRemotely RSS, Workable jobs.md, JSearch, Bayt/GulfTalent, company career pages, LinkedIn guest search via JobSpy) (v0.5: JobSpy added as an opt-in listing source, F2.11) (v0.4: moved to Lab 9, phases re-mapped to Labs 9 to 11) (v0.2: chat-group and Pakistani tech sources; v0.3: Telegram bot as the main interface, apply channels, LinkedIn links, more companies, Reddit access) |
| Owner | Lab instructor (PUCIT Agentic AI Lab) |
| Date | 22 Nov 2026 |
| Based on | `research/Pakistan job agent feasibility.md` |
| Name | **Rizzume** ("gives your resume rizz"), chosen by bitbyte 2 Dec 2026 (D16). Formerly the working name Rizzume. |

## 1. Summary

Rizzume is a personal AI assistant that helps a Pakistani student or fresh graduate find relevant jobs, tailor an honest CV and cover letter for each one, and apply. The user stays in control: the agent prepares everything and sends an application **only after the user approves it**. Where a site does not allow automation (LinkedIn, Indeed, Rozee login, government portals), the agent prepares the documents and hands the final step to the user with a link.

**The user lives in Telegram.** The agent runs in the background, collects and scores jobs, and prepares the tailored CV and message for each good match. It then sends a job card to the user's own Telegram bot. The user reviews it and taps **Apply**, **Edit** or **Skip**. For email jobs, Apply sends the application from the user's Gmail right away. For every other channel, Apply delivers a ready pack (PDF, cover letter, answers, apply link) so the final submit takes under a minute.

It is also a teaching project. It grows with the course: each remaining lab adds one capability, built with spec-driven development in Claude Code.

## 2. Problem

- Jobs for Pakistani graduates are scattered across Rozee, Mustakbil, Jobz.pk newspaper ads, government portals, company career pages, WhatsApp and Facebook groups, and remote boards. Checking them all daily is tedious.
- Students send one generic CV everywhere. Tailored CVs get about twice the interview rate (Huntr data: 5.75% vs 2.68%), but tailoring by hand takes time.
- Existing AI "auto-apply" tools are US-focused, spray low-quality applications, get accounts banned, and invent skills on CVs. No tool serves Pakistani jobseekers. RozeeGPT serves employers.

## 3. Users

- **Primary:** BS CS / IT students in their final year and fresh graduates in Pakistan, looking for internships, entry-level local jobs, and remote roles open to Pakistan.
- **Secondary:** the lab class itself, as builders. Each student runs their own copy with their own keys and data.

## 4. Goals and non-goals

**Goals**

1. Collect jobs daily from permitted Pakistani and remote sources, plus jobs the user pastes.
2. Rank jobs against the user's verified profile, with hard filters (location, remote, experience, deadline).
3. Produce a tailored, ATS-safe CV (PDF) and cover letter per job with **zero invented claims**.
4. Send email applications after one approval, and prepare handoffs for every other channel.
5. Track every job and application in one place.
6. Show students how course topics (tools, memory, middleware, HITL, RAG, multi-agent, evals, deployment) combine into a real product.

**Non-goals**

- Fully autonomous applying with no human approval.
- Any use of the user's personal accounts (LinkedIn, Indeed, Rozee, Mustakbil, WhatsApp beyond the opt-in read-only wacli watcher), or government portals.
- Scraping behind logins.
- A public job board that republishes other sites' listings.
- Writing skills or experience the user does not have.
- Paid APIs or paid models.

## 5. Principles

1. **Copilot, not autopilot.** The agent does the work; the human approves anything that leaves the machine.
2. **Honest by construction.** Every CV and cover-letter claim traces back to a fact the user confirmed.
3. **Public listings, never the user's accounts.** Any public job listing may be read, including past bot blocks (realistic headers, then a Playwright headless browser). Nothing ever logs in as the user or touches their accounts. Keep a polite rate per site and store `source` and `source_url` on every job.
4. **Quality over volume.** Apply to fewer, better-matched jobs. Default daily cap on sends.
5. **Private by default.** Local storage, PII masked in logs, delete on request.

## 6. User journeys

**J1. Onboarding.** The user runs `rizzume setup` and gives their existing CV (PDF). The agent extracts it into a profile of small facts (education, projects, skills, experience bullets, contact details). The user reviews each fact and marks it confirmed, edits it, or deletes it. They also set preferences: cities, remote yes/no, roles, minimum salary (optional), daily send cap.

**J2. Job alerts in Telegram.** Several times a day (or on demand with `/jobs`), the agent pulls new jobs from the sources, removes duplicates, filters out knockouts (wrong city, too senior, expired deadline) and scores the rest. For each job above the user's threshold it prepares the tailored CV and message, then sends a **job card** to the user's Telegram bot: title, company, city, score, why it matches, gaps, source link, apply channel, and buttons **[Review] [Skip]**.

**J3. Feed it anything.** The user forwards to the bot: a WhatsApp "Export chat" .txt, a single post, a Telegram post, a screenshot or flyer, a LinkedIn link with the job text, or a newspaper ad photo. The agent extracts every job in it, scores them and sends cards for the good ones.

**J4. Review and Apply (email jobs).** Tapping Review shows the tailored CV PDF, the changes against the master CV, missing requirements (gaps, never written into the CV), and the email draft. Buttons: **[Apply] [Edit] [Skip]**. Apply sends the email with the PDF from the user's Gmail and logs it: done. Edit lets the user change the text in chat, then shows the card again. Skip records why (optional) so ranking improves.

**J5. Review and Apply (form, job board, LinkedIn jobs).** Same review, but Apply sends a **handoff pack**: PDF, cover letter, ready answers to common questions, and the apply link. Optionally (later phase) a local Playwright helper opens the form on the user's laptop and pre-fills it; the user clicks the employer's own Submit. The bot then asks "Applied?" **[Yes] [Not yet]**.

**J8. LinkedIn links.** Many chat posts are just LinkedIn links. The agent collects every LinkedIn link it finds into a **"needs your click"** list. It never fetches LinkedIn itself. The user opens the link, copies the job text (or, later, taps a "Send to Rizzume" browser bookmarklet on the page they are viewing) and forwards it; from there it is a normal job.

**J6. Government job.** The agent shows the post, eligibility, deadline, fee and required documents, adds a reminder, and links to the official portal. It never fills the portal.

**J7. Track.** `/status` in the bot (or `rizzume status` in the CLI) lists jobs by state: new, shortlisted, tailored, applied, interview, rejected, with dates.

## 7. Job sources (v1 scope)

The full register of every source, API, tool and reference found so far, with status and decision, is `research/RESOURCES.md`.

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
| JobSpy (`python-jobspy`): LinkedIn guest search (`/jobs-guest/jobs/api/seeMoreJobPostings/search`), Indeed (Pakistan), Glassdoor, Bayt and others in one call (its Google Jobs scraper is currently unavailable, per the JobSpy FAQ, checked 24 Nov 2026). Also ships an MCP server, `mcp-jobspy`, which the agent could load with `MCPAdapter` (Lab 7). LinkedIn is the biggest single source of Pakistani tech jobs, so this is the main way to cover it | Normal source, on by default. Guest access only (no login, no accounts), capped searches, listings only | Expect 429 rate limits: back off; proxies allowed later if needed (config). Applying stays manual (7b) because it needs a personal account | 1 |
| LinkedIn, Indeed (anything needing a login: Easy Apply, messaging, profile) | **Never automated**; paste still works | Needs the user's personal account | n/a |
| NJP, FPSC, PPSC, NTS | Paste or Jobz.pk, then remind | No portal automation | 2 |

LinkedIn guest search goes through the JobSpy adapter only (it calls the same endpoint), so there is one place that enforces the caps. No separate LinkedIn scraper.

Every source is an adapter that returns `list[JobPosting]` and stores `source` and `source_url`.

### 7b. Apply channels: what the Apply button does

| Channel | Apply button does | Human step left | Why |
|---|---|---|---|
| Email ("send CV to ...") | Sends from the user's Gmail (`gmail.send`) with the tailored PDF | None after the tap | The only channel a job seeker can automate legally end to end |
| ATS forms (Greenhouse, Lever, Workable, JazzHR, SuccessFactors, Hirestream) | Sends the handoff pack and the apply link; later, a local Playwright helper pre-fills the form | User checks the form, solves any CAPTCHA, clicks the employer's Submit | Submitting through ATS APIs needs the employer's secret key |
| Job boards (Rozee, Mustakbil, BrightSpyre) | Handoff pack + link | User logs in and applies | Login required; no candidate API |
| LinkedIn, Indeed, Glassdoor | Handoff pack + link | User applies on the site | Applying needs the user's personal account |
| WhatsApp / Facebook "DM me your CV" | Drafts the message and attaches the PDF for the user to send | User sends from their own WhatsApp | No legal sending API for personal chats |
| Government (NJP, FPSC, PPSC, NTS) | Checklist, deadline reminder, link | Everything on the portal | CNIC, PAK-ID, fee payment |

## 8. Functional requirements

IDs are used in specs. "Must" is required for that phase; "Should" can slip.

### F1. Profile (verified facts)

- F1.1 Must parse a PDF CV (pypdf) into a `CandidateProfile` of atomic `Fact`s using structured output.
- F1.2 Must let the user confirm, edit or delete each fact. Only confirmed facts are usable for tailoring.
- F1.3 Must store the profile in the long-term store, per user, and survive restarts.
- F1.4 Must store preferences (cities, remote, roles, seniority, daily send cap, optional fields like photo/CNIC off by default).
- F1.5 Should support adding facts later in chat ("I finished a Docker course").

### F2. Job intake

- F2.1 Must normalise all sources into one `JobPosting` model.
- F2.2 Must dedupe by URL, then by fuzzy match: normalise company names (lowercase, strip "Pvt Ltd", "(Private) Limited", "Inc", punctuation) and treat two jobs from the same normalised company and city as one when title similarity is at least 0.85 (`rapidfuzz`). The copy from the company's own ATS or career page wins as the canonical record; the others are kept as extra `source_url`s.
- F2.3 Must accept pasted text or URL; for a URL from a permitted source, fetch it, otherwise ask the user to paste the text.
- F2.4 Should accept an image of a newspaper ad and extract the job with a vision-capable model.
- F2.6 Must ingest chat posts: pasted text, a WhatsApp "Export chat" .txt, or a forwarded Telegram post. Split into messages, keep only job posts, extract each into `JobPosting` (Roman Urdu and English), strip group members' names and numbers that are not the recruiter contact, and dedupe across groups.
- F2.7 Should accept screenshots or flyers (Facebook, WhatsApp images) via a vision-capable model.
- F2.8 Should read Telegram channels the user chooses (bot or user client on the user's own credentials).
- F2.5 Must respect each source's rate limit and cache responses.
- F2.10 Should offer an **opt-in WhatsApp watcher** built on wacli (whatsmeow linked device) in `--read-only` mode. It reads only an allowlist of group names from config, syncs new posts into local SQLite, and feeds them to intake (F2.6). It never sends, is off by default, and shows a ban-risk warning when enabled (unofficial clients break WhatsApp's terms). A WhatsApp Web browser extension and whatsapp-web.js were considered; wacli is preferred because it does not depend on an open tab or page layout, and whatsapp-web.js is the most detectable.
- F2.11 Must offer a **JobSpy source** (`python-jobspy`, `scrape_jobs`), on by default: search terms and city from the profile, sites from config (default LinkedIn + Indeed Pakistan, plus Glassdoor and Bayt; not Google, which JobSpy reports as unavailable), per-site result cap and runs per day in config (defaults 25 and 3), no login. Proxies come from the proxy ladder (F2.15), unused by default. Results map into `JobPosting` with `source="jobspy:<site>"` and the original URL, then go through normal dedupe and scoring. Waits a random 3.5 to 7 seconds between site calls and keeps batches small (JobSpy's README: LinkedIn 429s "clear within about a minute"; Glassdoor limits above about 2 requests a second; Indeed has no rate limiting). A repeated 429 pauses that site for 24 hours. It never applies: LinkedIn/Indeed jobs still get the handoff pack (7b).
- F2.12 Must offer a **shared fetcher with three tiers** for public pages: (1) plain `requests`; (2) on a 403, `curl_cffi` with `impersonate="chrome"`, which copies Chrome's TLS (JA3/JA4) and HTTP/2 fingerprint without a browser (already installed as a JobSpy dependency); (3) if still blocked or the page needs JavaScript, Playwright headless Chromium with a realistic user agent and viewport. Every tier has a polite per-site delay, a cache, and no login ever. Remembers which tier worked per site. First user: the Rozee adapter. (Crawl4AI, with its stealth mode and Markdown output, is a candidate replacement for tier 3; not adopted for now.)
- F2.13 Must track **freshness**: store `posted_at`, `first_seen_at`, `last_seen_at` and `repost_count`. Flag a job as a repost when the same company and fuzzy title reappear under a new id within 60 days, and as "possibly stale" when the company is on the ATS watchlist but the job is missing from its ATS board. Cards show the job's age and these flags; flagged jobs rank lower.
- F2.15 Should offer a **proxy ladder** in config, used only when a site keeps returning 429 or 403 after backoff: (1) home connection, no proxy (default); (2) a second network such as a mobile hotspot; (3) Webshare's free 10 datacenter proxies (1GB/month); (4) ScraperAPI's free 1,000 monthly credits for the hardest pages only. Per-site policy, a health check at start, drop a proxy after two failures, log which pool served each request. Never route Gmail, Telegram or LLM traffic through a proxy. Never use public proxy lists or free "residential" proxy networks (unreliable, can tamper with traffic, and often built from hijacked devices). Research: `research/notes/2026-11-24_free_proxies.md`.
- F2.14 Should flag **staffing-agency and anonymous posts** (no company named, "urgent requirement" style titles, a config blocklist of agency names) and rank them below direct employer posts.
- F2.9 Must collect LinkedIn links found in pasted text and exports into a "needs your click" list, never fetch them, and turn them into jobs once the user forwards the job text. Should later offer a "Send to Rizzume" bookmarklet that sends the page the user is viewing, on the user's click only.

### F3. Understanding and scoring

- F3.1 Must parse each job into `JobRequirements` (must-haves, nice-to-haves, knockouts: location, degree, years, deadline, apply method and address). Knockouts include **eligibility**: work authorisation or citizenship ("authorized to work in the US", "EU/UK residents only"), sponsorship, and timezone-overlap requirements, found with regex first and the LLM second, so a "remote" job that is really US-only is filtered out.
- F3.2 Must apply knockouts as hard filters before any tailoring.
- F3.3 Must score fit 0 to 100 with matched and missing requirements and a one-line reason.
- F3.4 Must rank with embeddings (local Ollama) plus the rubric score (Phase 1; uses the RAG ideas from Lab 9).
- F3.5 Must compute a cheap **deterministic pre-score** (no LLM call) before the LLM rubric: keyword and skill overlap between the job and the verified profile, title match, and required sections, with fixed weights in config. Jobs below a threshold are dropped before any token is spent. Inspired by Resume-Matcher's `services/ats.py` (Apache 2.0; reimplemented, not copied).

### F4. Tailoring with verification

- F4.1 Must select relevant confirmed facts for a job and rewrite them as CV bullets, each tagged with `source_fact_ids`.
- F4.2 Must run a deterministic validator: reject untagged bullets, and any number, organisation, date or skill not present in the cited facts.
- F4.3 Must run an LLM faithfulness judge on what passes the validator, and drop or flag unfaithful lines.
- F4.4 Must list missing requirements as gaps for the user, and never add them to the CV.
- F4.5 Must show a diff against the master CV and let the user accept or reject each change.
- F4.6 Must generate a short cover letter under the same rules.

### F5. Rendering

- F5.1 Must render the CV to a single-column, text-based PDF with standard headings, using RenderCV (YAML to Typst to PDF). The LLM never controls layout.
- F5.2 Must keep it to 1 page for students and 2 pages at most.
- F5.3 Must pass a round-trip test: text extracted from the PDF contains name, email, phone and all section headings.

### F6. Applying

- F6.1 Must send email applications through the Gmail API with only the `gmail.send` scope (OAuth, app in Testing mode with the student as test user).
- F6.2 Must pause before every send with `HumanInTheLoopMiddleware` (approve, edit, reject) and show recipient, subject, body and attachment name.
- F6.3 Must enforce a daily send cap (default 5) and never send the same job twice.
- F6.4 Must produce a handoff pack for non-email channels: PDF, cover letter, suggested answers, apply link, and a reminder to mark it applied. Screening questions about work authorisation, visa, salary, notice period or relocation are answered only from confirmed profile facts or preferences; otherwise the pack marks them "you must answer this". Workday (`*.myworkdayjobs.com`) jobs are always handoff: each company needs its own account.
- F6.5 Must refuse anything that needs the user's personal account (logging in, Easy Apply, messaging) and government portal automation, with a clear message. Reading public listings, including past bot blocks (F2.11, F2.12), is allowed.

### F7. Tracking

- F7.1 Must store every job and application in SQLite: job id, source, source URL, score, status, CV path, cover letter path, sent at, notes.
- F7.2 Must support status updates by the user (applied, interview, rejected, offer).
- F7.3 Should export the tracker to CSV.
- F7.4 Should read replies from employers (Gmail `gmail.readonly`, only threads the copilot sent) and suggest a status change (interview, rejection, offer) for the user to confirm on Telegram. Idea from job-ops; nothing is changed without the user's tap.

### F8. Reminders and digest

- F8.1 Should run a scheduled daily fetch and score (never sends).
- F8.2 Should remind about deadlines for shortlisted jobs, including government posts.

### F10. Telegram bot interface

- F10.1 Must run a Telegram bot (python-telegram-bot, long polling on the user's laptop) that answers **only** the owner's chat id.
- F10.2 Must send job cards with inline buttons (Review, Apply, Edit, Skip) and the tailored PDF as a document.
- F10.3 Must map buttons to the HITL decision: Apply = approve, Edit = edit, Skip = reject, resumed with `Command(resume=...)`. Each job gets its own thread id (chat id + job id), so one pending approval never blocks the others.
- F10.4 Must accept forwarded messages, .txt chat exports, photos and documents, and route them to job intake (F2.3, F2.6, F2.7).
- F10.5 Must support commands: `/jobs`, `/status`, `/profile`, `/pause`, `/delete_my_data`.
- F10.6 Should respect quiet hours and a maximum number of cards per day, and batch low-score jobs into one digest message.
- F10.7 Must keep within Telegram limits (about 1 message per second per chat; 50 MB uploads).

### F9. Privacy

- F9.1 Must keep all user data in `data/`, git-ignored.
- F9.2 Must mask CNIC and phone numbers in logs and traces.
- F9.3 Must provide `rizzume delete-my-data`.
- F9.4 Must show a consent note at setup: what is stored, where, and that nothing is sent without approval.

## 9. Data model (first version)

```python
class Fact(BaseModel):
    id: str                      # e.g. "proj-03"
    kind: Literal["education", "experience", "project", "skill", "certificate", "contact", "other"]
    text: str                    # one atomic, true statement
    details: dict[str, str] = {} # org, dates, tech, numbers ...
    confirmed: bool = False

class CandidateProfile(BaseModel):
    name: str
    contact: dict[str, str]      # email, phone, city, links
    facts: list[Fact]
    preferences: Preferences

class JobPosting(BaseModel):
    id: str
    title: str
    company: str | None
    location: str | None
    remote: bool | None
    description: str
    apply_url: str | None
    apply_email: str | None
    deadline: date | None
    source: str                  # "mustakbil", "himalayas", "pasted", ...
    source_url: str
    other_source_urls: list[str] = []   # duplicates found on other boards
    fetched_at: datetime
    posted_at: date | None
    first_seen_at: datetime
    last_seen_at: datetime
    repost_count: int = 0
    flags: list[str] = []        # "repost", "possibly_stale", "agency", "anonymous"

class JobRequirements(BaseModel):
    must_have: list[str]
    nice_to_have: list[str]
    knockouts: Knockouts         # city, degree, min_years, deadline, work_authorisation, timezone_overlap
    apply_method: Literal["email", "ats_form", "job_board", "government", "unknown"]

class TailoredBullet(BaseModel):
    text: str
    source_fact_ids: list[str]   # must be non-empty and exist in the profile

class Application(BaseModel):
    job_id: str
    status: Literal["new", "shortlisted", "tailored", "sent", "handed_off", "applied", "interview", "rejected", "offer"]
    score: int | None
    cv_path: str | None
    cover_letter_path: str | None
    sent_at: datetime | None
```

## 10. Architecture

Built with **LangChain Deep Agents** (`from deepagents import create_deep_agent`, bitbyte, 1 Dec 2026, D15). A deep agent is still a compiled LangGraph graph built on the same middleware system as `create_agent`, so every course idea (tools, memory, middleware, HITL, structured output, RAG) carries over unchanged. What it adds out of the box: a virtual filesystem (`ls`, `read_file`, `write_file`, `edit_file`), a `task` tool for subagents, summarisation, `AGENTS.md` memory and skills.

- **Main agent: the Copilot.** `create_deep_agent(model=llm, tools=[...], system_prompt=..., subagents=[scout, tailor, reviewer], interrupt_on={"send_application": True}, memory=["/memory/AGENTS.md"], skills=["/skills/"], backend=..., store=..., checkpointer=...)`. It talks to the user, plans the run, delegates, and owns the only sending tool.
- **Subagents** (dictionary `SubAgent` specs: `name`, `description`, `system_prompt`, `tools`, optional `model` and `response_format`). Each runs isolated and returns one result to the Copilot:
  - **Scout**: tools `search_jobs` (all source adapters, incl. JobSpy and the Playwright fetcher), `add_pasted_job`, `parse_job`, `score_job`. Returns a ranked shortlist (structured output).
  - **Tailor**: tools `search_profile` (RAG over the verified facts), `tailor_cv`, `render_cv`, `draft_email`. Returns a draft with `source_fact_ids` on every bullet. Cannot send.
  - **Reviewer**: tools `validate_cv` (deterministic validator) plus an LLM judge on a cheap pinned model. Returns approve or reject with reasons; a reject goes back to the Tailor (bounded to 2 rounds).
  - The default general-purpose subagent is turned off, so delegation is only to these three.
- **Copilot tools:** `send_application` (behind `interrupt_on`, HITL approve / edit / reject), `make_handoff`, `update_status`, `show_tracker`, `update_profile`.
- **Heavy logic stays in `services/`** as plain Python (parsing, scoring, validation, rendering, email), so each piece is tested without an agent. Tools stay thin.
- **Backend (files):** `CompositeBackend`: scratch files in `StateBackend` (per thread); `/memory/` and `/profile/` on `StoreBackend` (persists across threads); generated CVs and packs written under `data/out/` via `FilesystemBackend(root_dir=<abs data path>, virtual_mode=True)`. Exact routes are settled in the skeleton spec.
- **Skills** (`skills/`): `tailor-cv-pk` (Pakistani CV conventions, ATS-safe rules, honesty rules), `cover-letter`, `screening-answers`. Loaded on demand, so the main prompt stays short.
- **Middleware added to the deep-agent stack:** `ToolCallLimitMiddleware` (daily send cap), `ModelCallLimitMiddleware`, `ModelFallbackMiddleware` (OmniRoute, then Groq or Ollama), `PIIMiddleware` (CNIC, phone), tool-error handling so a failing source does not crash the run, and a guardrail check before sending. Summarisation is already in the deep-agent stack.
- **Memory:** `SqliteSaver` checkpointer for threads; a LangGraph store for profile and preferences (also the `StoreBackend` target); SQLite tables for jobs and applications.
- **Models:** all through `llm.py` and OmniRoute (`init_chat_model`, one line, many models). Subagents can pin a cheaper model; evals pin one model with auto-routing off.
- **Interface:** CLI first (course `chat.py` style, also the demo surface), Telegram bot on the same agent (cards, buttons = HITL resume) when ready.
- **Observability and evals:** LangSmith tracing (subagent calls show as nested runs, cost per run); eval dataset of JDs with planted trap requirements to measure fabrication rate; trajectory check that `send_application` never runs before approval.

## 11. Phases mapped to the remaining labs

Re-mapped 1 Dec 2026 (D14, D15): the project is the end-of-Lab-10 showcase. Lab 10 (Mon 7 Dec 2026) ends with a **12-minute Rizzume demo** that runs it end to end, points at the course ideas inside it, and doubles as the OmniRoute demo.

| Phase | When | Course topics shown | Features | Done when |
|---|---|---|---|---|
| 1. Demo-ready core | Build week, ready for Lab 10 (7 Dec 2026) | Deep agents (subagents, filesystem, skills), tools, structured output, memory (checkpointer + store), middleware, guardrails, HITL before sending, RAG over the profile, LangSmith tracing and a small eval, OmniRoute | F1.1 to F1.4 (profile from CV), F2.1 (pasted jobs), F2.3 Mustakbil RSS, F2.11 JobSpy, F3.1 to F3.4, F4.1 to F4.4 (Reviewer = judge), F5, F6.1 to F6.3, F7.1 to F7.2, F9; CLI interface | From the CLI: profile loaded, Scout returns ranked jobs, Tailor writes an honest CV, Reviewer rejects a planted fabrication, the user approves, the email is sent (or dry-run) and logged. Sending without approval is impossible (test). Demo fits 12 minutes. |
| 2. More sources and Telegram | After Lab 10, as time allows | Scheduling, more adapters | F10 Telegram bot, F8 alerts, Himalayas, Jobicy, Remotive, RemoteOK, WWR, company watchlist, Rozee via the browser fetcher (F2.12), Jobz.pk ads (F2.4), WhatsApp export and watcher (F2.6, F2.10), data quality (F2.13, F2.14) | 5+ sources normalised and deduped; job cards with Apply in Telegram. |
| 3. Ship it | Lab 11 | Evals, deployment | Eval suite in CI, deployment, optional Streamlit tracker | End-to-end demo; fabrication eval reported per release. |

## 12. SDD backlog (suggested feature order)

Each line is one spec in `specs/`.

**NEED TO ADD A SPEC FOR CLI INTERFACE, THAT WILL BE STANDARD WAY TO COMMUNICATE ALONG WITH TELEGRAM IN V1**

1. `001-project-skeleton`: uv project, `llm.py`, `.env.example`, `create_deep_agent` shell with the three subagent stubs and backend routes, CLI entry (the standard interface in v1 with Telegram), pytest + ruff, fake-model test helper.
2. `002-profile-from-cv`: PDF CV to facts, confirm/edit flow, store.
3. `003-job-model-and-pasted-jobs`: `JobPosting`, paste text/URL intake, dedupe.
4. `004-source-mustakbil-rss`: adapter + fixture tests.
4b. `004b-whatsapp-export-ingest`: parse an exported chat .txt into job posts (F2.6), with a fixture chat that mixes jobs, chatter and Roman Urdu.
5. `005-source-himalayas`: adapter + attribution fields + fixture tests.
6. `006-parse-and-score`: `JobRequirements`, knockouts, rubric score.
7. `007-tailor-and-validate`: fact selection, tagged bullets, deterministic validator, gaps.
8. `008-render-cv`: RenderCV template, round-trip test.
9. `009-email-apply-with-hitl`: Gmail `gmail.send`, HITL interrupt, daily cap.
10. `010-tracker`: SQLite tracker, status updates, `status` command.
11. `011-agent-assembly`: wire the Copilot (`create_deep_agent`) with the Scout, Tailor and Reviewer subagents, skills, `interrupt_on`, extra middleware, CLI chat.
12. `012-telegram-bot`: owner-only bot, job cards, buttons mapped to HITL resume, file and forward intake, commands.
13. `013-scheduler-and-alerts`: run fetch + score + prepare on a schedule, send cards, quiet hours, daily card cap.
14. `014-linkedin-links-queue`: collect LinkedIn links from intake into "needs your click", convert forwarded text into jobs.
15. `015-company-watchlist`: Greenhouse, Lever, Workable adapters with the Pakistani seed list.
16. `016-whatsapp-watcher-optin`: wacli read-only adapter, group allowlist config, risk warning, dedupe with exports.
17. `017-jobspy-source`: JobSpy adapter (F2.11), config for sites, caps and optional proxies, 24 h backoff, fixture tests with a saved `scrape_jobs` DataFrame (no live calls in tests).
18. `018-remote-feeds-extra`: WeWorkRemotely RSS and optional JSearch (key in `.env`), fixture tests.
19. `019-browser-fetcher-rozee`: shared three-tier fetcher (F2.12: requests, curl_cffi, Playwright) and the Rozee adapter on top of it, tested against saved HTML fixtures.
20. `020-data-quality`: fuzzy dedupe (F2.2), freshness and ghost-job flags (F2.13), agency flag (F2.14), with fixtures of the same job on three boards.

Phase 1 (Lab 10 demo): 001, 002, 003, 004, 006, 007, 008, 009, 010, 011, 017. Everything else is Phase 2 or later (re-mapped 1 Dec 2026). Eligibility knockouts (F3.1) are part of 006 in Phase 1. Phase 2 onwards gets a fuller backlog when we reach it.

## 13. Non-functional requirements

- **Cost:** free tiers only. Target under 20K tokens per tailored application; measure it in feature 007 and log it.
- **Rate limits:** each source adapter enforces its own minimum interval and caches results.
- **Reliability:** a failing source logs an error and the run continues.
- **Testability:** all unit tests offline with fixtures and fake models.
- **Readability:** code a third-year student can follow; no framework magic beyond LangChain.
- **Security:** OAuth tokens and `.env` never committed; no site passwords stored at all.

## 14. Risks

| Risk | Mitigation |
|---|---|
| CV fabrication (96.7% of unguarded outputs in a 2026 study) | Fact vault, source ids, deterministic validator, judge, user diff review, trap-skill tests |
| Sites change layout or tighten blocks | Adapters are switchable and tested on saved fixtures; the browser fetcher is the fallback; the pasted-job path always works |
| Rozee blocks plain requests and datacenter IPs | Playwright browser fetcher from the home connection at a slow rate |
| Free-tier token caps, a class sharing one key | Each student uses their own key; Ollama fallback; send only needed facts |
| Spam reputation from repeated emails | Daily cap, one send per job, tailored content only |
| Ghost jobs and endless reposts | Freshness fields and repost/stale flags (F2.13); prefer the company's own ATS copy |
| "Remote" jobs that are really US/EU-only or need full US-hours overlap | Eligibility knockouts (F3.1) |
| Staffing-agency spam and anonymous posts | Agency flag and blocklist (F2.14) |
| Scraping from a cloud server gets blocked (datacenter IP lists) | Run fetchers on the home connection; the bot can still be hosted, but scraping stays local |
| Students' accounts banned | No personal account is ever used; JobSpy and the browser fetcher read guest listings only |
| Scraped sites rate-limit or block the home IP | Capped searches, polite delays, 24 h backoff on 429, optional proxies in config; no account is ever involved, so an IP block never touches the user's accounts |
| PII leakage (CNIC, phone) | Local storage, masking middleware, delete command, CNIC off by default |
| Gmail OAuth setup friction | App in Testing mode, step-by-step setup doc in feature 009 |

## 15. Open questions (to settle before or during Phase 1)

1. Rozee.pk and Mustakbil terms: any clause against automated reading or RSS reuse?
2. Do Rozee and Mustakbil job pages carry `JobPosting` JSON-LD?
3. Which Mustakbil RSS `c=` categories matter for CS/IT, and is there a full list?
4. How common are "email your CV" ads? (Hand-tally 50 recent ads.) This decides how much value F6.1 gives.
5. Gmail send limits for free @gmail.com accounts.
6. Which Pakistani tech firms use Greenhouse, Lever, Ashby or Workable (for the watchlist)?
7. Do local employers still expect photo, CNIC, father's name on CVs? (Default is off.)
8. OmniRoute limits per student, and real Groq free-tier numbers in the console.
9. Does the project live in its own git repo, or inside the LABS repo? Public or private?
10. Reddit: apply for Reddit API access now (approval required, public API closing March 2027), or treat Reddit as forward-to-bot only?
11. Where does the bot run: the student's laptop (long polling, simplest) or a small free host later (webhook)?

## 16. Prior art (checked 24 Nov 2026)

What already exists, what we take from it, and what we avoid. Star counts as shown on GitHub that day.

| Project | What it is | License | Stars | Our use |
|---|---|---|---|---|
| [JobSpy](https://github.com/speedyapply/JobSpy) | Python library: LinkedIn, Indeed, Glassdoor, ZipRecruiter, Bayt, Naukri, BDJobs, HelloWork into a DataFrame; proxy support; CLI; `mcp-jobspy` MCP server. Google Jobs currently unavailable | MIT | 4.6k | Core dependency (F2.11) |
| [Resume-Matcher](https://github.com/srbhr/Resume-Matcher) | Full web app (FastAPI + Next.js) that tailors a resume to a job; its ATS score in `services/ats.py` uses no LLM call | Apache 2.0 | 28.9k | Idea for the deterministic pre-score (F3.5). Not a library, so not a dependency |
| [job-ops](https://github.com/DaKheera47/job-ops) | Self-hosted Docker pipeline: 10+ boards, AI score 0 to 100, CV rewrite, PDF, Gmail reply detection; no auto-apply | AGPLv3 + Commons Clause | 4.1k | Closest existing product. Ideas only (Gmail tracking, F7.4); do not copy code (licence) |
| [JobNavigator](https://github.com/vesaias/JobNavigator) | Self-hosted FastAPI + React: scrapes career pages, AI scoring, tailored resumes, Telegram alerts | MIT | 15 | Confirms the Telegram-alerts design; small project |
| [ashby-job-scraper](https://github.com/rishilahoti/ashby-job-scraper) | Node + PostgreSQL scraper for Ashby, Lever, Greenhouse (README); finds Ashby/Greenhouse companies via Common Crawl | unknown | 54 | Idea: discover Pakistani companies on ATS boards via Common Crawl for the watchlist |
| [RenderCV](https://github.com/rendercv/rendercv) | YAML to PDF CVs | MIT | n/a | Already our renderer (F5) |
| [FormFilla](https://github.com/AhmadHassan-BTed/FormFilla) | Chrome extension that fills job forms from a local JSON profile | **Proprietary, closed core** | 93 | Not integrated. The user may install it on their own for form filling |
| [browser-use](https://github.com/browser-use/browser-use) | LLM browser agent: the model writes Python against Chrome DevTools in a real browser | MIT | 121.8k | Candidate for a supervised form-fill helper (Phase 3), user watches and clicks Submit |
| [Crawl4AI](https://github.com/unclecode/crawl4ai) | Crawler that turns pages into LLM-ready Markdown; stealth mode and an undetected-browser adapter (bot-wall handling is a paid Cloud feature) | Apache 2.0 | 84.6k | Candidate for fetcher tier 3 (F2.12) |
| [curl_cffi](https://github.com/lexiforest/curl_cffi) | Requests-like client that impersonates Chrome's TLS/JA3 and HTTP/2 fingerprints | MIT | 6.8k | Fetcher tier 2 (F2.12); already a JobSpy dependency |
| [AIHawk / Jobs_Applier_AI_Agent](https://github.com/feder-cr/Jobs_Applier_AI_Agent) | Playwright bot that applies through a logged-in session | MIT | 32.6k | Counter-example: uses the user's account, which our rules forbid |

