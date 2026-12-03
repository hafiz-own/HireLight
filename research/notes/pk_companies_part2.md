# Pakistan job sources, part 2: more employers, local boards, remote platforms, university and government portals (as of Nov 2026)

Method note: This builds on pk_tech_job_sites.md and does not repeat it. Direct curl to ATS APIs was blocked in this environment (every Greenhouse probe returned HTTP 000), so the only checks possible were WebSearch and a few WebFetch calls. About 28 tool calls were used. One fetch failed: PUCIT's site returned "robots.txt could not be read". The biggest employers came first. Many companies on the list were never checked; they are listed under Gaps. A board slug counts as "confirmed" only where a live job URL on that ATS was seen.

## Companies: careers URL, ATS, slug, JSON endpoint, how to apply

### Takeaway
Four newly confirmed sources can be read by a program. **Educative** is on Lever (`educative`), and its public JSON API was fetched successfully. **Systems Limited** is on SAP SuccessFactors (`company=systemvent`). **Pakistan Single Window** is on Workable (`pakistan-single-window`). **Carbonteq** is on JazzHR (`carbonteq.applytojob.com`). **Securiti**'s Pakistan roles now appear on **Veeam's** careers site. **Daraz** runs its own careers.daraz.com site, which looks like SuccessFactors. **NetSol**, **Folio3** and **Afiniti** use their own websites with no public ATS, and Afiniti showed no Pakistan openings.

### Cited Findings
| Company | Careers URL | ATS / slug | Public JSON / feed | How you apply |
|---|---|---|---|---|
| Educative (Lahore/Islamabad) | jobs.lever.co/educative | **Lever, `educative`** — [Lever job](https://jobs.lever.co/educative/5ddd53be-d3fa-4c87-9402-bcf2fbcf65df) | **Works:** `https://api.lever.co/v0/postings/educative?mode=json`. It returned at least 9 postings (the response was cut off at 100k characters): Software Engineer (Entry-level), Senior Technical Content Engineers (Lahore and Islamabad), Product Manager, Product Designer, Graphic Designer, Community Manager, Content Marketing Associate (all Lahore), and Director of Finance and Operations (Bellevue, WA) — [Lever API](https://api.lever.co/v0/postings/educative?mode=json) | Lever form at `/apply` on each posting — [apply example](https://jobs.lever.co/educative/09b4532f-3645-41bf-8546-e05b3448b8a0/apply) |
| Systems Limited | [systemsltd.com/careers](https://systemsltd.com/careers) | **SAP SuccessFactors**, `career55.sapsf.eu`, company id **`systemvent`**. The listing URL is `https://career55.sapsf.eu/career?company=systemvent&career_ns=job_listing_summary&navBarLevel=JOB_SEARCH` — [Systems careers](https://systemsltd.com/careers) | No public JSON found. SuccessFactors career pages are server-rendered or JS (not tested) | Through the SuccessFactors portal ("Explore jobs"). Pakistan offices: Islamabad, Karachi, Multan, Faisalabad and Lahore. Systems also hires in the UK, UAE, Qatar, Egypt, KSA, South Africa, Kenya, Malaysia and Singapore — [Systems careers](https://systemsltd.com/careers). Its roles are copied to Rozee and Qureos — [Rozee](https://www.rozee.pk/application-support-specialist-jobs-1891572), [Qureos](https://app.qureos.com/jobs/banking-technical-analyst-1778470702232) |
| Securiti (Securiti.ai, now part of Veeam) | careers.veeam.com | Veeam's careers site. Karachi roles are posted as "DevOps Engineer- Securiti.ai" and "SDET- Securiti.ai" — [Veeam job](https://careers.veeam.com/job/karachi/devops-engineer-securiti-ai/22681/94692342944), [Veeam SDET](https://careers.veeam.com/job/karachi/sdet-securiti-ai/22681/94442122512), [Veeam Pakistan list](https://careers.veeam.com/location/pakistan-jobs/22681/1168579/2) | The URL pattern `/job/{city}/{title}/22681/{id}` points to a hosted careers-site vendor (inference, vendor not confirmed). The same roles are also on the General Catalyst portfolio board — [GC jobs](https://jobs.generalcatalyst.com/companies/securiti/jobs/77360908-sdet-securiti-ai) | Apply on Veeam's site |
| Daraz (Alibaba group) | careers.daraz.com | Own careers site. Job URLs look like `careers.daraz.com/job/{City}-{Title}-{zip}/{id}`. Examples: Senior BI Analyst, System Administrator (Cloud Solutions), Program Manager — [Daraz BI Analyst](https://careers.daraz.com/job/Karachi-Senior-BI-Analyst-75600/46743944), [Daraz SysAdmin](https://careers.daraz.com/job/System-Administrator-%28Cloud-Solutions%29/44310744) | Not checked. The URL shape matches SAP SuccessFactors Recruiting Marketing (jobs2web) career sites (inference) | Apply on careers.daraz.com |
| NetSol Technologies | careers.netsoltech.com | Self-hosted WordPress site (meta shows the Slider Revolution plugin). No ATS is named. Postings live at `/openings/{slug}/` and candidates register at `/member/` — [NetSol posting](https://careers.netsoltech.com/openings/information-security-specialist-endpoint-protection/) | No RSS link on the page. As a WordPress site, `/feed/` may exist (inference, untested) | Register or log in on the portal. The posting fetched was marked "expired" (apply-by date Oct 31, 2026, Lahore) — [NetSol posting](https://careers.netsoltech.com/openings/information-security-specialist-endpoint-protection/) |
| Folio3 | [folio3.com/careers](https://folio3.com/careers) | No ATS. Jobs are at `folio3.com/careers/{slug}`, with 5 current openings (e.g. Functional Consultant, IT Support Engineer, Trainee Functional Consultant Dynamics). Country filter: Pakistan, Riyadh, USA — [Folio3 careers](https://folio3.com/careers) | None | Every "Apply" button links to folio3.com/contact-us — [Folio3 careers](https://folio3.com/careers). A separate folio3.ai careers page exists — [folio3.ai](https://www.folio3.ai/careers) |
| Afiniti | [afiniti.com/careers](https://www.afiniti.com/careers) | Own site. Jobs are at `afiniti.com/job/?title=...` and all jobs at `afiniti.com/jobs/`. No Greenhouse, Lever or Workday links — [Afiniti careers](https://www.afiniti.com/careers) | None | Only 3 openings showed (DC, Dublin, London), none in Pakistan, though offices are listed in Islamabad, Karachi and Lahore — [Afiniti careers](https://www.afiniti.com/careers) |
| Pakistan Single Window (government-owned company, Karachi) | apply.workable.com/pakistan-single-window | **Workable, `pakistan-single-window`** — [Workable job "Sr. Software Engineer - III (Front-end)"](https://apply.workable.com/pakistan-single-window/jobs/view/EFD9202D4C.md) | The standard Workable endpoints apply: `apply.workable.com/api/v1/widget/accounts/pakistan-single-window` and `/pakistan-single-window/jobs.md` (pattern only, not fetched) | Workable form |
| Carbonteq (Lahore software house) | carbonteq.applytojob.com | **JazzHR, `carbonteq`** — [Associate Software Engineer](https://carbonteq.applytojob.com/apply/hyuqlKJnAv/) | JazzHR pages are HTML, with no public JSON | JazzHR form |
| Smart Working Solutions (remote, PK-tagged roles) | jobs.lever.co/smart-working-solutions | Lever. Roles are tagged "[AS264] PK" — [Lever](https://jobs.lever.co/smart-working-solutions/2bfc90b1-f2e3-4d37-9874-cf66a92d148d/apply) | `api.lever.co/v0/postings/smart-working-solutions` (pattern, not fetched) | Lever form |
| Tkxel | No careers or ATS page found | Its jobs appear on Rozee, jobz.pk, Bayt and JobLeads — [jobz.pk Tkxel](https://www.jobz.pk/tkxel-custom-software-development-vacancies/), [jobz.pk DevOps](https://www.jobz.pk/devops-engineer-job-at-tkxel_jobs-598129.html), [Remote Rocketship Tkxel](https://remoterocketship.com/company/tkxel) | — | Through the boards |
| Nisum (Pakistan offices) | [nisum.com/careers/careers-pakistan](https://nisum.com/careers/careers-pakistan) | Not checked | — | — |

### Inferences
- Educative's Lever API is a ready-made, polite feed of real Lahore and Islamabad tech jobs, and it was the only JSON endpoint confirmed live in this session.
- Large PK enterprises (Systems, Daraz, and probably Jazz/Veon and TRG/IBEX) lean on SAP SuccessFactors or other enterprise suites, which have no simple public JSON. For these, the practical choices are the Rozee/Qureos copies of their jobs or Google-for-Jobs aggregation.
- Mid-size PK software houses (Folio3, Tkxel, NetSol) often have no ATS at all. Their jobs mostly appear on Rozee, jobz.pk and LinkedIn.

### Gaps
- Not checked because of the call budget: Emumba, Confiz, Techlogix, Bazaar, Jazz, Contour (already in part 1), Teradata PK, Ebryx, Xgrid, Zameen/Emaan, SadaPay, NayaPay, Abhi, Tajir, Airlift (status), Turing Pakistan office, Gaditek, Cubix, Mindstorm, PureLogics, Tintash, Codeninja, DPL, Kalsoft, TRG, IBEX, Ciklum PK, S&P Global PK, Visionet. A search for Emumba, Tkxel and Confiz returned only aggregator pages ([scoutify Emumba](https://scoutify.com/companies/emumba/), [catalitium Confiz](https://catalitium.com/companies/confiz)).
- Daraz's ATS vendor and any RSS feed, and the vendor behind Veeam's careers site, are inferred from URL shapes only.
- Educative's full posting count is unknown because the API response was cut off.

## Local boards not yet checked

### Takeaway
None of the boards checked offers a feed or API. Jobee.pk is a general board (and charity) with free employer ads, not a tech board. No usable 2026 source was found for Garaj, Kaam.pk, Zeenah or Bayrozgar. Hirestream has no public job board that searches across companies, only per-company subdomains. Two more PK-relevant boards turned up: Hired.pk (which carries enterprise IT roles) and Mustakbil.

### Cited Findings
- **Jobee.pk:** "a job board and charity for people with mental health issues", with unlimited free ads and paid packages — [Workello review](https://workello.com/top-job-boards-in-pakistan), [Jobee hiring solutions](https://jobee.pk/home/hiringsolutions)
- **Careerokay:** publishes content such as "job websites in Pakistan" articles and has Indie Hackers and SlideShare profiles. It looks content and SEO-led, and no job feed was found — [Careerokay article](https://careerokay.com/article/job-websites-in-pakistan-90162), [Indie Hackers](https://www.indiehackers.com/careerokay)
- **Hirestream:** searching for a hirestream.io public job board found no board that spans companies, only the per-company pattern seen in part 1 (arbisoft.hirestream.io) — [search results incl. startup.jobs, Wellfound](https://startup.jobs/locations/pakistan/trends)
- **Hired.pk:** carries senior IT and infra roles (e.g. Lead Backend & Infra Developer, Senior VDI Engineer, Senior Data Engineer) — [Hired.pk job](https://hired.pk/jobs/view/lead-backend-infra-developer-115513.html), [Hired.pk home](https://hired.pk/)
- **Mustakbil.com:** started in 2004, operates in 15+ countries, has an IT category, offers free and paid ads, and its resume database is paid — [Workello](https://workello.com/top-job-boards-in-pakistan), [Mustakbil IT jobs](https://www.mustakbil.com/jobs/pakistan/information-technology)
- **Other general PK boards** in the Workello list (no feeds or APIs mentioned): Jobz.pk (about 1.3M monthly visits), Rozee (about 750k), PakistanJobs.pk, JobsAlert.pk, Bayt — [Workello](https://workello.com/top-job-boards-in-pakistan)
- **Qureos** (app.qureos.com) copies many PK enterprise jobs, e.g. Systems Ltd and Afiniti-linked compliance roles — [Qureos job](https://app.qureos.com/jobs/compliance-specialist-hr-1755142398570)
- **Government regional portals:** iWork4Sindh (Sindh Information Department) also lists private-sector jobs — [iwork4sindh](https://iwork4sindh.com/job/senior-compliance-specialist). KPITB lists active jobs — [KPITB](https://kpitb.gov.pk/active-jobs)

### Inferences
- For a tech-focused agent, Hired.pk, Qureos and Mustakbil may be worth more than Jobee or Careerokay. All would need HTML scraping after a robots.txt and ToS check.

### Gaps
- Garaj, Kaam.pk, Zeenah and Bayrozgar: no usable source was found in search. They may be defunct, very small or misnamed.
- robots.txt and ToS for PakTechJobs, ITJobsInPakistan, Jobee, Hired.pk and Mustakbil were not fetched (budget).

## Remote platforms open to Pakistanis

### Takeaway
Turing has a Pakistan page and a profile-then-vetting model with no feed. Upwork has an official GraphQL API, but job search over it needs an approved API key, and many paid Apify scrapers exist. Arc.dev has a Pakistan locale page. Toptal, Crossover, Andela and Deel/Remote were not checked directly.

### Cited Findings
- **Turing:** has a page at turing.com/jobs/remote-jobs-in-pakistan. You create a profile (skills, salary expectations), then take a seniority assessment, a tech stack test, a live coding challenge and a technical interview before being matched to jobs. It is free for developers. It typically asks for 3+ years of experience, a degree or equivalent, English at about B1, and roughly 4 hours of overlap with US hours. Contracts include "AI Consultant" (up to 3 months, extendable to 10) and "Turing Intelligence" full-time. No API or feed is mentioned, and no pay currency is stated — [Turing PK page](https://www.turing.com/jobs/remote-jobs-in-pakistan). Earlier press on Turing and Pakistani developers — [Daily Times](https://dailytimes.com.pk/960674/turing-to-support-pakistanis-getting-remote-jobs-in-top-us-firms/)
- **Upwork:** has an official GraphQL developer platform with API docs — [Upwork developer docs](https://www.upwork.com/developer/documentation/graphql), [API reference](https://www.upwork.com/developer/documentation/graphql/api/docs/index.html). Several paid Apify actors scrape Upwork jobs — [wyle](https://apify.com/wyle/upwork-jobs-scraper.md), [scraptivo](https://apify.com/scraptivo/upwork-jobs-scraper.md), [khadinakbar](https://apify.com/khadinakbar/upwork-job-scraper.md). A Conduct Atlas page tracks changes to Upwork's ToS — [conductatlas diff](https://conductatlas.com/diff/upwork/upwork-terms-of-service/5116/7060/)
- **Arc.dev:** has a Pakistan locale (arc.dev/en-pk), and its WordPress blog exposes wp-json — [Arc en-pk](https://arc.dev/en-pk/hire-developers/technical-recruitment), [Arc wp-json](https://arc.dev/employer-blog/wp-json/wp/v2/posts/2342)

### Inferences
- Turing, Toptal, Arc and Andela are talent pools where you get vetted once and are then matched. A copilot can only help a user sign up and prepare for the vetting. It cannot pull a list of jobs.
- Upwork: the many scraper actors suggest the official API is not an easy open job feed. API access needs an approved key, and the ToS restrict scraping (not verified this session).

### Gaps
- Not fetched: Upwork API key approval and job-search scope for 2026, Toptal, Crossover (which runs public job pages and skills tests), Andela, Deel/Remote-hosted job boards, and Wellfound's apply flow (part 1 covered its robots.txt).

## University and government tech portals

### Takeaway
Tech Destination Pakistan (PSEB) runs TECH Connect. It matches overseas Pakistanis with PSEB IT firms for business development and is not a job board. PUCIT posts jobs in a WordPress "career-opportunities" category with more than 100 pages, but its feed could not be fetched. DigiSkills and the NUST, FAST and LUMS portals were not checked.

### Cited Findings
- **Tech Destination Pakistan / TECH Connect (PSEB):** matchmaking between PK IT firms and overseas Pakistani professionals, who act as sales and marketing leads. You register at portal.techdestination.com/auth/register, and Commercial Counselors curate members. It has no job listings — [TECH Connect](https://techdestination.com/?p=2624)
- **National Job Portal (NJP)**, a MoITT project, was relaunched for government jobs — [MoITT NJP](https://moitt.gov.pk/ProjectDetail/MDUyYjI5YmMtM2U0ZC00ODBiLThiMGMtNDdhMmJiNGExOWI0), [CW Pakistan](https://cwpakistan.com/national-job-portal-pakistan-relaunched-apply-online-for-government-jobs-nationwide/)
- **PUCIT:** posts job ads in the WordPress category `pucit.edu.pk/category/career-opportunities/`, which is paginated to at least page 103 — [PUCIT p.103](https://pucit.edu.pk/category/career-opportunities/page/103/). Fetching `/category/career-opportunities/feed/` failed: "robots.txt could not be read" — [attempted feed](https://pucit.edu.pk/category/career-opportunities/feed/)
- **DigiSkills:** only an old job-fair item turned up (with SZABIST, 2020) — [OyeYeah](https://www.oyeyeah.com/events/digiskills-collaborates-with-szabist-on-job-fair-2020/amp/)

### Inferences
- The PUCIT category is standard WordPress, so a `/feed/` RSS probably exists once robots.txt is reachable (unverified).

### Gaps
- Not checked: NUST, FAST and LUMS career portals and their feeds, DigiSkills' 2026 job or freelancing portal, and P@SHA.
