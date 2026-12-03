# Pakistani Job Sources: Where Jobs Are Posted and How a Program Can Read Them (as of Nov 2026)

Method note: the sandbox's shell had no outbound access to most Pakistani hosts (curl through the proxy was refused for rozee.pk, ots.org.pk, etea.edu.pk, spsc.gov.pk and others), so robots.txt and pages were read through a web-fetch tool. Several ToS pages (Rozee, Mustakbil, LinkedIn) did not load: the fetch failed with "client_error" or "robots_disallowed". Many sources on the brief's list were not inspected within the tool budget, and the Gaps sections list them. Treat anything marked "unverified" as a lead to check by hand.

## 1. Private job boards (Rozee, Mustakbil, Indeed PK, LinkedIn, others): access, robots.txt, ToS, how to apply

### Takeaway
Rozee.pk and Mustakbil.com are the two most readable Pakistani boards. Both robots.txt files leave job pages crawlable for generic bots and point to sitemaps. Rozee blocks many datacenter IPs in practice, and several commercial Apify scrapers already exist for it. Indeed (pk.indeed.com) disallows /viewjob, /rss and its job paths for all bots. LinkedIn refuses automated fetching even of its robots.txt and legal pages. A student project should therefore rely on Rozee and Mustakbil sitemaps plus ATS JSON boards, and treat LinkedIn and Indeed as "user-pasted link only".

### Cited Findings
**Rozee.pk**
- The robots.txt, retrieved Nov 2026, blocks only `ahrefsbot` and `checkmarknetwork` entirely. For `User-agent: *` it disallows internal or language paths such as "Disallow: /hiring/", "Disallow: /people/", "Disallow: /page/" and "Disallow: /UR/". It does not disallow job listing pages, and it declares "sitemap: https://www.rozee.pk/sitemap/sitemap_index.xml". — [rozee.pk/robots.txt](https://www.rozee.pk/robots.txt)
- Commercial scrapers already target Rozee. The parsebird Apify actor "uses browser-based scraping to navigate search results" and "visits each job's detail page" for description, skills, experience and deadline. It needs "No login or authentication". Its documented fields include `job_id, title, company, location, salary, contract_type, experience, skills, description_text, date_posted, applyBy`, plus internal fields such as `cityId_exact, careerLevel_Id, jobSource`, which suggests an underlying structured index or API. — [Apify parsebird/rozeepk-jobs-scraper](https://apify.com/parsebird/rozeepk-jobs-scraper.md)
- The same actor notes: "Rozee.pk currently blocks many datacenter IPs, so residential proxies are selected by default." It costs about $0.001 per job. — [Apify parsebird](https://apify.com/parsebird/rozeepk-jobs-scraper.md)
- At least five other Rozee scrapers exist on Apify (soft_alexist, shahidirfan, maximedupre, memo23), and there is an open-source GitHub scraper (NomanSiddiqui0000/Rozee.pk-jobs-Scrapper). — [Apify search results](https://apify.com/maximedupre/rozee-pk-jobs-scraper), [memo23](https://apify.com/memo23/rozee-scraper), [GitHub mirror](https://github.imc.re/NomanSiddiqui0000/Rozee.pk-jobs-Scrapper)
- Rozee's Terms page is at https://www.rozee.pk/site/termsConditions, but the fetch failed, so the scraping clauses could not be quoted. — [rozee.pk terms](https://www.rozee.pk/site/termsConditions)

**Mustakbil.com**
- The robots.txt allows everything for generic crawlers except `/clearCache`, `/content/images/ads/`, company-review submission pages and `/people`. It points to a sitemap index on sitemaps.mustakbil.com. It fully blocks "SEO and scraping bots" by name: Ahrefs, Semrush, DataForSeo, MJ12bot, DotBot, PetalBot and others. — [mustakbil.com/robots.txt](https://www.mustakbil.com/robots.txt)
- The Terms page could not be fetched ("client_error"). — [mustakbil.com/terms](https://www.mustakbil.com/terms)

**Indeed Pakistan (pk.indeed.com)**
- The `User-agent: *` section allows only the root and pagination (`start=0..90`). It disallows "/viewjob", "/m/viewjob", "/job/", "/jobs/title", "/rss", "/*?rss", "/api/getrecjobs", "/jobroll" and about 50 "/jobs/XX/" country paths. — [pk.indeed.com/robots.txt](https://pk.indeed.com/robots.txt)
- Pakistani tech employers such as 10Pearls keep company pages on pk.indeed.com. — [pk.indeed.com/cmp/10pearls-2](https://pk.indeed.com/cmp/10pearls-2)

**LinkedIn**
- The fetch tool refused both https://www.linkedin.com/robots.txt and the User Agreement with "robots_disallowed". LinkedIn blocks automated agents even from reading these pages. — [linkedin.com/robots.txt](https://www.linkedin.com/robots.txt), [linkedin.com/legal/user-agreement](https://www.linkedin.com/legal/user-agreement)

### Inferences
- Rozee is the largest Pakistan-specific source a program can realistically read. Use the sitemap to discover job URLs, then parse each job page (check for JSON-LD JobPosting; not verified). Expect IP blocking from cloud hosts, so running from a student's home connection at a low request rate is more realistic than running in the cloud.
- Applying through Rozee, Mustakbil or LinkedIn requires a logged-in account. Automating that is almost certainly against their terms (LinkedIn's User Agreement is widely known to ban bots and scraping, but this could not be quoted here). The agent should prepare the application, with a tailored CV and cover letter, and hand off to the human to click submit.
- Indeed's robots.txt makes job detail pages off-limits to bots. Its old public Publisher API is not a current option (unverified, see Gaps).

### Gaps
- Not inspected: BrightSpyre, Glassdoor PK, Bayt (Pakistan), Jobz.pk, PaperPK, Careerokay, Garaj, Jobee, Pakistan Jobs Bank, and newer 2024-2026 platforms. Their robots.txt, ToS, size, JSON-LD and apply methods remain unknown from this pass.
- Rozee and Mustakbil ToS clauses on scraping and automated applications could not be quoted because the fetches failed. Check them by hand in a browser.
- Whether Rozee or Mustakbil job pages embed schema.org JobPosting JSON-LD was not verified. Check in a browser with view-source.
- Rozee and Mustakbil job counts and size were not found from a primary source in this pass.
- LinkedIn's exact User Agreement 8.2 wording was not retrievable.

## 2. Government jobs (NJP, FPSC, PPSC, KPPSC, SPSC, NTS, PTS, ETEA, OTS): feeds, APIs, application process

### Takeaway
Government hiring is portal-based and tied to identity. NJP requires CNIC plus PAK-ID verification. FPSC and PPSC need online applications with fees paid through a PSID/1Link challan via banks, JazzCash or EasyPaisa. None of the pages checked mention an RSS feed or API, and announcements are often PDFs. An agent can discover and summarise government jobs and remind users of deadlines, but it cannot and should not apply on a user's behalf.

### Cited Findings
- NJP (National Job Portal) was launched in Sept 2020 by MoITT as an "automated" portal for public and private sector jobs. — [ProPakistani, 8 Sep 2020](https://propakistani.pk/2020/09/08/pakistan-govt-launches-first-ever-automated-national-job-portal/), [MoITT project page](https://moitt.gov.pk/ProjectDetail/MDUyYjI5YmMtM2U0ZC00ODBiLThiMGMtNDdhMmJiNGExOWI0)
- To register on NJP, users "complete verification with your CNIC and PAK-ID credentials to create a candidate profile". To apply, they open a job, "fill in your CV sections, and submit before the closing date". The help page mentions no API, RSS or data feed. Helpdesk: info@njp.gov.pk. — [njp.gov.pk/help](https://njp.gov.pk/help)
- PPSC: "PPSC has introduced the feature of Online Fee Collection". Fees are paid via ATM, mobile or internet banking, JazzCash, EasyPaisa or 1Link bank branches using a PSID under the "GoPb" biller. "Fee deposited on old Challan Form (32-A) of PPSC, Bank Draft, Pay Order and Cheque is not acceptable." — [ppsc.gop.pk/jobs.aspx](https://www.ppsc.gop.pk/jobs.aspx); procedure PDF: [PPSC Online Application Procedure](https://ppsc.gop.pk/(S(43kp5vkp2x4i25nnxxw0kmp5))/Misc_Uploading/PPSC%20Online%20Application%20Procedure.pdf)
- FPSC publishes instructions and online-fee notices as PDFs, revised frequently. Examples: "Instructions to the candidates – updated on 12.8.2026" and a public notice on online fee payment dated Sept 2025. — [FPSC instructions 12.8.2026](https://fpsc.gov.pk/uploads/content/1786609635992_Instructions_to_the_candidates_-_updated_on_12.8.2026.pdf), [FPSC online fee notice 2025](https://www.fpsc.gov.pk/assets/media/2025-09-08-04-24-30-Public-Notice-Online-Fee-Payment.pdf)
- KPPSC has an online-instructions page for online applications. — [kppsc.gov.pk/online_instructions](https://kppsc.gov.pk/online_instructions)
- Third-party aggregators such as ilmkidunya and gotest.com.pk republish FPSC, PMS and NJP notices, for example "PMS Test Fee 2026: Rs 1,000 PSID Challan". — [ilmkidunya PMS fees](https://www.ilmkidunya.com/pms/exam-fees.aspx), [gotest NJP 2026](https://gotest.com.pk/?p=117019)

### Inferences
- Government job data is mostly HTML tables plus PDF advertisements, so ingestion needs PDF parsing or OCR (newspaper ads are often images).
- Each application involves CNIC identity verification, often PAK-ID, and payment. Automating it would mean handling the user's identity credentials and money, so it is unsuitable for a student agent. Scope it to "discover, summarise, deadline reminder, document checklist".

### Gaps
- robots.txt for the government sites could not be retrieved (the proxy refused SPSC, ETEA and OTS hosts). NTS and PTS application flows were not checked.
- No evidence was found for or against RSS or APIs on FPSC, SPSC, KPPSC, NTS, PTS, ETEA or OTS. The absence of a mention is not proof of absence.
- NJP's current job volume was not found.

## 3. Tech hiring channels: company career pages and the ATS behind them

### Takeaway
Some Pakistani tech firms host jobs on public ATS boards. 10Pearls uses Workable (apply.workable.com/10pearls), which even exposes an llms.txt and a jobs.md feed, and was showing 0 open roles when fetched. Public ATS boards (Workable, Greenhouse, Lever) are the cleanest, ToS-friendly machine-readable source for tech roles. The ATS for the other firms was not confirmed in this pass.

### Cited Findings
- 10Pearls' Workable board publishes https://apply.workable.com/10pearls/llms.txt, which links a markdown feed `GET https://apply.workable.com/10pearls/jobs.md`. When fetched it listed 0 open jobs and no Pakistan locations. — [10Pearls Workable llms.txt](https://apply.workable.com/10pearls/llms.txt)
- Systems Limited runs its own careers site (systemsltd.com/careers). The search did not find a Greenhouse, Lever or Workable board for it. — [systemsltd.com/careers](https://systemsltd.com/careers)
- Folio3 has its own careers page. — [folio3.com/career](https://www.folio3.com/career)

### Inferences
- A "company watchlist" module that polls known ATS endpoints is low-risk and stable. Greenhouse, Lever and Workable boards are designed to be public, and their public JSON endpoints are well known in developer practice but were not verified here. Students can add Pakistani firms as they discover each firm's board.

### Gaps
- ATS not confirmed for Systems Ltd, Arbisoft, NetSol, Devsinc or Folio3.
- Not researched: Facebook groups and WhatsApp/Telegram job channels, university portals (PUCIT/PU), remote platforms (Upwork, Deel, Remote.com, Turing), and how common email-with-CV applications are. No sources were collected on these, so they should go to a follow-up pass. Email applications ("send CV to hr@...") are widely seen in Pakistani ads, but this is unverified here.

## 4. Legal context: PECA 2016 and the Personal Data Protection Bill

### Takeaway
As of Aug 2026, Pakistan still had no enacted personal data protection law. The most recent formal draft is the MoITT's revised 2023 PDPB. Cabinet approval was reported in July 2023, followed by repeated delays. PECA 2016's specifics on unauthorised access were not retrieved in this pass.

### Cited Findings
- Express Tribune, 24 Aug 2026: "Pakistan can no longer afford to delay the enactment of a comprehensive Personal Data Protection Law". It refers to a "substantially revised draft" published by MoITT in 2023 and says "The legislative groundwork has therefore largely been completed". — [Tribune, Aug 2026](https://tribune.com.pk/story/2625470/pakistan-can-no-longer-wait-for-personal-data-protection-law)
- Earlier reporting covers cabinet approval of the bill (Tribune story 2428142, 2023) and later delays (ARY News; ProPakistani, 19 Mar 2025: MoITT "sets new deadline for finalizing" the PDPB). — [Tribune cabinet nod](https://tribune.com.pk/story/2428142/bill-on-personal-data-privacy-gets-cabinet-nod), [ARY delay](https://arynews.tv/approval-of-personal-data-protection-bill-further-delayed/), [ProPakistani Mar 2025](https://propakistani.pk/2025/03/19/ministry-of-it-sets-new-deadline-for-finalizing-personal-data-protection-bill/)
- Pakistan approved a National AI Policy in Dec 2025, and commentators note that "major legal and data protection gaps remain". — [The Friday Times, 12 Dec 2025](https://www.thefridaytimes.com/12-Dec-2025/pakistan-approves-first-national-ai-policy-major-legal-data-protection-gaps-remain)

### Inferences
- Reading public, logged-out job listings at a polite rate, while respecting robots.txt, is a low legal risk in Pakistan today. The main exposure is contractual: site ToS and account bans. Logging in as the user with automation, or getting around blocks with residential proxies, increases both ToS and PECA-style "unauthorised access" risk.
- The agent stores users' CVs and CNIC-adjacent data. Designing to the draft PDPB principles (consent, purpose limitation, local storage) is prudent even before enactment.

### Gaps
- The exact text of PECA 2016 sections (for example s.3 unauthorised access to an information system or data, and s.4 unauthorised copying or transmission) was not fetched or quoted here. Verify from the official PECA text before citing.
- No Pakistani case law on web scraping was found.
