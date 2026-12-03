# Free / no-key remote-job APIs, extra ATS boards and search APIs for a Pakistan-based job agent (as of 22 Nov 2026)

Method note: research done 2026-11-22. This note follows on from `job_apis_linkedin.md` (Greenhouse, Lever, Adzuna, Careerjet, Jooble, SerpApi, JSearch, Google CSE, LinkedIn, JobSpy), which it does not repeat. Live GET tests were tried with `curl` from the research sandbox. Every host returned `CONNECT tunnel failed, response 403` because the sandbox's egress proxy only allows certain hosts. That is a limit of the sandbox, not evidence about the APIs, so **no endpoint in this note was live-tested**. Every claim below comes from official docs pages or GitHub READMEs, or from secondary sources where marked.

## 1. More ATS public job boards (Ashby, Workable, SmartRecruiters, Recruitee, BambooHR, Personio, Teamtailor)

### Takeaway
Ashby's public Job Posting API is confirmed from its official docs: no key, one GET per company board, and structured `isRemote`/`workplaceType`/`addressCountry` fields, so "remote + country" filtering is straightforward. Workable has a keyless widget endpoint, but it is documented only by third parties. SmartRecruiters' official docs now describe its Posting API with API key or OAuth auth, so whether it is keyless is unconfirmed. Recruitee, BambooHR, Personio and Teamtailor could not be verified in this session.

### Cited Findings
- Ashby: `GET https://api.ashbyhq.com/posting-api/job-board/{JOB_BOARD_NAME}?includeCompensation=true`. `{JOB_BOARD_NAME}` is the last path part of `https://jobs.ashbyhq.com/{name}`. The docs describe no authentication — [Ashby Job Postings API docs](https://developers.ashbyhq.com/docs/public-job-posting-api)
- Ashby response fields: `apiVersion`; `jobs[]` with `title`, `location`, `secondaryLocations[]` (with `address.addressCountry`), `department`, `team`, `isRemote` (true for Remote or Hybrid), `workplaceType` (OnSite/Remote/Hybrid), `employmentType` (FullTime/PartTime/Intern/Contract/Temporary), `descriptionHtml`, `descriptionPlain`, `publishedAt`, `address.postalAddress.addressCountry`, `jobUrl`, `applyUrl`, `isListed`, and `compensation` (when requested). The docs list no rate limits or terms. The docs' field table and example disagree on where `compensation` sits (inside each job or at the top level) — [Ashby docs](https://developers.ashbyhq.com/docs/public-job-posting-api)
- Workable (secondary source, a developer blog, no official doc found): `GET https://www.workable.com/api/accounts/{slug}?details=true` (also `/locations` and `/departments`) may redirect to `https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true`. No key. Job fields: `title`, `url`, `shortlink`, `location` (`location_str`), `locations[]` (with `country`/`country_name`), `experience`, `published_on`, `created_at`, `state`, plus `description`/`full_description` with details=true. The remote flags `telecommuting`/`workplace_type` were inferred from the author's code and are not documented. The article year was not shown — [DEV: Integration with Workable public jobs API](https://dev.to/zsevic/integration-with-workable-public-jobs-api-3nk4)
- SmartRecruiters: the official Posting API page says it "supports both API Key and OAuth 2.0 Client Credentials authentication" and that OAuth tokens need the `internal_postings_read` scope. The page does not give the endpoint URL or say whether public postings can be read without auth — [SmartRecruiters Posting API](https://developers.smartrecruiters.com/docs/posting-api); endpoint list: [SmartRecruiters endpoints](https://developers.smartrecruiters.com/docs/endpoints) (not read)
- Third-party scrapers advertise SmartRecruiters as a "keyless API" (`api.smartrecruiters.com/v1/companies/{id}/postings`), which suggests the public GET still works without a key. Unconfirmed from official docs — [DEV: SmartRecruiters jobs scraper, one keyless API](https://dev.to/devil_scrapes/smartrecruiters-jobs-scraper-pull-any-employers-postings-from-one-keyless-api-4hfd) (title only, not read)
- Arbeitnow (see section 2) gets its jobs from Greenhouse, SmartRecruiters, Join.com, Teamtailor, Recruitee and Comeet, which suggests those ATSs expose machine-readable feeds — [Arbeitnow job board API blog](https://www.arbeitnow.com/blog/job-board-api)

### Inferences
- Ashby is the best second ATS to add after Greenhouse and Lever. `workplaceType == "Remote"` plus an empty or non-US `addressCountry` (or a location string containing "Anywhere/Worldwide/APAC/Asia/Pakistan") is a usable Pakistan-eligibility heuristic. However, Remote alone usually means remote within a stated country, so the location text still has to be checked.
- Like Greenhouse and Lever, these ATS endpoints are read-only for job seekers. Applying means opening `applyUrl`/`url` for the human.

### Gaps
- Recruitee (`https://{company}.recruitee.com/api/offers/`), BambooHR (`https://{company}.bamboohr.com/careers/list`), Personio (`https://{company}.jobs.personio.de/xml`) and Teamtailor (RSS/JSON on the career site): no official documentation was read in this session. The URL shapes come from prior knowledge and are unconfirmed.
- No rate limits are published for Ashby, Workable or SmartRecruiters public reads.
- The official SmartRecruiters public-postings endpoint and whether it needs auth are unconfirmed.

## 2. Remote job boards with free APIs (Remotive, RemoteOK, Arbeitnow, Himalayas, Jobicy, WWR, The Muse, Working Nomads, HN Algolia)

### Takeaway
Four remote boards have confirmed keyless APIs with clear terms: Himalayas (best fit, with a `worldwide`/`country` search filter and an explicit "empty locationRestrictions = worldwide"), Jobicy (`geo=apac` / `geo=anywhere`), Remotive (`candidate_required_location` field), and RemoteOK. All require visible attribution and a link back. Himalayas and Remotive forbid passing their jobs on to other job boards or aggregators, and Remotive delays jobs by 24 hours. A personal or classroom agent that displays jobs with credit and links is within the stated terms of all four.

### Cited Findings
**Himalayas**
- Endpoints: browse `https://himalayas.app/jobs/api`, search `https://himalayas.app/jobs/api/search`, single job `https://himalayas.app/jobs/api/companies/:company/jobs/:slug` — [Himalayas Remote Jobs API docs](https://himalayas.app/docs/remote-jobs-api)
- Browse params: `cursor` (preferred, from `nextCursor`), `limit` (default 20, max 20), `offset` (deprecated). Search params: `q`, `country`, `worldwide`, `exclude_worldwide`, `seniority`, `employment_type`, `company`, `timezone`, `sort`, `page` — [Himalayas docs](https://himalayas.app/docs/remote-jobs-api)
- Auth: "No API key is required". An optional free key (Bearer) gives "60 requests per minute and 10,000 per UTC day for the account". Unkeyed callers share one public allowance (number not given). Cached responses don't count. Data is "cached and refreshed every 24 hours" — [Himalayas docs](https://himalayas.app/docs/remote-jobs-api)
- Fields: title, excerpt, company name/slug/logo, employment type, min/max salary, currency, salary period, seniority, `locationRestrictions` ("empty array means worldwide"), `timezoneRestrictions` (empty = all timezones), categories, description, pubDate, expiryDate, `applicationLink`, guid — [Himalayas docs](https://himalayas.app/docs/remote-jobs-api)
- Terms: "Display visible Himalayas source credit" with a visible link back to himalayas.app. "Every Apply action must use the API's applicationLink". "You can show the jobs on your own job board, site or app without asking us first". "Do not pass them on to other job boards, aggregators, Google Jobs or LinkedIn Jobs". The obligations "apply to commercial and personal integrations". Full terms are at himalayas.app/terms#api (not read) — [Himalayas docs](https://himalayas.app/docs/remote-jobs-api)

**Jobicy**
- `GET https://jobicy.com/api/v2/remote-jobs`, "Authentication is not required". Params: `count` (1–200, default 200), `geo` (examples `usa`, `europe`, `apac`, `anywhere`, `canada`; full list via `?get=locations`), `industry` (e.g. `engineering`, `data-science`), `tag` (3–50 chars) — [Jobicy remote-jobs-api README](https://github.com/Jobicy/remote-jobs-api)
- Fields: `id`, `url`, `jobSlug`, `jobTitle`, `companyName`, `companyLogo`, `jobIndustry`, `jobType`, `jobGeo`, `jobLevel`, `jobExcerpt`, `jobDescription` (HTML), `pubDate`, `salaryMin`, `salaryMax`, `salaryCurrency`, `salaryPeriod` — [Jobicy README](https://github.com/Jobicy/remote-jobs-api)
- Limits and terms: no published quota. "Do not schedule automated polling more frequently than once per hour". You may use listings "in your own products ... without requesting individual permission". You must "Keep Jobicy as the original source and preserve the canonical Jobicy job URL". Removing attribution is prohibited. The MIT license covers code only, not listings. High-volume commercial use needs contact — [Jobicy README](https://github.com/Jobicy/remote-jobs-api)

**Remotive**
- `GET https://remotive.com/api/remote-jobs` with optional `category` (list at `/api/remote-jobs/categories`), `company_name`, `search`, `limit`. The response has `0-legal-notice`, `job-count` and `jobs[]` with `id`, `url`, `title`, `company_name`, `company_logo`, `category`, `job_type`, `publication_date`, `candidate_required_location`, `salary` (free text, often empty), `description` — [Remotive remote-jobs-api README](https://github.com/remotive-com/remote-jobs-api)
- Limits: fetch "max. 4 times a day"; "excessive requests (more than 2x per minute) will be blocked" — [Remotive README](https://github.com/remotive-com/remote-jobs-api)
- Terms: you must "link back to the URL found on Remotive AND mention Remotive as a source". "Please do not submit Remotive jobs to third Party websites" (Jooble, Neuvoo, Google Jobs, LinkedIn Jobs named). "Jobs displayed are delayed by 24 hours". Using jobs to collect signups or emails breaches the terms. API access can be terminated. A private paid API exists — [Remotive README](https://github.com/remotive-com/remote-jobs-api)
- The previous note's fetch tool could not reach this endpoint (robots_disallowed). That was a limit of the tool, not of the API — [job_apis_linkedin.md, this folder]

**RemoteOK**
- RemoteOK Terms: you must "link back with a web hyperlink or in-app hyperlink to our site" and the link must appear "on the page or app screen where you use the data from our APIs or site". The Terms say nothing about rate limits or commercial use — [RemoteOK Terms](https://www.remoteok.com/legal)
- Endpoint `GET https://remoteok.com/api` returns the whole current board as one JSON array. The first element is a legal notice, not a job. Fields include tags, numeric `salary_min`/`salary_max` and ISO dates (secondary source) — [DEV: Four remote job boards have free public APIs](https://dev.to/scrapemint/four-remote-job-boards-have-free-public-apis-here-is-one-schema-for-all-of-them-j1f)

**Arbeitnow**
- `https://www.arbeitnow.com/api/job-board-api` (UK version `https://www.arbeitnow.co.uk/api/job-board-api`) "requires no API key". It supports a `visa_sponsorship=true|false` filter, and jobs carry a `remote` field. Focus: "some of the latest jobs in Europe". Data comes from ATSs (Greenhouse, SmartRecruiters, Join.com, Team Tailor, Recruitee, Comeet). The page states no rate limits or terms. Full docs are in a Postman collection (not read) — [Arbeitnow job board API blog](https://www.arbeitnow.com/blog/job-board-api)

**We Work Remotely**
- RSS `https://weworkremotely.com/remote-jobs.rss`. The company is embedded in the title as "Company: Role". Non-standard `<region>`, `<skills>` and `<category>` tags hold region data (secondary source; WWR's own terms not read) — [DEV: Four remote job boards](https://dev.to/scrapemint/four-remote-job-boards-have-free-public-apis-here-is-one-schema-for-all-of-them-j1f)

### Inferences
- Pakistan reachability, ranked: (1) Himalayas `search?worldwide=true` or `country=Pakistan` (the `country` and `worldwide` params exist; the exact accepted value format for Pakistan is unconfirmed); (2) Jobicy `geo=anywhere` and `geo=apac`; (3) Remotive, filtered client-side on `candidate_required_location` containing "Worldwide", "Anywhere", "Asia", "APAC" or "Pakistan"; (4) RemoteOK and WWR, filtered on location/region text. Arbeitnow is Europe-focused, so it is low value except for its `visa_sponsorship=true` filter for students targeting relocation.
- One schema for the agent: normalize into {source, source_url, title, company, location_eligibility, salary, posted_at, apply_url}, store `source` + `source_url` to satisfy attribution, and poll at most hourly (Jobicy) or 4×/day (Remotive) with a local cache.
- "Do not redistribute to other aggregators" (Himalayas, Remotive) means the student agent must not republish a public combined feed. A per-user private assistant that links back is the clearest compliant shape.

### Gaps
- The Muse (`https://www.themuse.com/api/public/jobs`): no official doc page was retrieved. Rate limits (historically quoted as 500/hour unkeyed, 3,600/hour with key) and location filters are unconfirmed for 2026. Its jobs are mostly US.
- Working Nomads API (`https://www.workingnomads.com/api/exposed_jobs/`): not verified.
- HN "Who is hiring" via Algolia (`https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring`, then `items/{id}` for comments): not verified in this session. Endpoint shape is from prior knowledge, rate limit unconfirmed.
- WWR's official terms on using its RSS feed were not read.
- Himalayas' full API terms (himalayas.app/terms#api) and its unkeyed allowance number were not read.
- No live test of any endpoint was possible (sandbox proxy blocked egress).

## 3. Search APIs for discovery (e.g. `site:rozee.pk`): Tavily, Brave, Exa, ddgs, SearXNG

### Takeaway
As of Nov 2026, the most generous no-card free search options are Tavily (1,000 credits/month, no credit card) and Exa ($10/month free credit, up to 2,500 Lite searches, no payment method). Brave dropped its free tier in Feb 2026 and now gives $5/month credit (~1,000 queries) but needs a credit card and Brave attribution. `ddgs` is a free, keyless metasearch library, but it is "for educational purposes only" and subject to rate limits. It suits a classroom fallback.

### Cited Findings
- Tavily: free plan 1,000 API credits/month, no credit card. Basic search = 1 credit, advanced = 2 credits. Extract = 1 credit per 5 successful URLs (basic), 2 per 5 (advanced). Pay-as-you-go $0.008/credit. Rate limits and `include_domains` not stated on that page — [Tavily API credits docs](https://docs.tavily.com/documentation/api-credits.md)
- Brave: no separate free plan. Each API includes "$5 in free credits monthly", prepaid. Search costs $5.00 per 1,000 requests, capacity 50 req/s. Storage/caching rights and attribution are not stated on the pricing page — [Brave Search API pricing docs](https://api-dashboard.search.brave.com/documentation/pricing)
- Brave removed the free Search API tier in February 2026. The $5 monthly credit covers ~1,000 queries, and developers keep the credit only if they publicly attribute Brave. A card is required and is billed above the credit with no listed spending cap (article dated 8 June 2026) — [Implicator: Brave drops free search API tier](https://www.implicator.ai/brave-drops-free-search-api-tier-puts-all-developers-on-metered-billing/)
- Exa: $10 in credits (up to 2,500 Lite searches) on signup, no payment method required, and the free balance "resets to $10 on the first of every month". Lite/instant $4 per 1k, auto/fast $7 per 1k, deep $12–15 per 1k (up to 10 results per request). Standard QPS not listed. Request params are in the OpenAPI spec (`https://exa.ai/docs/exa-spec.yaml`, not read) — [Exa pricing docs](https://exa.ai/docs/reference/pricing.md)
- ddgs (Dux Distributed Global Search): "A metasearch library that aggregates results from diverse web search services". text() backends: bing, brave, duckduckgo, google, mojeek, mullvad_brave, mullvad_google, yandex, yahoo, wikipedia. `pip install -U ddgs`; `DDGS().text(query, max_results=5)`. Raises `RatelimitException` when rate-limited. Some backends may be unavailable "due to rate limiting or ISP blocking in certain countries" (proxy suggested). Disclaimer: "This library is for educational purposes only." The 9.5.0 page notes a newer 9.16.1 release — [PyPI ddgs 9.5.0](https://pypi.org/project/ddgs/9.5.0/)
- Google Custom Search JSON API is closed to new customers and shuts down 1 Jan 2027, as covered in the previous note — [Google CSE overview](https://developers.google.com/custom-search/v1/overview?hl=en)

### Inferences
- Recommended discovery stack for students: Tavily (1,000/month, no card) as the primary `site:rozee.pk OR site:mustakbil.com ...` discovery tool, which already has a LangChain integration. Exa as a second free source. `ddgs` as a keyless fallback for local demos only, with explicit caching and back-off on `RatelimitException`. Brave only if a student can attach a card.
- ddgs is unofficial scraping of search engines, and the "educational purposes only" disclaimer fits a lab but not a product. It may hit ISP blocks in Pakistan (the page mentions country blocking in general, not Pakistan specifically).
- Search APIs return URLs and snippets. Fetching the actual rozee.pk job pages is still scraping and subject to that site's ToS/robots.

### Gaps
- Tavily rate limits and whether `include_domains` is on the free tier were not confirmed from that docs page. Tavily's terms on caching and commercial use were not read.
- Brave's exact attribution wording and data-storage terms were not read on an official page (only a secondary article).
- SearXNG self-hosted: not researched in this session. It is generally free (open source), but upstream engines rate-limit or CAPTCHA self-hosted instances. Unconfirmed.
- ddgs: no published numeric rate limit. Real behaviour from Pakistani ISPs is untested.
- Exa standard-plan QPS is not listed.
