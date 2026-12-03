# Open-source job automation landscape: bitbyte's report and Claude's verification (24 Nov 2026)

Part A summarises the report bitbyte pasted on 24 Nov 2026 (01:50 PKT) section by section, with its claims as written. Part B is Claude's check of each repo on GitHub the same night. Part C is what went into the PRD (v0.8).

## Part A: the report as pasted (claims as written)

**Executive summary.** The open-source ecosystem is mature (projects above 30k stars) and has tackled multi-board scraping, ATS parsing, vector resume matching, form autofill and autonomous applying. Two philosophies: (1) autonomous "spray and pray" bots (e.g. AIHawk) that log in and submit hundreds of applications, with high ban rates, CAPTCHA blocks and response rates "often <1%"; (2) "smart discovery and augmented application": automated ingestion, semantic filtering against the resume, one-click assisted form filling, "highest conversion rate with zero account risk".

**Five pillars (report's diagram):**
1. Ingestion and scraping: JobSpy (4.8k, LinkedIn, Indeed, Glassdoor); direct ATS scrapers (Ashby, Greenhouse, Lever); public APIs (Remotive, Himalayas, RemoteOK).
2. Intelligence and matching: Resume-Matcher (29.2k, NLP / vector ATS scoring); RenderCV / Reactive Resume (YAML/JSON resume generation).
3. Tracking and CRM: job-ops / JobNavigator (self-hosted Docker); local SQLite / Notion / Kanban.
4. Form autofill and copilots: FormFilla (4.6k, local deterministic autofill); Simplify Copilot (universal ATS field mapper).
5. Autonomous apply bots: AIHawk (32.6k, LLM + browser agent); Auto_job_applier_linkedIn (3.1k, Selenium undetected).

**Project claims:**
- **JobSpy** (~4,800 stars, MIT): scrapes LinkedIn, Indeed, Glassdoor, ZipRecruiter, Google Jobs, Bayt and Naukri without logins or paid keys; outputs DataFrame, CSV or JSON; supports location filters (Pakistan, Lahore, Karachi, Islamabad, Remote); "best-in-class foundation library".
- **ashby-job-scraper** and ATS scrapers: pull from Ashby, Greenhouse, Lever, Workday. Claims Greenhouse and Lever "do not block scripts and carry no rate limits"; Workable serves `jobs.md`; "querying ATS endpoints directly bypasses all anti-bot systems".
- **Zero-scraper remote APIs:** Remotive, Himalayas, RemoteOK, WeWorkRemotely RSS.
- **Resume-Matcher** (~29,200 stars, Apache 2.0): compares resume to job descriptions with vector embeddings (Qdrant/Chroma) and keyword extraction; deterministic match score and missing keywords; "highly reusable component".
- **RenderCV** (~3,500 stars, MIT): YAML to LaTeX/PDF resumes.
- **FormFilla** (~4,600 stars, MIT): local-first browser extension, JSON profile, bipartite optimisation to fill complex job forms.
- **Simplify Copilot:** freemium extension mapping profile fields to Workday, Greenhouse, Lever and Taleo forms.
- **AIHawk / Jobs_Applier_AI_Agent** (~32,600 stars, MIT): Playwright/Selenium driving a logged-in LinkedIn session plus an LLM answering Easy Apply questions. Flaws: account restrictions and ID checkpoints, Easy Apply flooded with 1,000+ bot applications, LLMs misreport notice period or salary.
- **Auto_job_applier_linkedIn** (~3,100 stars): `undetected-chromedriver` to bypass Cloudflare/Akamai for Easy Apply; same platform risk.
- **job-ops** (Python/Docker): scrapes LinkedIn, Glassdoor, Indeed; scores with local AI; rewrites CV; Gmail API watches rejection and interview emails. "Closest existing architecture".
- **JobNavigator** (Python/Docker): captures jobs, scores fit, pushes alerts to Telegram or Discord.

**Comparison table (report):** multi-board scraping = JobSpy (use directly); ATS = public REST APIs (~50 lines of Python); remote = free JSON feeds; Rozee = no maintained open-source scraper, needs a custom Playwright script; fit scoring = Resume-Matcher ("extract its engine"); autofill = FormFilla; autonomous applying = AIHawk "use with caution"; alerts = Discord/Telegram webhooks.

**Recommended architecture (report):** ingestion (JobSpy for LinkedIn PK, Indeed PK, Glassdoor; ATS feeds for Motive, Careem, Devsinc, Systems Ltd; remote APIs) -> SQLite dedupe, semantic tech-stack filter, Resume-Matcher-style scoring -> daily Telegram/Discord alerts (top 10-15) and browser-assisted autofill (FormFilla / Simplify). Why: zero ban risk (no LinkedIn credentials in a bot), "10x higher conversion" from 10 tailored applications a week versus 300 generic ones, and it surfaces direct Pakistani career portals where competition is lower.

## Part B: verification on GitHub (24 Nov 2026)

All seven repo pages loaded (HTTP 200). GitHub did not show last-commit dates or languages in the fetched HTML; languages below are inferred from READMEs.

| Repo | Stars | License | What the README actually says | Contradictions |
|---|---|---|---|---|
| speedyapply/JobSpy | 4.6k (924 forks) | MIT | `python-jobspy`, Python >= 3.10. Sites: LinkedIn, Indeed, Glassdoor, ZipRecruiter, Bayt, Naukri, BDJobs, HelloWork. Proxy support, CLI, MCP server `mcp-jobspy`. FAQ: "Google Jobs is currently unavailable" | Google Jobs is down; 4.6k not 4.8k |
| srbhr/Resume-Matcher | 28.9k (5.1k forks) | Apache 2.0 | Full web app: FastAPI (Python 3.13+, LiteLLM) + Next.js 16 / React 19; SQLite or PostgreSQL; PDFs via Playwright; Docker. Tailors resume and cover letter with an LLM. ATS score in `services/ats.py` makes no LLM call. Weights (keyword 40, skills 20, title 15, sections 15, dates 10) came from a summary, not verbatim | Not a library; no vector embeddings described |
| DaKheera47/job-ops | 4.1k (544 forks) | AGPLv3 + Commons Clause | Self-hosted (docker compose, localhost:3005): 10+ boards, AI score 0-100, CV rewrite per job, PDF, Gmail detection of interviews, offers, rejections. Does not auto-apply. Providers include Ollama and OpenAI-compatible; a paid hosted tier exists | Not OSI open source; cannot sell or host it commercially |
| vesaias/JobNavigator | 15 (8 forks) | MIT | FastAPI (Python 3.12) + React; scrapes career pages and aggregators, AI scoring, tailored resumes, Telegram alerts; "NOT a hosted service" | No Discord |
| AhmadHassan-BTed/FormFilla | 93 (0 forks, 3 commits) | **Proprietary** | Chrome Web Store extension filling forms from local JSON; Kuhn-Munkres (Hungarian) assignment; core engine closed source; repo is a docs and release hub | Not 4.6k, not MIT |
| rishilahoti/ashby-job-scraper | 54 (16 forks) | unknown | Node.js + PostgreSQL 17 + Next.js feed. README covers Ashby, Lever, Greenhouse; Common Crawl discovery for Ashby and Greenhouse; Lever companies added by hand. About text lists nine ATSs the README does not cover | Workday not in README |
| feder-cr/Jobs_Applier_AI_Agent (AIHawk) | 32.6k (4.8k forks) | MIT | Searches and scores jobs, then fills and submits applications in Firefox via Playwright after you select them. macOS can only find and score. README requires an OrcaRouter API key with an affiliate link and shows a sponsored ad | Maintenance status not visible |

Not checked: Auto_job_applier_linkedIn star count, RenderCV star count, Simplify features, the "<1% response rate" and "10x conversion" figures (no sources given). Our own earlier evidence: Huntr's data on 1.39M applications shows tailored resumes at 5.75% interview or offer versus 2.68% generic (report, 22 Nov).

## Part C: what went into the PRD (v0.8)

- Google Jobs removed from JobSpy defaults; `mcp-jobspy` noted as a Lab 7 MCP option.
- F3.5 deterministic pre-score (idea from Resume-Matcher, reimplemented).
- F7.4 Gmail reply tracking with user confirmation (idea from job-ops; no code copied because of its licence).
- PRD section 16 "Prior art" table.
- Not taken: FormFilla integration (proprietary), Discord alerts (Telegram stays the UI), AIHawk-style logged-in applying.
