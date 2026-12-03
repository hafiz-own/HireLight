# Pakistan tech job sources beyond the general boards (as of Nov 2026)

Method note: Fetching robots.txt directly with curl was blocked in this environment, and the shared WebFetch budget ran out partway through (proxy said "web-fetch budget for this session is exhausted: 100 per hour"). Several sites were never fetched: Afiniti careers and Systems Ltd careers returned "robots.txt could not be read", Upwork developer docs gave a client error, and OpenWebNinja/JSearch was blocked by the budget. Facts below come only from pages that were fetched or seen in search results. Anything unverified is listed under Gaps or marked as an inference.

## Pakistan tech-specific job sites, communities and remote-hiring platforms

### Takeaway
Pakistan has a few small tech-only boards (PakTechJobs, ITJobsInPakistan) that offer no feed or API and would need HTML scraping. The more useful machine-readable sources are platforms that publish open data: Wellfound (sitemap, and robots.txt allows /jobs and /location pages), Glassdoor PK (has listings, but robots.txt blocks many job paths and search), Remotebase (its roles are on a public Workable board), and the Reddit job communities. Government and incubator boards (NIC, P@SHA, PSEB) send most postings through NJP, Rozee or news posts. They do not run their own feeds.

### Cited Findings
**PakTechJobs (paktechjobs.com)**
- Calls itself "Pakistan's #1 Tech Job Board" for software, AI and IT jobs, with salary guides, WhatsApp resume review and a weekly email newsletter ("Tech Jobs Pakistan Weekly") — [PakTechJobs](https://www.paktechjobs.com/)
- Activity: claims "100+" jobs. The job and company counters showed no figures when fetched. The owner is not named, and the contact address is a Gmail one — [PakTechJobs](https://www.paktechjobs.com/)
- Access: the page mentions no RSS, API or feed. Its outbound links are only internal pages, WhatsApp and mailto, with no ATS links. Developers can use it without signing up, and employers post free after registering — [PakTechJobs](https://www.paktechjobs.com/)
- Robots/ToS: not fetched, because the fetch budget ran out.

**ITJobsInPakistan (itjobsinpakistan.com)**
- An IT and tech job board for Lahore, Islamabad, Karachi and Rawalpindi covering software, design, SEO, digital marketing and business development. It also offers a CV maker and a blog — [ITJobsInPakistan](https://www.itjobsinpakistan.com/)
- Activity: claims "13,033+ open jobs" that are "updated every day". The homepage "Recent Jobs" shows 15 posts without dates, so recency could not be checked — [ITJobsInPakistan](https://www.itjobsinpakistan.com/)
- Access: no RSS, API or export is mentioned. There is an email newsletter and a Facebook page. Candidates apply on-site with a free account (email, Facebook or Google login) and upload a CV or build one — [ITJobsInPakistan](https://www.itjobsinpakistan.com/)

**Glassdoor (Pakistan, IN192)**
- Active Pakistan listings: "372 computer software engineer Jobs in Pakistan, November 2026", and another search page says "1,166 software engineers Jobs in Pakistan" — [Glassdoor search 1](https://www.glassdoor.com/Job/pakistan-computer-software-engineer-jobs-SRCH_IL.0,8_IN192_KO9,35.htm), [Glassdoor search 2](https://www.glassdoor.com/Job/pakistan-software-engineers-jobs-SRCH_IL.0,8_IN192_KO9,27.htm)
- robots.txt (User-agent: *) includes "Disallow: /jobview/", "Disallow: /Job/*_IP*" (paginated job SERPs), "Disallow: /job-listing/*_IE*.htm", "Disallow: /job-listing/JV.htm?*", "Disallow: /Jobs/*_P*.htm*", "Disallow: /partners/jobs/", "Disallow: /search/". The fetched content showed no Sitemap line — [Glassdoor robots.txt](https://www.glassdoor.com/robots.txt)
- Inference: page 1 of a /Job/...SRCH_ URL is not disallowed, but pagination and job-view pages are. Glassdoor is also a heavily anti-bot site, so it is not a practical source for a program.

**Wellfound (formerly AngelList Talent)**
- Has a Pakistan location page that lists startups and roles: [wellfound.com/location/pakistan-asia](https://wellfound.com/location/pakistan-asia), which is paginated ([page 2](https://wellfound.com/location/pakistan-asia?page=2)). 10Pearls has a company page — [Wellfound 10Pearls](https://wellfound.com/company/10pearls)
- robots.txt quoted lines: "User-agent: *", "Disallow: /_jobs/", "Disallow: /*?jobId=*", "Disallow: /*?jobSlug=*", "Disallow: /*?role=*", "Disallow: /jobs/applications", "Disallow: /jobs/signup", "Disallow: /search", "Disallow: /embed/", "Sitemap: https://wellfound.com/sitemap.xml.gz". Nothing disallows /jobs as a whole or /location, and there are no Allow lines — [Wellfound robots.txt](https://wellfound.com/robots.txt)
- Access: the sitemap is open. Applying requires a Wellfound candidate account, and the /jobs/applications path is blocked. Wellfound is known for strong bot protection (an inference, not tested here).

**Remotebase (Pakistani-founded remote hiring platform)**
- Posts roles on a public Workable board, slug **remotebase**. Examples include Backend Developer (Nodejs), Software Engineer-Backend (Python FastAPI), React Native Developer and Technical Recruiter — [Workable remotebase job](https://apply.workable.com/remotebase/jobs/view/DC46A6BB84.md), [Python FastAPI role](https://apply.workable.com/remotebase/jobs/view/06609A8540.md), [React Native role](https://apply.workable.com/remotebase/jobs/view/EA21727854.md)
- Its roles are copied to Built In, Himalayas and jobs.workable.com — [Built In example](https://builtin.com/job/ai-native-developer/7833472), [Himalayas](https://himalayas.app/companies/remotebase/jobs/senior-nodejs-developer), [jobs.workable.com](https://jobs.workable.com/jobs/f4794df1-3a84-4bb3-b636-1d6f3b0796f2.md)
- Access: Workable's .md job pages are readable without a browser, so the general Workable public-board method applies.

**Reddit communities**
- Subreddits where job posts and job-hunt threads appear: r/developersPak (very active, posts within minutes), r/PakistanTechJobs (started Oct 2024, and its "top" page showed posts within the hour) and r/PakistaniTech — [r/developersPak mirror](https://redlib.hackliberty.org/r/developersPak/new), [r/PakistanTechJobs welcome post mirror](https://redlib.hbubli.cc/r/PakistanTechJobs/comments/1g9b54u/welcome_to_pakistantechjobs), [r/PakistanTechJobs top](https://redlib.hbubli.cc/r/PakistanTechJobs/top)
- Inference: Reddit offers per-subreddit RSS (/r/NAME/new/.rss) and an OAuth API. Reddit's 2023+ Data API terms limit free commercial use. Neither was verified in this session.

**Aggregators seen in search that cover Pakistan remote and tech roles**
- Remote Rocketship has a Pakistan software-engineer page — [Remote Rocketship](https://www.remoterocketship.com/country/pakistan/jobs/software-engineer)
- startup.jobs has a Pakistan hiring-trends page — [startup.jobs](https://startup.jobs/locations/pakistan/trends)
- jobspipe.dev has Pakistan technology pages — [jobspipe.dev](https://jobspipe.dev/technologies/github/pk)
- Qureos publishes guides to Pakistan recruitment platforms (Qureos is itself a hiring platform active in PK) — [Qureos](https://www.qureos.com/hiring-guide/top-recruitment-platforms-in-pakistan)

**NIC / incubators / P@SHA / PSEB**
- NIC Islamabad replaced its career fair with a startup "matchmaking expo" (Tribune, May 2026). This points to event-based hiring, not a job board — [Express Tribune](https://tribune.com.pk/story/2601655/islamabads-nic-swaps-traditional-career-fair-for-startup-matchmaking-expo)
- Islamabad NIC Founders Fair connected startups with students through live hiring — [Daily Ausaf](https://dailyausaf.com/en/news/islamabad-nic-founders-fair-connects-startups-with-students-through-live-hiring-and-networking/)
- NIC jobs themselves appear on NJP and news sites rather than on an NIC-run board, e.g. [NJP job 8195](https://njp.gov.pk/jobs/8195) and [CW Pakistan NIC Karachi post](https://cwpakistan.com/nic-karachi-hiring-manager-accounts-and-finance-to-lead-financial-governance-across-innovation-programmes/). Ignite (MoITT) handed management of NIC Islamabad to Pakistan Services Ltd (Hashoo Group) in Feb 2024 — [ProPakistani](https://propakistani.pk/2024/02/07/ignite-inks-agreement-with-pakistan-services-limited-hashoo-group-to-manage-national-incubation-center-islamabad/)
- PSEB's own vacancies are collected by sites like ilmkidunya — [ilmkidunya PSEB jobs](https://www.ilmkidunya.com/jobs/pakistan-software-export-board)

### Inferences
- Among PK-specific tech boards, ITJobsInPakistan claims the most listings. Neither it nor PakTechJobs offers feeds, so both would need HTML scraping after checking robots.txt and ToS, which was not possible here.
- A Pakistan job agent gets more value from company ATS boards (next section) and from Wellfound's sitemap than from the small local tech boards.

### Gaps
- Not checked because of the tool and budget limits: Hirestream as a standalone job board, Jobee.pk, Garaj, Careerokay, Kaam.pk, Zeenah, P@SHA job board, Tech Destination Pakistan, DigiSkills, the LUMS/NUST/FAST/PUCIT career portals, Turing, Arc, Toptal, Crossover, Andela, and Deel/Remote. No current source found confirms that a P@SHA or NIC-run job board exists in 2026.
- robots.txt and ToS were not obtained for PakTechJobs, ITJobsInPakistan or Remotebase.
- Upwork API: search showed Upwork's GraphQL developer docs ([Upwork developer](https://www.upwork.com/developer/documentation/graphql)), but the page fetch failed, so access rules and job-search query status are unverified. Third-party Apify scrapers for Upwork exist ([example](https://apify.com/wyle/upwork-jobs-scraper.md)), which suggests there is no easy open job feed (an inference).

## Big Pakistani software companies: career pages and ATS

### Takeaway
Pakistani employers use a mix of ATSs. Several have public, machine-readable boards: Careem (Greenhouse `careem`), Motive (Greenhouse `gomotive`), Devsinc (Workable `devsinc-17`), 10Pearls (Workable `10pearls`, with a Greenhouse `10pearls` posting also seen), Remotebase (Workable `remotebase`) and VentureDive (JazzHR `venturedive.applytojob.com`). Others use PK-local or self-hosted systems that are harder to read: Arbisoft uses Hirestream (a JS app), i2c uses a self-hosted portal that looks like OpenCATS, and Contour Software uses its own /jobs page.

### Cited Findings
| Company | ATS / board | Slug / URL | Notes |
|---|---|---|---|
| Careem | Greenhouse | `careem` | Example job "Senior Software Engineer I - Backend" lists Amman, Islamabad, Karachi and Lahore. The form asks for current and expected monthly salary — [Greenhouse](https://job-boards.greenhouse.io/careem/jobs/8620291002) |
| Motive (KeepTruckin) | Greenhouse | `gomotive` | Technical Support Engineer lists Islamabad, Karachi, Lahore and Pakistan-Remote. The form requires a **CNIC number** and salary expectations — [Greenhouse](https://job-boards.greenhouse.io/gomotive/jobs/6903824002) |
| 10Pearls | Workable (also a Greenhouse posting) | `10pearls` | Workable llms.txt showed **0 current openings** when fetched and gives the feed `GET https://apply.workable.com/10pearls/jobs.md` — [Workable llms.txt](https://apply.workable.com/10pearls/llms.txt). A Greenhouse posting exists at [job-boards.greenhouse.io/10pearls](https://job-boards.greenhouse.io/10pearls/jobs/4527793005), so the active board may be Greenhouse |
| Devsinc | Workable | `devsinc-17` | [apply.workable.com/devsinc-17](https://apply.workable.com/devsinc-17/), and the careers page is [devsinc.com/career](https://devsinc.com/career/) |
| VentureDive | JazzHR | `venturedive` (venturedive.applytojob.com) | [VentureDive career page](https://venturedive.applytojob.com/apply) |
| Arbisoft | Hirestream (PK-built ATS) | `arbisoft.hirestream.io` | The careers page's only hiring link is https://arbisoft.hirestream.io/careers/ — [Arbisoft careers](https://arbisoft.com/careers). The Hirestream page renders client-side ("You need to enable javascript to run this app") and has no JSON-LD in its static HTML — [Hirestream](https://arbisoft.hirestream.io/careers/) |
| i2c Inc. | Self-hosted portal (careers.i2cinc.com) | — | "70+ Open positions", Lahore office. Apply via https://careers.i2cinc.com/careers/, and resume registration is at `index.php?m=careers&p=register` — [i2c careers](https://www.i2cinc.com/who-we-are/supercharge-your-career/) |
| Contour Software | Own site | contour-software.com/jobs/ | Names no ATS. Locations are Karachi, Lahore, Islamabad and Toronto — [Contour careers](https://contour-software.com/careers/) |
| Remotebase | Workable | `remotebase` | See the previous section — [Workable](https://apply.workable.com/remotebase/jobs/view/DC46A6BB84.md) |
| Afiniti | careers.afiniti.com (has a /lahore page) | — | Not fetched: robots.txt was unreachable — [Afiniti Lahore](https://careers.afiniti.com/lahore), [Afiniti careers](https://www.afiniti.com/careers/) |
| Systems Limited | dev.systemsltd.com/careers | — | Not fetched: robots.txt was unreachable — [Systems Ltd careers](https://dev.systemsltd.com/careers) |

- Other employers seen on Greenhouse or Lever with Pakistan roles: Speechify (Greenhouse `speechify`, "Software Engineer, Platform - Islamabad, Pakistan") — [Greenhouse](https://job-boards.greenhouse.io/speechify/jobs/5974395004). Smart Working Solutions (Lever `smart-working-solutions`, remote) — [Lever](https://jobs.lever.co/smart-working-solutions)

### Inferences
- The `index.php?m=careers&p=register` URL pattern at i2c matches the open-source OpenCATS careers module. That would mean server-rendered HTML with no JSON API (an inference from the URL pattern only).
- Hirestream boards (`<company>.hirestream.io`) are a JS single-page app, so they probably call an internal JSON API. That endpoint would need browser devtools to find and is not a documented public API.
- The Greenhouse/Workable/Lever public-board APIs (covered elsewhere) apply directly to the careem, gomotive, 10pearls, devsinc-17 and remotebase slugs. JazzHR applytojob.com pages are HTML.
- A required CNIC field (Motive) means an auto-apply agent would handle national ID data. Candidates should approve every submission themselves.

### Gaps
- No ATS was confirmed for NetSol, Folio3, Tkxel, Securiti, Educative, Emumba, Confiz, Techlogix, Bazaar, Daraz, Jazz, Teradata PK, Grayhat or Bitsol. Searches returned nothing usable and the fetch budget ran out. Educative and Securiti are US-headquartered and commonly use Greenhouse/Lever-type ATSs, but this was **not verified**.
- Number of open Pakistan roles per board was not counted, except i2c's "70+" and 10Pearls Workable at 0.

## Google for Jobs as a meta-source

### Takeaway
Paid and freemium APIs that wrap Google for Jobs exist (OpenWebNinja JSearch, SerpApi, DataForSEO, Bright Data, Scrapingdog). Search results show Google-for-Jobs-style coverage of Pakistan listings is likely, but this session could not confirm the PK country parameter or the free-tier quotas.

### Cited Findings
- OpenWebNinja sells JSearch, described as a "Google for Jobs Search API", and also a separate Google for Jobs API. It is also offered on Apify — [OpenWebNinja JSearch](https://openwebninja.com/api/jsearch), [OpenWebNinja Google for Jobs](https://www.openwebninja.com/api/google-for-jobs), [Apify JSearch](https://apify.com/openweb-ninja/jsearch)
- Other Google Jobs SERP APIs: DataForSEO — [docs](https://docs.dataforseo.com/v3/serp/google/jobs/overview/?bash); Bright Data — [product](https://brightdata.com/products/serp-api/google-search/jobs); Scrapingdog — [product](https://www.scrapingdog.com/google-jobs-api)
- A third-party page addresses "is JSearch API free" — [jobspipe.dev](https://jobspipe.dev/answers/is-jsearch-api-free) (not fetched, so contents unverified)

### Inferences
- PK job boards (Rozee, Indeed PK, Glassdoor) and Greenhouse/Workable pages publish JobPosting structured data, which Google for Jobs collects. A Google Jobs API query like "software engineer Lahore" would therefore pull many sources at once. Free-tier volumes are typically small, around hundreds of requests a month (unverified).

### Gaps
- Not verified: JSearch's free-tier quota, whether `country=pk` is supported, and whether Google for Jobs is enabled for google.com.pk. The fetch budget ran out before the OpenWebNinja page loaded.

## Existing open-source scrapers and aggregators for Pakistani jobs

### Takeaway
Most existing tools target Rozee.pk and are paid Apify actors. Open-source GitHub projects are small one-off scrapers (e.g. a Rozee.pk scraper by NomanSiddiqui0000). No maintained open-source Pakistani tech-job aggregator was found.

### Cited Findings
- Apify actors for Rozee.pk: parsebird/rozeepk-jobs-scraper, soft_alexist/rozee-jobs-search-scraper, memo23/rozee-scraper ("Jobs, Salaries, Skills & Companies"), maximedupre/rozee-pk-jobs-scraper (with a "Public Pakistan job data" example) and shahidirfan/rozeepk-jobs-scraper — [parsebird](https://apify.com/parsebird/rozeepk-jobs-scraper), [soft_alexist](https://apify.com/soft_alexist/rozee-jobs-search-scraper), [memo23](https://apify.com/memo23/rozee-scraper), [maximedupre](https://apify.com/maximedupre/rozee-pk-jobs-scraper), [shahidirfan](https://apify.com/shahidirfan/rozeepk-jobs-scraper)
- A generic "Pakistan Jobs" Apify actor — [autonomous_pennywhistle/pakistan-jobs](https://apify.com/autonomous_pennywhistle/pakistan-jobs.md)
- GitHub: NomanSiddiqui0000/Rozee.pk-jobs-Scrapper — [ecosyste.ms listing](https://awesome.ecosyste.ms/projects/github.com%2Fnomansiddiqui0000%2Frozee.pk-jobs-scrapper), [mirror](https://github.imc.re/NomanSiddiqui0000/Rozee.pk-jobs-Scrapper)
- An AWS Marketplace listing also showed up in the Pakistan jobs search — [AWS Marketplace](https://aws.amazon.com/marketplace/pp/prodview-4sdawfdmavmdm) (contents not checked)

### Inferences
- Many Rozee scrapers exist, which suggests Rozee has no public API. That fits the coverage elsewhere.

### Gaps
- No "Degree2Job" project or source list was found. No GitHub search covering Hirestream, PakTechJobs or Wellfound-PK aggregators turned up results.
