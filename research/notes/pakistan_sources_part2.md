# Pakistani Job Sources, Part 2: Gaps Left by the First Pass (as of 22 Nov 2026)

Method note: the sandbox shell cannot reach Pakistani hosts. Every curl attempt failed with "CONNECT tunnel failed, response 403" from the agent proxy, for rozee.pk, mustakbil.com, brightspyre.com, jobz.pk, bayt.com, paperpk.com, careerokay.com, garaj.pk and jobee.pk. Pages were therefore read through a web-fetch tool. That tool returns converted text, not raw HTML, so "no JSON-LD seen" means none was found in the converted output. It does not prove the raw page source has none. Fetches that failed are listed as such. The tool budget (about 20 calls) was spent before several sources could be checked; they are listed in the Gaps sections.

## 1. Other private job boards (BrightSpyre, Bayt, Glassdoor PK, Jobz.pk, PaperPK, Careerokay, Garaj, Jobee, newer platforms)

### Takeaway
Two of these boards could be read. BrightSpyre is a modest job board (about 199 open jobs) whose robots.txt does not block its job pages. Jobz.pk allows all crawlers ("User-agent: * / Allow: /") and mostly re-publishes newspaper ads, often as scanned images, so a reader would need OCR to get the apply details. Bayt, PaperPK and Glassdoor PK could not be fetched. Careerokay, Garaj, Jobee and Pakistan Jobs Bank were not inspected.

### Cited Findings
**BrightSpyre**
- brightspyre.com redirects (302) to resume.brightspyre.com. — [brightspyre.com](https://www.brightspyre.com/)
- robots.txt has one group, `User-agent: *`. It disallows /admin/, /cgi-bin/, /connection/, /cp/, /employer/, /images/, /include/, /stylesheets/, /uploadtor/ and /user/, and it lists no sitemap. Job paths (/jobs/...) are not disallowed. — [brightspyre.com/robots.txt](https://www.brightspyre.com/robots.txt)
- The homepage says "Check and apply on 199 open positions" and claims more than 1.6M active users and about 10k sign-ups a month. Job URLs look like `https://resume.brightspyre.com/jobs/ywnb_IGsUj5BZQwqrUaaDZGpKbgt`. The sample listings lean toward health, development and NGO, procurement and environment roles. The page mentions Log in / Sign up and a /job-alerts page, but no RSS feed and no application email. — [resume.brightspyre.com](https://resume.brightspyre.com/)

**Jobz.pk**
- robots.txt sets crawl delays for ahrefsbot, yaanibot, trovitBot and SemrushBot (2s) and PetalBot (1s). For everyone else it says "User-agent: * / Allow: /". — [jobz.pk/robots.txt](https://www.jobz.pk/robots.txt)
- The site says its government listings are "collected from daily Pakistani newspapers". It covers Jang, Dawn, The News, NTS and PPSC, plus direct employer posts. No RSS link was seen on the homepage. — [jobz.pk](https://www.jobz.pk/)
- Example 1, a private job: "Upload CV to Apply" links to `/member/apply-for-job.php?job_id=789529`, and the page says "You must need to Login to apply on this job online". No email, WhatsApp or postal method is given, and no JobPosting markup was seen (only meta, OpenGraph and Twitter tags). The listing was posted on 18 Nov 2026. — [jobz.pk office assistant 789529](https://www.jobz.pk/office-assistant-required-leather-legend_jobs-789529.html)
- Example 2, NBP Peshawar: the ad is a scanned image (790201_1.jpg) from The News, Karachi edition, page 3, 22 Nov 2026, sourced from e.thenews.pk. The page says to apply "as per details in job advertisement" and warns: "Govt jobs may not be applied online here." The deadline reads "02 December, 2026 or as per paper ad." — [jobz.pk NBP 790201](https://www.jobz.pk/national-bank-of-pakistan-nbp-peshawar-job-2026_jobs-790201.html)

**Bayt, PaperPK, Glassdoor PK**
- The bayt.com robots.txt fetch failed (client_error). — [bayt.com/robots.txt](https://www.bayt.com/robots.txt)
- The paperpk.com robots.txt fetch failed (client_error). — [paperpk.com/robots.txt](https://www.paperpk.com/robots.txt)
- The glassdoor.com.pk robots.txt could not be read ("ROBOTS_UNREACHABLE"), so the page was not fetched. — [glassdoor.com.pk/robots.txt](https://www.glassdoor.com.pk/robots.txt)

**Government-adjacent portal found**
- The Punjab Job Center (https://jobcenter.punjab.gov.pk) is run by the Punjab Labour & HR Department with PITB and the Directorate General of Labour Welfare. A "Punjab Job Portal" was exhibited alongside it at ITU Lahore (article dated 9 Apr 2026). — [PITB news](https://pitb.gov.pk/node/11078)

### Inferences
- Jobz.pk (and probably PaperPK, which works the same way but was not verified) is the realistic way to cover newspaper jobs. The listing text is thin, and the real apply instructions sit inside the ad image, so the pipeline needs OCR or a vision LLM on the ad image. robots.txt permits this.
- BrightSpyre is small but permitted. It is useful for the NGO and development sector.

### Gaps
- Not inspected: Careerokay, Garaj, Jobee, Pakistan Jobs Bank, Bayt PK pages, Glassdoor PK, PaperPK pages, and the Jang, Dawn and Express job pages directly. No 2024-2026 new platforms were identified, beyond Punjab Job Center and Qureos (which appeared only as a career-guide search result: [qureos.com](https://qureos.com/career-guide/how-to-find-jobs-in-pakistan)).
- No ToS pages for these sites were read.

## 2. Do Rozee.pk and Mustakbil job pages have JobPosting JSON-LD?

### Takeaway
Rozee job pages could not be fetched at all (client_error, and the proxy returned 403), so this question is still open. A Mustakbil job page showed no JobPosting data in the converted text. More usefully, Mustakbil publishes an RSS feed (rss.mustakbil.com) with structured job fields, which is a better ingestion route than scraping.

### Cited Findings
- Two Rozee job pages failed with client_error: [laravel-developer-lahore-jobs-1891485](https://www.rozee.pk/laravel-developer-lahore-jobs-1891485) and [senior-full-stack-web-app-developer-lahore-jobs-1943944](https://www.rozee.pk/senior-full-stack-web-app-developer-lahore-jobs-1943944). Rozee job URLs follow the pattern `rozee.pk/<slug>-jobs-<id>`, per search results.
- The Mustakbil job page 1438272 (Sales Person, Chiyoda Auto Lamp, Lahore; posted 21 Nov 2026; "Apply by 28 Nov 2026") showed no JobPosting JSON-LD in the fetched content. It has an "Apply now" button and says "Free to apply. Only this employer sees your application." — [mustakbil.com/jobs/job/1438272](https://www.mustakbil.com/jobs/job/1438272)
- The Mustakbil footer links an RSS feed, `rss.mustakbil.com/jobs-rss?c=162`. The jobseekers page claims "140K+ jobs posted", "15M+ applications processed" and "100K+ employers". Applying is tied to an account and a saved resume (sign-up via email, Google, Facebook, LinkedIn or Microsoft). — [mustakbil.com/jobseekers](https://www.mustakbil.com/jobseekers)
- The feed is RSS 2.0 and held at least 67 items when fetched. Each item has title, description, guid, link, pubdate, category, company, city, country, dc:creator, ogimage, content:encoded and referencenumber. It has quirks: the tag is lowercase `<pubdate>`, `&#x2B;0000` appears inside CDATA in dates, and `&amp;` appears inside CDATA in titles. Item links look like `https://www.mustakbil.com/jobs/job/1438284`. — [rss.mustakbil.com/jobs-rss?c=162](https://rss.mustakbil.com/jobs-rss?c=162)

### Inferences
- Use the Mustakbil RSS with a lenient parser (feedparser handles case and entity problems). Vary the `c=` category parameter to cover more categories. That parameter was not explored.
- For Rozee, verify JSON-LD by hand in a browser (view-source, search "JobPosting") from a Pakistani residential connection.

### Gaps
- Rozee JSON-LD status is unknown. Whether Mustakbil's raw HTML has JSON-LD that the fetch tool stripped is also unknown.
- The meaning of `c=162` and the full list of categories are unknown.

## 3. Testing services (NTS, PTS, ETEA, OTS, SPSC): application flow and feeds

### Takeaway
NTS uses a portal account (CNIC, email, mobile), downloadable fee challans paid at banks or by mobile wallet, and roll-number slips downloaded from the portal. No feed was found. PTS, ETEA, OTS and SPSC were not verified in this pass; the first pass could not reach the ETEA, OTS and SPSC hosts either. Aggregators (ilmkidunya, gotest.com.pk, jobz.pk) re-publish test announcements and roll-number slip notices.

### Cited Findings
- NTS registration is at https://portal.nts.org.pk/register and needs full name, CNIC, email and mobile. The steps are: upload a photo, choose a test from the project list, enter academic details, and pick a test date and centre. The fee voucher (challan) is paid at HBL, MCB or Meezan, through internet or mobile banking, or via JazzCash or easypaisa. Roll-number slips are downloaded from the portal. No RSS or feed is mentioned. (Secondary source: ilmkidunya.) — [ilmkidunya NTS apply online](https://www.ilmkidunya.com/nts/apply-online)
- Aggregators track NTS roll-number slips and NAT and GAT registrations for 2026. — [gotest NAT 2026-VII](https://gotest.com.pk/nts/nts-national-aptitude-test-nat-vii-online-registration/), [jobz.pk NTS roll no slip](https://www.jobz.pk/nts/roll-no-slip/), [ilmkidunya NTS roll number slip](https://www.ilmkidunya.com/roll-number-slips/nts-roll-number-slip.aspx)

### Inferences
- As with FPSC and PPSC, the flow involves CNIC identity and payment, so the agent should only discover jobs, send deadline and roll-slip reminders, and prepare a checklist. The aggregators are the de facto "feed".

### Gaps
- The PTS, ETEA, OTS and SPSC application flows, and their robots.txt files, were not checked within the budget.

## 4. Informal channels and how common email-with-CV applications are

### Takeaway
WhatsApp Channels for Pakistani jobs are plentiful (many whatsapp.com/channel links surfaced, and Jobz.pk runs its own). ProPakistani has written about hiring through Facebook groups. This pass found no quantified evidence on email-versus-form share. In the small sample, the Jobz.pk private listing and the Mustakbil listing used on-site forms, and the newspaper ad hid its apply method inside an image.

### Cited Findings
- Search surfaced several Pakistani job WhatsApp channels, for example [channel 0029VabLEb7A89MicWdlbJ1Q](https://whatsapp.com/channel/0029VabLEb7A89MicWdlbJ1Q), [0029Va8VLRhJZg4FldcfZd16](https://whatsapp.com/channel/0029Va8VLRhJZg4FldcfZd16) and [0029VaHXiXSA89MZbcJOm43l](https://whatsapp.com/channel/0029VaHXiXSA89MZbcJOm43l). Their contents were not opened.
- Jobz.pk job pages carry a "Join Now" link to Jobz.pk's own WhatsApp channel. — [jobz.pk 789529](https://www.jobz.pk/office-assistant-required-leather-legend_jobs-789529.html)
- A ProPakistani blog covers hiring talent through Facebook. — [ProPakistani problog](https://propakistani.pk/problog/forget-upwork-hire-top-talent-through-facebook-with-these-tips/)
- Sample tally, small and not statistically meaningful:
  - Jobz.pk private job: login plus CV upload form, no email ([source](https://www.jobz.pk/office-assistant-required-leather-legend_jobs-789529.html)).
  - Jobz.pk NBP newspaper ad: method only in the scanned image ([source](https://www.jobz.pk/national-bank-of-pakistan-nbp-peshawar-job-2026_jobs-790201.html)).
  - Mustakbil job 1438272: on-site "Apply now" ([source](https://www.mustakbil.com/jobs/job/1438272)).
  - Mustakbil RSS: none of the roughly 67 visible descriptions mentioned emailing a CV, but many descriptions were truncated ([source](https://rss.mustakbil.com/jobs-rss?c=162)).
  - Rozee: could not sample.

### Inferences
- On the big boards the apply flow is on-site and needs login. "Email your CV to ..." is more likely in newspaper ads, LinkedIn posts and WhatsApp or Facebook posts. That is plausible but not quantified here. If true, an "email apply" tool (draft a tailored email with CV attached, human approves, sent from the user's Gmail) covers the channel that is most automatable and least ToS-risky.
- WhatsApp channels and Facebook groups have no public read API for third parties, so the realistic design is for the user to paste or forward posts and the agent to parse them.

### Gaps
- No quantitative source on the share of Pakistani job ads that ask for email applications.
- No Reddit threads (r/pakistan, r/PakistaniTech) were retrieved; the search returned none.
- Telegram channels were not researched.

## 5. Remote work routes for Pakistanis, and APIs

### Takeaway
Freelancing is large in Pakistan: ProPakistani headlined record earnings of $1.76bn in FY26 (the article itself did not load). For a program, the remote job boards with free public APIs are the cleanest source. Himalayas has a documented API with `country` and `worldwide` filters and `locationRestrictions` per job. Remotive has a public API with strict terms. Upwork, Fiverr, Toptal, Turing, Arc, Deel and Remote.com APIs were not verified in this pass.

### Cited Findings
- Headline: "Pakistani freelancers earn record $1.76 billion in FY26". The article fetch failed, so only the URL and title are confirmed. — [ProPakistani, 20 Jul 2026](https://propakistani.pk/2026/07/20/pakistani-freelancers-earn-record-1-76-billion-in-fy26/); similar headline: [Bol News](https://www.bolnews.com/latest-news/pakistans-freelancers-hit-record-1-76-billion-in-export-earnings/)
- Himalayas API endpoints:
  - `https://himalayas.app/jobs/api` browses the feed with cursor pagination, max 20 jobs per page.
  - `/jobs/api/search` takes `q, country, worldwide, exclude_worldwide, seniority, employment_type, company, timezone, sort, page`.
  - Each job has `locationRestrictions` (alpha2, name, slug); an empty list means worldwide.
  - With a free key the limit is 60 requests a minute and 10,000 a day, and data refreshes every 24h.
  - Terms: "Every Apply action must use the API's `applicationLink`", "Display visible Himalayas source credit", and "Do not pass them on to other job boards, aggregators, Google Jobs or LinkedIn Jobs".
  - Source: [himalayas.app/docs/remote-jobs-api](https://himalayas.app/docs/remote-jobs-api)
- Remotive public API terms: link back to and credit Remotive; jobs are "delayed by 24 hours"; do not submit its jobs to third-party sites (Jooble, Google Jobs, LinkedIn Jobs); collecting sign-ups with them breaches the terms; a paid private API is available. Documentation is on GitHub. — [remotive.com/remote-jobs/api](https://remotive.com/remote-jobs/api), [github remotive-com/remote-jobs-api](https://github.com/remotive-com/remote-jobs-api)
- A developer write-up says four remote job boards have free public APIs. Many Apify actors aggregate RemoteOK, We Work Remotely, Himalayas and Arbeitnow. — [dev.to scrapemint](https://dev.to/scrapemint/four-remote-job-boards-have-free-public-apis-here-is-one-schema-for-all-of-them-j1f), [Apify rowfeed/remote-jobs-api](https://apify.com/rowfeed/remote-jobs-api.md)

### Inferences
- For a "remote jobs open to Pakistan" module, call the Himalayas search with `worldwide=true` and/or `country=PK`, and filter Remotive's location field, which was not confirmed here. This is personal use, so the no-redistribution terms are fine as long as the agent shows source credit and uses the boards' apply links.
- Upwork and Fiverr are marketplaces with proposal and gig workflows, not job boards. Automating bids would very likely break their terms (unverified), so keep them out of auto-apply scope.

### Gaps
- Not verified: Upwork's GraphQL API access rules, Fiverr (believed to have no public API, unverified), Toptal, Turing, Arc, Deel and Remote.com job APIs, the RemoteOK API terms, and whether Remotive's `candidate_required_location` field exists.

## 6. University career portals and P@SHA/PSEB

### Takeaway
PUCIT posts jobs as a WordPress category ("Career Opportunities") on pucit.edu.pk. Such category pages usually have RSS, but this was not verified. PSEB and PITB jobs reach the public mainly through aggregators (ilmkidunya, eduvision, jobz.pk). NUST, FAST and LUMS career portals and the P@SHA job resources were not checked.

### Cited Findings
- PUCIT has a "Career Opportunities" category page. — [pucit.edu.pk/category/career-opportunities](https://pucit.edu.pk/category/career-opportunities/)
- PSEB vacancies are re-published by aggregators. — [ilmkidunya PSEB jobs 2026](https://www.ilmkidunya.com/jobs/pakistan-software-export-board), [jobz.pk PSEB](https://www.jobz.pk/pakistan-software-export-board-pseb-vacancies-2/)
- PITB IT jobs in 2026, with application deadlines of 4 Nov and 22 Nov 2026, appear on eduvision and ProPakistani. — [eduvision PITB jn-7110](https://www.eduvision.edu.pk/edu_news/punjab-information-technology-board-it-jobs-jn-7110), [ProPakistani 15 Jun 2026](https://propakistani.pk/2026/06/15/pitb-announces-multiple-jobs-across-punjab/)

### Inferences
- If pucit.edu.pk runs WordPress, `/category/career-opportunities/feed/` would give a free RSS feed. Test this before relying on it.

### Gaps
- NUST, FAST and LUMS career services portals, the P@SHA job board and PSEB's own job resources were not researched within the budget.
