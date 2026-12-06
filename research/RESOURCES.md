# HireLight: resources register

One place for every source, site, API, tool, project and reference found while researching and planning, with what we decided. Updated 24 Nov 2026.

- **Status:** "Live 24 Nov" = loaded today by a fetch. "Read" = page or docs read during research (22 Nov) but not called as an API. "Unverified" = mentioned somewhere, not checked.
- **Decision** reflects PRD v0.8 rules: public listings may be read, including past bot blocks; the user's personal accounts are never used.
- **Details** points to the deeper write-up: `report` = `research/Pakistan job agent feasibility.md`, `notes/<file>` = `research/notes/`, `PRD §n` = `PRD.md` section.

## 1. Pakistani job boards

| Resource | Access | Status | Decision | Details |
|---|---|---|---|---|
| Rozee.pk | HTML; WAF 403 for scripts, blocks datacenter IPs; sitemap exists; robots does not block job pages | Read | **Playwright browser fetcher** (F2.12, backlog 019) | report, notes/pakistan_job_sources, PRD §7 |
| Rozee scrapers (prior art) | Apify actors (parsebird, maximedupre, memo23); GitHub NomanSiddiqui0000/Rozee.pk-jobs-Scrapper | Read | Reference for our adapter, don't depend on them | notes/pakistan_sources_part2 |
| Mustakbil | RSS `rss.mustakbil.com/jobs-rss?c=...`; robots blocks SEO bots by name | Read | Phase 1 source | report, notes/pakistan_job_sources |
| Jobz.pk | HTML + newspaper ad images (OCR / vision); robots allows all; runs WhatsApp group links | Read | Phase 2 source (F2.4) | notes/pakistan_job_sources, notes/chat_group_sources |
| Indeed Pakistan (pk.indeed.com) | Cloudflare 403; robots blocks `/viewjob`, `/rss` | Read | Via JobSpy (F2.11) | report, notes/job_apis_linkedin |
| Glassdoor PK | robots blocks `/jobview/` and search | Read | Via JobSpy | PRD §7 |
| Bayt (Pakistan + Gulf) | HTML | Read (403 from research proxy) | Via JobSpy | notes/pk_tech_job_sites |
| GulfTalent | Public search pages | Unverified | HTML or Playwright, Phase 2 | PRD §7 |
| Wellfound (Pakistan startups) | `/location/pakistan-asia`, sitemap; robots blocks `/search`, `/_jobs/` | Read | Phase 2, Playwright if blocked | notes/pk_tech_job_sites |
| Hired.pk, Qureos | HTML, more tech roles than general boards | Read | Phase 2 | notes/pk_tech_job_sites |
| PakTechJobs (paktechjobs.com) | Tech jobs, salary guides, weekly newsletter | Read | **Candidate source, not in PRD yet** | notes/pk_tech_job_sites |
| ITJobsInPakistan (itjobsinpakistan.com) | IT, design, SEO, marketing jobs | Read | **Candidate source, not in PRD yet** | notes/pk_tech_job_sites |
| BrightSpyre | ~199 jobs, NGO/development leaning; robots allows | Read | Low priority | notes/pakistan_sources_part2 |
| PaperPK, Careerokay, Garaj, Jobee.pk | General boards, no feed or API | Read (403 from research proxy) | Low priority, terms unread | notes/pakistan_sources_part2 |
| Remote Rocketship (Pakistan SE page), startup.jobs (Pakistan trends) | Aggregator pages | Read | Optional | notes/pk_companies_part2 |
| PUCIT career-opportunities (WordPress) | Category RSS `/category/career-opportunities/feed/` | Unverified | Phase 2 | PRD §7 |
| Degree2Job (degree2job.vercel.app) | Student-built aggregator of Rozee, Mustakbil, NTS, FPSC, RemoteOK, The Muse with fit score | Read | Prior art | report |

## 2. Government and regional portals

| Resource | Access | Status | Decision | Details |
|---|---|---|---|---|
| NJP (njp.gov.pk) | Needs CNIC + PAK-ID to apply | Read | Discover and remind only | report |
| FPSC, PPSC, KPPSC, NTS | PDFs, PSID/1Link fees, portal accounts | Read | Discover and remind only | report |
| Punjab Job Center (jobcenter.punjab.gov.pk) | Labour & HR Dept portal | Read | Optional discovery | notes/pakistan_sources_part2 |
| iWork4Sindh, KPITB | Regional portals, some private jobs | Read | Optional discovery | notes/pakistan_sources_part2 |
| ilmkidunya, gotest.com.pk | Republish government notices | Read | De facto feed for govt jobs | report |

## 3. ATS boards and company career pages

| Resource | Access | Status | Decision | Details |
|---|---|---|---|---|
| Greenhouse | `boards-api.greenhouse.io/v1/boards/<slug>/jobs` JSON | **Live 24 Nov** (careem: 15 jobs, 6 in Karachi/Lahore) | Watchlist adapter (backlog 015) | notes/job_apis_linkedin, PRD §7 |
| Lever | `api.lever.co/v0/postings/<slug>?mode=json`; sometimes returns HTML; POST limit 2/s | **Live 24 Nov** (educative) | Watchlist adapter | notes/job_apis_linkedin |
| Workable | `apply.workable.com/<slug>/jobs.md` Markdown, plus widget API | **Live 24 Nov** (devsinc-17: 36 roles; 10pearls: empty since Sep 2026) | Watchlist adapter | PRD §7 |
| Ashby | `api.ashbyhq.com` public job board API | Read | Watchlist adapter | notes/job_apis_linkedin |
| SmartRecruiters, Recruitee, Personio, BambooHR, Teamtailor | Public feeds per company | Read (docs only) | Add if a Pakistani company uses them | notes/remote_apis_search |
| JazzHR (applytojob.com) | HTML: VentureDive, Carbonteq | Read | Watchlist, HTML | notes/pk_companies_part2 |
| Workday, SAP SuccessFactors | Systems Ltd on SuccessFactors; S&P Global unverified | Read / unverified | Playwright if needed | notes/pk_companies_part2 |
| Arbisoft Hirestream | JS-only page | Read | Playwright | notes/pk_companies_part2 |
| Company career pages | Systems (careers.systemsltd.com), Arbisoft, 10Pearls, Contour, NetSol, Daraz, Afiniti, Folio3, i2c, Tkxel, Nisum | Read | Small scrapers, Phase 2 | notes/pk_companies_part2, PRD §7 |
| Pakistani watchlist slugs | Greenhouse: careem, gomotive, speechify. Lever: educative. Workable: devsinc-17, remotebase, 10pearls, pakistan-single-window, Confiz (to verify) | Partly live 24 Nov | Seed config | PRD §7 |
| Common Crawl ATS discovery | Find companies on Ashby/Greenhouse (idea from ashby-job-scraper) | Unverified | Idea for growing the watchlist | PRD §16 |

## 4. Remote job APIs and feeds

| Resource | Access | Status | Decision | Details |
|---|---|---|---|---|
| Himalayas | `himalayas.app/jobs/api` JSON, cursor pagination, 120k jobs | **Live 24 Nov** | Phase 1 | notes/remote_apis_search |
| Remotive | `remotive.com/api/remote-jobs` JSON; max 4 fetches a day | Read | Phase 2 | notes/remote_apis_search |
| RemoteOK | `remoteok.com/api` JSON; link back required | Read | Phase 2 | notes/remote_apis_search |
| WeWorkRemotely | RSS `categories/remote-programming-jobs.rss` | **Live 24 Nov** | Phase 2 (backlog 018) | PRD §7 |
| Jobicy | `jobicy.com/api/v2/remote-jobs`; hourly max | Read | Phase 2 | notes/remote_apis_search |
| Arbeitnow, The Muse, Working Nomads, HN "Who is hiring" (Algolia), Findwork.dev | Public APIs (Findwork needs a token) | Unverified | Optional extras | notes/remote_apis_search |
| Turing, Arc.dev, Toptal | Vetting platforms, no feed | Read | Profile and test prep help only | PRD §7 |

## 5. Search and aggregator APIs

| Resource | Access | Status | Decision | Details |
|---|---|---|---|---|
| JobSpy (python-jobspy) | LinkedIn guest, Indeed, Glassdoor, ZipRecruiter, Bayt, Naukri, BDJobs, HelloWork. **Google Jobs currently unavailable.** Proxy support, CLI, `mcp-jobspy` MCP server. Depends on `curl_cffi`, `requests`, `beautifulsoup4`, `pandas`, `pydantic`, `markdownify`. README: LinkedIn 429 clears in about a minute; Glassdoor limits above ~2 req/s; Indeed no rate limiting | Repo read 24 Nov (4.6k stars, MIT) | **Core source** (F2.11, backlog 017) | PRD §7, §16 |
| LinkedIn guest search | `/jobs-guest/jobs/api/seeMoreJobPostings/search` | Read | Only through JobSpy | report |
| JSearch (OpenWebNinja, RapidAPI) | Google-for-Jobs aggregator; free tier exists, quota unstated (bitbyte's note: 500/month) | Read | Optional keyed source (backlog 018) | notes/job_apis_linkedin |
| SerpApi Google Jobs | 250 free searches a month, $25 for 1,000 | Read | Optional | notes/job_apis_linkedin |
| Careerjet | API with `en_PK` locale; needs a free affiliate ID | Read | **Candidate, not in PRD yet**: the only aggregator API confirmed for Pakistan | notes/job_apis_linkedin |
| Adzuna | Does not cover Pakistan | Read | Skip | notes/job_apis_linkedin |
| Jooble | API by form request; PK coverage unknown | Read | Skip for now | notes/job_apis_linkedin |
| Tavily | 1,000 free credits a month | Read | Phase 2 `site:` search | report |
| Exa | $10 free credit a month (~2,500 Lite searches) | Read | Alternative to Tavily | notes/remote_apis_search |
| Brave Search API | Free tier dropped | Read | Skip | notes/remote_apis_search |
| DataForSEO, Bright Data, Scrapingdog, Firecrawl, Apify | Paid SERP / scraping services | Read | Skip (paid) | notes/remote_apis_search |

## 6. Chat groups and social

| Resource | Access | Status | Decision | Details |
|---|---|---|---|---|
| WhatsApp groups | "Export chat" .txt, paste or share | Read | Phase 1 (F2.6) | notes/chat_group_sources |
| WhatsApp Channels (examples) | whatsapp.com/channel/0029VabLEb7A89MicWdlbJ1Q, 0029Va8VLRhJZg4FldcfZd16, 0029VaHXiXSA89MZbcJOm43l | Read | Paste or watcher | notes/chat_group_sources |
| wacli (openclaw/wacli, on whatsmeow) | Linked-device CLI, `--read-only`, JSON, SQLite | Read | Opt-in read-only watcher (F2.10) | PRD §8 |
| whatsapp-web.js, Baileys | Unofficial clients | Read | Not used (most detectable) | notes/chat_group_sources |
| Telegram channels | t.me/pakistanijobs, t.me/jobscompk; bot in group, Telethon, `t.me/s/<name>` preview | Read | Phase 2 (F2.8) | notes/reddit_telegram_apply |
| Reddit r/PakistanTechJobs, r/developersPak, r/PakistaniTech | Data API needs approval; public API closing March 2027 | Read | Forward to bot unless approved (open Q10) | notes/reddit_telegram_apply |
| Facebook groups | Groups API removed April 2024 | Read | Paste or screenshot | notes/chat_group_sources |
| Discord dev servers | Bot with Message Content intent | Read | Optional | notes/reddit_telegram_apply |

## 7. Libraries and tools we build on

| Resource | Use | Decision | Details |
|---|---|---|---|
| python-telegram-bot 22.x | Main UI, buttons resume HITL | Core | PRD §8 F10 |
| Gmail API (`gmail.send`, `gmail.readonly`) | Email apply, reply tracking (F7.4) | Core | report, PRD §8 |
| RenderCV (MIT) | YAML to PDF CV | Core (F5) | notes/tailoring_architecture |
| Playwright | Fetcher tier 3 (F2.12), later form pre-fill helper | Core | PRD §8 |
| curl_cffi (lexiforest, 6.8k, MIT) | Fetcher tier 2: Chrome TLS/JA3 + HTTP/2 impersonation, `impersonate="chrome"`; already a JobSpy dependency | Core (F2.12) | notes/2026-11-24_caveats_failure_modes |
| rapidfuzz | Fuzzy title matching for cross-board dedupe (>= 0.85) | Core (F2.2) | notes/2026-11-24_caveats_failure_modes |
| Crawl4AI (84.6k, Apache 2.0) | Pages to LLM-ready Markdown; `enable_stealth` + undetected-browser adapter; bot walls handled only in paid Cloud | Candidate for fetcher tier 3, not adopted | notes/2026-11-24_caveats_failure_modes |
| browser-use (121.8k, MIT) | LLM browser agent writing Python against CDP | Candidate for supervised form fill (Phase 3) | notes/2026-11-24_caveats_failure_modes |
| feedparser | RSS sources | Core | PRD §7 |
| Telethon, PRAW | Telegram user client, Reddit if approved | Optional | notes/reddit_telegram_apply |
| Ollama `nomic-embed-text` | Embedding ranking (F3.4) | Core | PRD §8 |
| LangChain v1 (`create_agent`, HITL, middleware) | Agent | Core | CLAUDE.md |
| OmniRoute (local, `http://localhost:20128/v1`, OpenAI-compatible) | One endpoint for all chat models; model chosen by name (e.g. `cx/gpt-5.6-luna`) | Core (F-002, D30) | notes/2026-12-04_omniroute_langchain_models |
| `init_chat_model(model_provider="openai", base_url=...)` -> `ChatOpenAI` (langchain-openai 1.8.6) | How `llm.py` reaches OmniRoute; router-specific fields such as `reasoning_content` are dropped | Core, limit accepted (D30) | notes/2026-12-04_omniroute_langchain_models |
| `init_embeddings("ollama:...")` -> `OllamaEmbeddings` (langchain-ollama 1.2.0) | Embeddings role in `llm.py` | Core (F-002) | notes/2026-12-04_omniroute_langchain_models |
| nomic-embed-text v1.5 model card (huggingface.co/nomic-ai/nomic-embed-text-v1.5) | Task prefixes `search_document: ` / `search_query: ` are required; Ollama does not add them | Core (V-007, D51): `llm.py` adds them | notes/2026-12-06_v007_reader_and_search |
| Ollama `nomic-embed-text` cosine on the vault gold lists (measured 6 Dec) | Second matching pass of the vault eval | Use for bullets only, cosine >= 0.82 (V-008, D52); entries, skills and certificates have near-twins at 0.85 to 0.96 | notes/2026-12-06_v008_eval_interview |
| Second sample CV `fixtures/master/Abdullah-Zulfiqar-resume.pdf` (a classmate's, with consent) | Vault eval: generalisation to another person and layout | Use, committed (V-008, D52) | notes/2026-12-06_v008_eval_interview |
| langgraph-checkpoint-sqlite 3.1.3 `SqliteStore` (index key `text_fields`, queries via `embed_documents`, no `$in`) | The vault store with semantic search | Core (V-007, D51); `open_store` fixed to `text_fields` | notes/2026-12-06_v007_reader_and_search section 5 |
| `get_usage_metadata_callback` (langchain-core 1.9.0) | Token totals per run and component | Core (F-002) | notes/2026-12-04_omniroute_langchain_models |
| `langchain-openrouter`, `langchain-litellm` | Dedicated router integrations | Not used (not our router) | notes/2026-12-04_omniroute_langchain_models |
| `langgraph.store.sqlite.SqliteStore` + sqlite-vec (langgraph-checkpoint-sqlite 3.1.3) | Profile, facts, questions; semantic search over confirmed facts | Core (F-004, D34) | notes/2026-12-04_langgraph_sqlite_store |
| `langgraph.checkpoint.sqlite.SqliteSaver` | Agent threads | Core (F-004) | notes/2026-12-04_langgraph_sqlite_store |
| `DeterministicFakeEmbedding` (langchain-core) | Fake embeddings for tests | Not used: needs numpy | notes/2026-12-04_langgraph_sqlite_store |
| pypdf 7.2.0 | PDF text per page, page count, encryption check | Core (F-006, D37) | notes/2026-12-04_file_extraction |
| python-docx 1.2.0 | .docx paragraphs and tables | Core (F-006, D37) | notes/2026-12-04_file_extraction |
| Tectonic 0.17.0 | Default TeX engine (D21) | **Fails on Jake's template as written** (pdfTeX-only `glyphtounicode`); pdflatex used for the CV fixture; engine choice for T-001 open | notes/2026-12-04_file_extraction |
| `langchain.mcp.MCPAdapter` | MCP connectors | Deferred to V-005: import needs `fastmcp`, not installed | notes/2026-12-04_file_extraction |
| `HumanInTheLoopMiddleware` (langchain 1.5.2) | Agent-level pause before outward tools; resume with approve / edit / reject decisions | Core (F-007, D38); `respond` not used | notes/2026-12-04_langchain_hitl |
| LangSmith `evaluate()` (langsmith 0.16.6) | Component evals; `upload_runs=False` runs offline (docs call it `upload_results`) | Core (F-008, D39) | notes/2026-12-04_langsmith_evals |
| `langsmith.anonymizer.create_anonymizer` | Mask PII in traces with `mask_pii`; set globally with `langsmith.run_trees.configure(client=...)` | Core (F-008, D39) | notes/2026-12-04_langsmith_evals |
| openevals | Prebuilt LLM-as-judge evaluators | Not used: not installed; our `llm_judge` is a few lines over `llm.py` | notes/2026-12-04_langsmith_evals |
| `deepagents.create_deep_agent` (deepagents 0.7.44) | Profile vault agent: skills, backends, memory, permissions | Core (D42) | notes/2026-12-04_vault_agent_shape |
| `deepagents` harness profiles (`register_harness_profile`, `GeneralPurposeSubagentProfile(enabled=False)`) | Switch off the general-purpose subagent in the vault agent | Use (D42); key = the model's own `provider:identifier` (V-001 plan) | notes/2026-12-04_v001_api_check |
| `deepagents.middleware.FilesystemMiddleware(tools=[...])` | Allowlist so the vault agent sees only read tools | Not used: V-001 relies on the write deny; V-001b hides tools through `HarnessProfile.excluded_tools` instead (same profile already registered) | notes/2026-12-04_v001_api_check, notes/2026-12-04_v001b_baseline |
| `HarnessProfile.excluded_tools` (deepagents 0.7.44) | Hide unused harness tools from the model (schemas resent every turn); filters the model request and rejects calls by name, not a security surface | Use (V-001b, D45): hide `ls`, `write_file`, `edit_file`, `delete`, `glob`; keep `read_file`, `grep` | notes/2026-12-04_v001b_baseline |
| `tiktoken` `o200k_base` (0.14.0, via langchain-openai) | Count prompt tokens offline for the fixed-prompt ceiling test | Use: dev dependency for V-001b (bitbyte approved, D45) | notes/2026-12-04_v001b_baseline |
| `rapidfuzz` (3.14.7) | `token_set_ratio` for the vault eval matcher (later Scout dedupe) | Use (D43) | notes/2026-12-04_v001_live_eval |
| `rapidfuzz` (3.14.7), word-level fuzzy matching | Near-spelled query words in `ProfileReader.search` (V-011) | Use (D57): already a dependency; stdlib `difflib` compared, but rapidfuzz is already used in the vault | notes/2026-12-07_v011_search_misses |
| `CompositeBackend` + `FilesystemBackend(virtual_mode=True)` + `StoreBackend` (deepagents 0.7.44) | Vault: read-only `/sources/`, scratch in state, `/memories/` in the LangGraph store | Core (D42) | notes/2026-12-04_vault_agent_shape |
| `FilesystemPermission` (deepagents 0.7.44) | Deny agent writes to `/sources/` | Core (D42) | notes/2026-12-04_vault_agent_shape |
| `HarnessProfile.general_purpose_subagent` (deepagents.profiles, beta) | Switch off the general-purpose subagent | Core (D42), beta API; exact call checked in the first agent spec | notes/2026-12-04_vault_agent_shape |
| `deepagents.middleware.memory.MemoryMiddleware(system_prompt=...)` (deepagents 0.7.44) | Load `/memories/AGENTS.md` into the vault prompt with a short read-only template | Use (V-002, D46) in `middleware=`, instead of `create_deep_agent(memory=...)`, whose stock prompt (about 7.1K characters) says to save with `edit_file` | notes/2026-12-04_v002_api_check |
| docs.langchain.com, deepagents long-term memory (read-only org memory via permissions) | Pattern for read-only memory written by application code | Read (V-002); matches D42 | notes/2026-12-04_v002_api_check |
| `ModelCallLimitMiddleware`, `ToolCallLimitMiddleware` (langchain 1.5.2) | Stop runaway vault runs | Core (D42) | notes/2026-12-04_vault_agent_shape |
| `PIIMiddleware` (langchain 1.5.2) | Mask PII inside agent runs | Not used in the vault: the CV must reach the model with contact details; logs use `mask_pii` | notes/2026-12-04_vault_agent_shape |
| deepagents `read_file` multimodal blocks (images as `{"type": "image", "base64", "mime_type"}`; deepagents 0.7.44) | Let the vault agent look at an image in `/sources/` | Not used (V-004, D48): quotes could not be checked in code, the image is resent every turn, and a rejected image is silently replaced by "Unsupported content"; code transcribes instead | notes/2026-12-04_v004_api_check |
| LangChain standard image content block in `HumanMessage(content_blocks=[...])` | One vision call that transcribes an image to text | Use (V-004, D48), live-checked through OmniRoute with `cx/gpt-5.6-luna` (704 tokens for a small PNG) | notes/2026-12-04_v004_api_check |
| pypdfium2 | Render scanned PDF pages (`needs_ocr`) to images for transcription | Deferred (V-004, D48): new dependency; scanned PDFs are skipped with a reason | notes/2026-12-04_v004_api_check |
| `deepagents[video]` extra, audio and video blocks | Read video or audio files | Not used (V-004): no user file type needs them | notes/2026-12-04_v004_api_check |
| GitHub REST API (`/user`, `/user/repos`, `/repos/{o}/{r}`, `/languages`, `/readme`, `/commits` with the `Link` header, `/releases`) | GitHub connector reads repos (V-005) | Use (D49); live-checked 4 Dec with GET calls on a public repo; 5,000 requests per hour authenticated | notes/2026-12-05_v005_github_access |
| GitHub repo `updated_at` / `pushed_at` (from `/user/repos`) as a change signal for releases | V-010 skips repos from the listing | Not relied on for releases (D55): a GET-only check on 3 public repos was inconclusive; one `/releases` GET per matching repo instead | notes/2026-12-07_v010_release_timestamps |
| GitHub REST `/stats/contributors` | Commit share per contributor | Not used (D49): answers 202 while computing, and bitbyte dropped the contribution share | notes/2026-12-05_v005_github_access |
| GitHub GraphQL `pinnedItems` | Pinned repos (vault PRD section 4) | Deferred (D49): REST has no pinned endpoint as far as checked; unverified | notes/2026-12-05_v005_github_access |
| Fine-grained personal access token (Metadata + Contents read-only) | GitHub auth that GitHub itself keeps read-only | Use (D49): `GITHUB_TOKEN` in `.env`, preferred | notes/2026-12-05_v005_github_access |
| `gh auth token` (GitHub CLI, OAuth app token) | Zero-setup GitHub auth | Fallback only (D49): broad `repo` scope, so reads go through a GET-only client and doctor warns | notes/2026-12-05_v005_github_access |
| GitHub App user access token, device flow | "Login with GitHub" that is read-only and repo-scoped | Deferred to the Orchestrator (D49): app registration plus device-flow and refresh code; tokens expire after 8 hours | notes/2026-12-05_v005_github_access |
| github/github-mcp-server (`--read-only`, remote `/readonly`, `--toolsets`) | Agent reads GitHub through MCP (`MCPAdapter`, PV-6) | Deferred (D49): tool schemas on every call (estimated 1K-5K tokens), agent-fetched text breaks the quote check, fake server needed in tests, extra process | notes/2026-12-05_v005_github_access |
| PyGithub | GitHub SDK | Not used (D49): a whole SDK for about seven GET endpoints | notes/2026-12-05_v005_github_access |
| deepagents `SubAgent` dict (`tools`, `skills`, `middleware`, `response_format`; deepagents 0.7.44) | The vault's `repo-reader` subagent | Use (D42, D49); `tools=[]` must be explicit (tools are inherited otherwise); parent permissions and harness profile reach it; own call limits needed | notes/2026-12-05_v005_api_check |
| httpx (0.29, today a transitive dependency) | HTTP client for the GitHub connector; `MockTransport` replays saved responses in tests | Used (D49): a direct dependency since V-005 (`httpx>=0.29.0`) | notes/2026-12-05_v005_github_access |

## 7b. Proxies (24 Nov)

| Resource | Free tier | Status | Decision | Details |
|---|---|---|---|---|
| Home connection + jitter/backoff | Unlimited, one residential IP | n/a | Default | notes/2026-11-24_free_proxies |
| Mobile data hotspot | Your data bundle; new IP on reconnect (unverified per carrier) | Unverified | Ladder step 2 | same |
| Webshare free plan | 10 datacenter proxies, 1GB/month, never expire, shared | Read 24 Nov | Ladder step 3 | same |
| Oxylabs free proxies | 5 US-only IPs, 20 sessions, 5GB/month (per TechRadar) | Read via TechRadar only | Optional | same |
| ScraperAPI free plan | 1,000 credits/month, 5 concurrent; 5,000 credits first 7 days | Read 24 Nov | Ladder step 4, hardest pages only | same |
| requests-ip-rotator (AWS API Gateway, 1.7k, GPL-3.0) | First million requests per region free (README); AWS headers make it detectable | Read 24 Nov | Optional later | same |
| Public free proxy lists (IPRoyal list etc.) | Free | Study: 3.36% working per run, some tamper with content | **Avoid** | same |
| Free residential proxy networks, bandwidth-selling free VPNs | Free | FBI IC3 PSA (Mar 2026): sourced from non-consenting devices | **Avoid** | same |
| Tor | Free | Exit nodes widely blocked (untested) | Not planned | same |
| Hide.me, VPNBook web proxies | Free, browser only | Read via TechRadar | Not for scripts | same |

## 8. Prior art and products (what to learn, what to avoid)

| Resource | What | Takeaway | Details |
|---|---|---|---|
| job-ops (4.1k, AGPLv3 + Commons Clause) | Self-hosted: scrape, score 0-100, tailor CV, Gmail reply detection, no auto-apply | Closest product; ideas only (F7.4) | PRD §16 |
| Resume-Matcher (28.9k, Apache 2.0) | Full web app; no-LLM ATS score in `services/ats.py` | Idea for F3.5 pre-score | PRD §16 |
| career-ops (santifer) | Job pipeline project found in research | Prior art | notes/tailoring_architecture |
| resume-lm, Reactive Resume | Resume builders; Reactive Resume shows accept/reject per AI edit | Diff-review UX for F4.5 | notes/tailoring_architecture |
| JobNavigator (15, MIT) | Scrape, score, tailor, Telegram alerts | Confirms our Telegram design | PRD §16 |
| ashby-job-scraper (54) | Ashby/Lever/Greenhouse scraper, Common Crawl discovery | Watchlist discovery idea | PRD §16 |
| FormFilla (93, proprietary) | Chrome form-filling extension | Not integrated; user may install it | PRD §16 |
| AIHawk / Jobs_Applier_AI_Agent (32.6k), Auto_job_applier_linkedIn, LinkedIn-AI-Job-Applier-Ultimate | Logged-in auto-apply bots | Counter-examples: account bans, low yield | report, PRD §16 |
| Simplify, Teal, Huntr | Copilots: tailor and autofill, human submits | The model we follow | report |
| Jobright | Match-gated applying, 4.8/5 Trustpilot | Gate on match score | report |
| LazyApply, AIApply, JobCopilot, LoopCV, Sonara | Mass auto-apply; poor ratings | What not to build | report |
| RozeeGPT | Rozee's AI recruitment platform (employer side) | Context | report |
| Huntr research (1.39M applications) | Tailored CVs: 5.75% interview/offer vs 2.68% generic | Evidence for tailoring | report |

## 8b. Known failure modes (from bitbyte's caveats report, 24 Nov)

| Failure mode | Status | Our answer | Details |
|---|---|---|---|
| TLS fingerprint (JA3/JA4) 403s for plain `requests` | Mechanism confirmed (curl_cffi README, JobSpy deps) | Fetcher tier 2 curl_cffi (F2.12) | notes/2026-11-24_caveats_failure_modes |
| Datacenter IP blocks | Consistent with our 22 Nov findings | Scrape from the home connection | same |
| LinkedIn guest 429 bursts | JobSpy README: clears in ~1 min | Jitter 3.5-7 s, small batches (F2.11) | same |
| Ghost jobs / reposts ("30-45%", unsourced) | Figure unverified | Freshness and repost flags (F2.13) | same |
| "Remote" but US/EU-only or full US-hours overlap | Plausible, unsourced | Eligibility knockouts (F3.1) | same |
| Staffing-agency re-posts | Plausible | Agency flag (F2.14) | same |
| Cross-board duplicates with different titles | Plausible | Fuzzy dedupe (F2.2) | same |
| LinkedIn "Castle/Shield" telemetry, silent shadowban | Unsourced | Not relevant: no account use | same |
| Workday per-company accounts ("80% bot failure" unsourced) | Partly | Workday is always handoff (F6.4) | same |
| LLM wrong answers to screening questions | Plausible | Only answer from confirmed facts (F6.4) | same |

## 9. Rules, legal and policy references

| Topic | Source | Details |
|---|---|---|
| LinkedIn scraping cases | hiQ consent judgment (Dec 2022, Proskauer), Proxycurl shutdown (Nubela, Jul 2025) | report |
| LinkedIn User Agreement s.8.2 (bots) | Scoutify summary, LinkedIn help pages | report |
| Indeed terms (Sept 2026) ban automating Indeed Apply and scraping | ConductAtlas record | report |
| Pakistan privacy law | PDPB status, PECA ss.3-5 (DLA Piper, MoITT) | report, notes/apply_mechanics_legal |
| Gmail sending limits | Workspace 2,000/day; consumer limit to confirm | report open Q17 |
| Telegram API terms | Allowed; no training AI models on the data | notes/reddit_telegram_apply |
| WhatsApp terms | Unofficial clients risk a number ban | notes/chat_group_sources |

## 10. Research papers

| Paper | Topic | Details |
|---|---|---|
| arXiv 2504.01382 "An Illusion of Progress?" | Web agents' real success rates (Online-Mind2Web) | notes/apply_mechanics_legal |
| July 2026 tailoring study (180 runs) | 96.7% of unguarded LLM tailoring outputs had an unsupported claim | report |
| arXiv 2605.05257 | LangGraph "Resume Tailor" with a ChromaDB career vault | report, notes/tailoring_architecture |
| arXiv 2608.26171 | Guardrails + review: JD "trap" skills adopted 47% at baseline, 5% with guardrail, 2% after review | notes/tailoring_architecture |
| arXiv 2607.01457 | Layered "grounded optimization" to reduce hallucination in document rewriting | notes/tailoring_architecture |
| arXiv 2402.06221 (ResumeFlow) | LLM pipeline for resume generation and refinement | notes/tailoring_architecture |

## Open checks (from report section "Open questions")

17 checks need a Pakistani connection or a quick local test (Rozee/Mustakbil terms, JSON-LD, Mustakbil categories, Gmail consumer limits, Careerjet PK coverage, and others). See the report's table; tick them off here as they are done.
