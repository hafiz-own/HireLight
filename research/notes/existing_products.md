# Existing AI job-search and auto-apply products and open-source projects (as of Nov 2026)

Scope note: research done 2026-11-22. Many pricing and comparison figures come from competitor blogs (LoopCV, Careery, Resumly, Jobright), which are interested parties. Each finding is flagged where relevant. GitHub API access was not available in this session, so repo stats come from third-party mirrors (ecosyste.ms, SourcePulse) and differ by snapshot date.

## 1. Commercial tools: what each automates vs. leaves to the human

### Takeaway
The market splits three ways. (a) Mass auto-apply bots or services: LazyApply, AIApply, JobCopilot, LoopCV, JobHire, Sonara (relaunched by BOLD), and managed services like Careery. (b) Match-gated agents: Jobright Agent, US-only. (c) Human-in-the-loop copilots: Simplify Copilot autofill, Teal, Huntr, Careerflow. These tailor resumes, autofill forms and track applications, but the human clicks submit. Almost everything is US/EU-focused and works through a browser extension, server-side browser automation of employer ATS forms (Greenhouse, Lever, Workday, Ashby), or the user's logged-in LinkedIn/Indeed session.

### Cited Findings
- **LazyApply**: a browser extension/bot the user runs themselves. Pricing: $99/yr (15 apps/day), $149/yr (150/day), $999/yr (1,500/day). Homepage names Greenhouse, Dice, Indeed and ZipRecruiter. Trustpilot 2.1/5 (110 reviews). Narrow refund policy. All checked 29 Oct 2026. — [Careery comparison (competitor-published)](https://careery.pro/blog/ai-job-search/best-ai-auto-apply-tools-2026)
- LazyApply can send up to 150 applications a day on LinkedIn or Indeed. — cited via [ClickHired](https://clickhired.ai/blog/do-ai-auto-apply-tools-work-or-hurt-your-job-search) quoting [Adzuna LazyApply review](https://www.adzuna.com/blog/lazyapply-review-alternatives/)
- **AIApply**: credit-based web app that applies on a schedule. $49/mo (100 apps), $99/mo (250), $199/quarter (750). Trustpilot 4.3/5 (2,111 reviews) but BBB rating F (Oct 2026). Generally non-refundable. — [Careery](https://careery.pro/blog/ai-job-search/best-ai-auto-apply-tools-2026)
- Adzuna reports that one match-gated tool (ApplyIQ) "rejected roughly one in five applications" and fired only above about an 80% match score. — via [ClickHired](https://clickhired.ai/blog/do-ai-auto-apply-tools-work-or-hurt-your-job-search) citing [Adzuna](https://www.adzuna.com/blog/aiapply-review-what-works-what-doesnt-a-better-alternative/)
- **JobCopilot**: web app that applies every 2 hours by searching company career pages. Premium from $0.93/day, Elite from $1.05/day. Trustpilot 2.1/5 (98 reviews). Checked 9 Oct 2026. — [Careery](https://careery.pro/blog/ai-job-search/best-ai-auto-apply-tools-2026)
- **LoopCV**: web app plus Chrome extension plus recruiter cold-emailing. Applies on LinkedIn, Indeed, Dice and others while the user is logged in. Free (10/mo), €8.99/mo (100), €29.99/mo (300), "Done For You" €87.99/mo. Trustpilot 3.8/5. Careery notes that LinkedIn restricts extensions that automate activity. — [Careery](https://careery.pro/blog/ai-job-search/best-ai-auto-apply-tools-2026)
- **JobHire.ai**: automated applications for US roles. Pricing appears only after signup, and public statements disagree. Trustpilot 4.1/5 (1,030 reviews). — [Careery](https://careery.pro/blog/ai-job-search/best-ai-auto-apply-tools-2026)
- **Careery**: managed service (software plus a human team) submitting on Workday, Greenhouse, Lever and Ashby. $500 for 3 months, $750 for 6 months. Self-reported median of 200+ applications/week, no interview guarantee. Careery published the comparison itself. — [Careery](https://careery.pro/blog/ai-job-search/best-ai-auto-apply-tools-2026)
- **Jobright.ai Agent** (The Register, 24 Jun 2025):
  - Scans 400k+ posts/day and auto-submits applications "only when a candidate is qualified". If an employer or job site blocks bots, it tells the user to apply manually.
  - Limited to US jobs in tech, education and government.
  - Runs on AWS using OpenAI, Anthropic and Google models plus fine-tuned Llama models.
  - Free tier; premium from $30/mo.
  - Raised $3.2M led by Translink Capital, with participation from Indeed's venture arm.
  - Company claims (unverified): of about 200 early testers, over half got interviews; "doubles interviews".
  - Co-founders say the real employer complaint is low-quality volume.
  - — [The Register](https://www.theregister.com/2025/06/24/ai_may_take_jobs_but/)
- Jobright: Trustpilot 4.8/5 (3,555 reviews). Turbo tier reportedly $39.99/mo, a figure from a third party (Aug 2026). — [Careery](https://careery.pro/blog/ai-job-search/best-ai-auto-apply-tools-2026)
- **Sonara**: shut down 1 Feb 2024 after failing to secure funding, and users lost their queues. BOLD (owner of Zety, LiveCareer, MyPerfectResume) acquired the brand in mid-2024, and co-founder Victor Schwartz joined BOLD around Aug 2024. Live again by June 2026 at a $2.95 trial, then $23.95 every 4 weeks. Source is a competitor. — [Resumly](https://resumly.ai/answers/what-happened-to-sonara-ai); LoopCV also says it "ceased operating as an independent product" and its assets went to BOLD — [LoopCV blog, Jul 2026](https://blog.loopcv.pro/what-happened-to-sonara/)
- **Simplify Copilot**: Chrome/Firefox extension that autofills job applications, tracks jobs and generates AI resumes. The human reviews and submits. — [Chrome Web Store listing](https://chromewebstore.google.com/detail/simplify-copilot-autofill/pbanhockgagggenencehbnadejlgchfc?hl=en); [simplify.jobs/copilot](https://simplify.jobs/copilot)
- **Huntr**: job tracker and resume tailoring. It publishes its own outcome data (see Section 3). — [Huntr research Q2 2025](https://huntr.co/research/job-search-trends-q2-2025)

### Inferences
- The tools with the worst reputations (LazyApply and JobCopilot at 2.1/5, AIApply with BBB F) are the high-volume "spray" tools. Better-rated ones either gate on match quality (Jobright) or are copilots.
- Technically, three patterns dominate:
  1. Browser extension driving the user's own logged-in session (LazyApply, LoopCV, Simplify).
  2. Server-side headless browser filling employer ATS forms (JobCopilot, Careery, Jobright).
  3. Email outreach to recruiters (LoopCV).
- None of these use an official LinkedIn or Indeed apply API.

### Gaps
- Could not fetch current official pricing pages for Teal, Careerflow, Massive, Wonsulting (WonsultingAI) or Simplify+. The Teal vs. Simplify page returned an error. Their exact 2026 pricing is unverified here.
- Massive's 2026 status was not checked.
- No independent audit of any vendor's interview-rate claims was found.

## 2. Open-source projects: status, stars, licence, what broke

### Takeaway
AIHawk (feder-cr) is the landmark open-source project, with about 29k to 33k stars and an AGPL-3.0 licence. Its LinkedIn Easy Apply automation was removed after platform enforcement. The repo has since been repurposed: the current README describes a pipeline that aggregates 37 public job sources, scores jobs, then fills company application forms in Firefox after one user confirmation, with paid LLM routing via OrcaRouter. Many forks keep the old LinkedIn bot alive. Smaller LinkedIn Selenium bots (GodsScion, EasyApplyJobsBot) exist but are fragile.

### Cited Findings
- AIHawk's original behaviour, as described by 404 Media on 10 Oct 2024: it scrolled LinkedIn listings, clicked "Easy Apply", generated a resume and cover letter per job, and answered screening questions (work authorization, military service). The reporter's test applied to 17 jobs in an hour. The bot wrote personalized-sounding claims of enthusiasm in the user's name. — [404 Media](https://404media.co/i-applied-to-2-843-roles-the-rise-of-ai-powered-job-application-bots)
- Repo `feder-cr/Jobs_Applier_AI_Agent_AIHawk`: 28,881 stars, 4,382 forks, AGPL-3.0, last push 2025-05-28 per the ecosyste.ms snapshot. — [ecosyste.ms](https://awesome.ecosyste.ms/projects/github.com%2Ffeder-cr%2FJobs_Applier_AI_Agent_AIHawk)
- SourcePulse snapshot of `feder-cr/Jobs_Applier_AI_Agent`, the renamed repo:
  - About 32,603 stars, AGPL for code and CC BY for docs.
  - "Earlier LinkedIn automation was removed after platform enforcement" and those efforts were ceased "following platform requests".
  - The original creator is focused on a proprietary product, and community contributors maintain the repo.
  - Activity: 101 PRs and 5 issues in the past 30 days.
  - Star counts conflict with ecosyste.ms because the snapshots were taken at different times.
  - — [SourcePulse](https://www.sourcepulse.org/projects/1831324)
- Current AIHawk README (© 2026):
  - Builds a job search from the user's resume and searches postings from the last 30 days across 37 public sources, refreshed every 5 hours.
  - Scores each posting 1 to 5 for fit. The user selects jobs and confirms once.
  - Fills and submits company application forms in Firefox and saves a screenshot and the page response for each application.
  - Requires an OrcaRouter key with about $5 credit ("a few cents per application").
  - On macOS it can't submit yet.
  - The README carries sponsored residential-proxy ads.
  - — [README](https://github.com/feder-cr/Auto_Jobs_Applier_AIHawk/blob/main/README.md) (redirects to the renamed repo)
- The old repo paths now redirect: `AIHawk-app/Auto_Jobs_Applier` and `feder-cr/Auto_Jobs_Applier_AIHawk` both resolve to `feder-cr/Jobs_Applier_AI_Agent_AIHawk`, and many forks preserve the old LinkedIn code (e.g. pillow34/aihawk, faizan9985). — [GitHub search results](https://github.com/AIHawk-app/Auto_Jobs_Applier/issues); [fork example](https://github.com/pillow34/aihawk)
- **GodsScion/Auto_job_applier_linkedIn**: Python LinkedIn auto-applier, 692 stars, AGPL-3.0, last push 11 May 2025 per the ecosyste.ms snapshot. — [ecosyste.ms](https://awesome.ecosyste.ms/projects/github.com%2Fgodsscion%2Fauto_job_applier_linkedin)
- Other LinkedIn bot repos exist (wodsuz/EasyApplyJobsBot, beatwad/LinkedIn-AI-Job-Applier-Ultimate, us/linkedIn_auto_jobs_applier_with_AI_fast). — [EasyApplyJobsBot](https://www.GitHub.com/wodsuz/EasyApplyJobsBot); [beatwad](https://github.com/beatwad/LinkedIn-AI-Job-Applier-Ultimate)

### Inferences
- AIHawk's trajectory is the key lesson. It had a viral LinkedIn Easy Apply bot, then LinkedIn enforcement, then removed LinkedIn support. It pivoted to public-source aggregation plus applying on company ATS forms with a single human confirmation.
- A student project should copy that later architecture, not the LinkedIn-scraping one.
- AGPL-3.0 on AIHawk means students can study it, but code copied into a deployed service must also be open-sourced.

### Gaps
- Could not verify current stars or activity for EasyApplyJobsBot, ApplyPilot, or browser-use job-application examples, because GitHub API access was blocked.
- No LangChain/LangGraph-specific job-agent reference repo was confirmed.

## 3. Evidence of harm and failure

### Takeaway
There is solid evidence of recruiter overload and some evidence of detection and rejection of AI-written applications. LinkedIn explicitly prohibits automation software and enforced against AIHawk. Hard data on auto-apply outcomes is missing, but Huntr's 1.39M-application dataset shows tailored resumes convert about 2x better than generic ones.

### Cited Findings
- **Robert Half survey** (release dated 10 Mar 2026; fielded Nov 2025; 2,000+ US hiring managers):
  - 67% say reviewing AI-generated applications has slowed hiring.
  - 20% report delays of more than 2 weeks.
  - 65% say the surge makes skills harder to verify.
  - 84% report heavier workloads.
  - Robert Half sells staffing services, so it has an interest in these findings.
  - — [Robert Half press release](https://press.roberthalf.com/2026-03-10-Robert-Half-survey-67-of-HR-leaders-report-AI-generated-applications-are-slowing-hiring)
- LinkedIn applications are up 45% year over year, attributed to AI résumés (eMarketer citing the NYT). Recruiters report "an avalanche of lookalike résumés and fake identities". LinkedIn's own premium matching tool reduced "low match" submissions by 10%. — [eMarketer](https://www.emarketer.com/content/ai-hiring-arms-race-pitting-bots-against-recruiters)
- TopResume survey of 600 hiring managers: about a third can identify an AI-written application in under 20 seconds, and nearly 1 in 5 would reject such candidates outright. — via [ClickHired](https://clickhired.ai/blog/do-ai-auto-apply-tools-work-or-hurt-your-job-search) citing [TopResume](https://topresume.com/career-advice/ai-in-hiring-survey)
- **Huntr data** (1.39M applications since Q4 2024):
  - Tailored resumes reached interview/offer 5.75% vs. 2.68% for generic ones, a 115% lift.
  - Response rate by site: LinkedIn 3.3%, Google Jobs 9.3%, Glassdoor 7.3%, Dice 1.4%.
  - Outcomes are self-reported.
  - — [Huntr](https://huntr.co/research/job-search-trends-q2-2025)
- LinkedIn has help-center pages titled "Prohibited software and extensions" and "Automated activity on LinkedIn". Both blocked fetching, so they are cited as existing but not quoted. — [LinkedIn Help a1341387](https://www.linkedin.com/help/linkedin/answer/a1341387); [LinkedIn Help 90586](https://www.linkedin.com/help/linkedin/answer/90586)
- AIHawk's LinkedIn automation was removed after platform enforcement. — [SourcePulse](https://www.sourcepulse.org/projects/1831324)
- Vendor refund and billing complaints:
  - BBB F rating (AIApply).
  - Trustpilot 2.1/5 (LazyApply, JobCopilot).
  - Sonara's 2024 shutdown wiped users' application queues.
  - — [Careery](https://careery.pro/blog/ai-job-search/best-ai-auto-apply-tools-2026); [Resumly](https://resumly.ai/answers/what-happened-to-sonara-ai)
- Bots can miss hidden knockout criteria (residency, certifications) or invent achievements. ClickHired asserts this without a cited study. — [ClickHired](https://clickhired.ai/blog/do-ai-auto-apply-tools-work-or-hurt-your-job-search)

### Inferences
- The main harm mechanisms are:
  1. Platform account restriction (LinkedIn).
  2. Recruiter-side filtering of generic or AI-detected text.
  3. Fabricated claims that the candidate can't defend.
  4. Applying to unqualified roles, which damages standing with that employer.
- Match-gating and human approval address 2 to 4. Avoiding LinkedIn automation addresses 1.

### Gaps
- No peer-reviewed or independent study directly comparing interview rates of auto-applied vs. hand-tailored applications was found.
- No public data was found on ATS vendors (Greenhouse, Workday) detecting bots. Only anecdotal references exist.
- Could not fetch NBC News (robots block) or Reddit threads.

## 4. Tools tailored to Pakistan / South Asia

### Takeaway
No full auto-apply agent for Pakistan was found. Rozee.pk, Pakistan's largest job board with 10M+ professionals, launched RozeeGPT in Dec 2024. It is employer-side: JD drafting, CV ranking, and Urdu/Punjabi video interviews, plus WhatsApp outreach to candidates. Rozee.pk exposes no public API for jobseekers. A small student project, Degree2Job, aggregates Pakistani sources (Rozee.pk, Mustakbil, NTS, FPSC) and does AI match scoring and cover letters, but no auto-submit. The gap is real.

### Cited Findings
- **RozeeGPT** (6 Dec 2024):
  - Uses GPT, Gemini, Llama and DeepSeek models, fine-tuned on Rozee's job and CV database.
  - Employer features: tailored JD drafting (shareable to LinkedIn and Indeed), colour-coded CV ranking, and automated MCQ, coding and video interviews in Urdu and Punjabi.
  - On the candidate side, the AI contacts matched candidates on WhatsApp.
  - Rozee has served 65,000+ employers and 10M professionals since 2005.
  - The article mentions no API.
  - — [Profit by Pakistan Today](https://profit.pakistantoday.com.pk/2024/12/06/rozee-unveils-ai-powered-recruitment-platform-rozeegpt)
- **Degree2Job** (degree2job.vercel.app, © 2026):
  - For Pakistani university students; no account needed.
  - Uploads a PDF/DOCX resume, and Claude extracts skills.
  - Gives a 0 to 100 fit score with skill gaps.
  - Aggregated feed from Rozee.pk, Mustakbil, NTS, FPSC, RemoteOK and The Muse.
  - AI cover letters and a Kanban tracker.
  - No auto-apply. The creator is not named.
  - — [Degree2Job](https://degree2job.vercel.app/)
- Other Pakistan-labelled resume builders exist (airesume.pk; Resumly's "Pakistan AI Resume Builder" page), but they are resume tools, not agents. — [airesume.pk](https://airesume.pk/); [Resumly Pakistan](https://www.resumly.ai/ai-resume-builder-pakistan)
- Jobright Agent is explicitly US-only. — [The Register](https://www.theregister.com/2025/06/24/ai_may_take_jobs_but/)

### Inferences
- Degree2Job shows that aggregating Pakistani job sources and LLM match scoring is feasible as a student-scale project. It is a near-direct precedent for Lab 8.
- What's missing in Pakistan:
  - Supervised applying (email applications are common in Pakistani job ads; Rozee.pk apply flows).
  - Local CV conventions.
  - Urdu support for jobseekers.
- RozeeGPT's WhatsApp outreach suggests WhatsApp is a relevant channel locally.

### Gaps
- No Pakistani startup offering auto-apply was found. Bayt (MENA) and Naukri (India) AI features were not researched here.
- No Reddit r/PakistaniTech evidence was gathered.
- Mustakbil and Rozee.pk API/ToS terms are not covered here and need a separate check.

## 5. Lessons: human-approved copilot vs. full auto-apply

### Takeaway
The evidence favours a match-gated, human-approved copilot: tailor per job, show the draft, and the human confirms before submitting. Even AIHawk moved to "select jobs, confirm once", and Jobright only applies when qualified and falls back to manual where bots are blocked. Full spray-and-pray auto-apply has the worst reviews, triggers platform enforcement, and feeds the recruiter backlash.

### Cited Findings
- AIHawk's current design: score jobs 1 to 5, the user selects, confirms once, then it submits with screenshots for audit. — [README](https://github.com/feder-cr/Auto_Jobs_Applier_AIHawk/blob/main/README.md)
- Jobright applies only when the candidate is qualified and defers to manual applying where bots are blocked. — [The Register](https://www.theregister.com/2025/06/24/ai_may_take_jobs_but/)
- Tailoring roughly doubles interview conversion (5.75% vs. 2.68%). — [Huntr](https://huntr.co/research/job-search-trends-q2-2025)
- Recruiters detect and reject generic AI text. — [TopResume via ClickHired](https://clickhired.ai/blog/do-ai-auto-apply-tools-work-or-hurt-your-job-search)
- Volume tools show low satisfaction: LazyApply and JobCopilot at 2.1/5 on Trustpilot. — [Careery](https://careery.pro/blog/ai-job-search/best-ai-auto-apply-tools-2026)

### Inferences
- Recommended architecture for Lab 8:
  - Aggregate from public or permitted sources, not LinkedIn scraping.
  - Score match quality and apply a threshold.
  - Tailor the resume and cover letter grounded only in the user's real profile, with no invented achievements.
  - Have a human approval step.
  - Submit through email or ATS forms with logged screenshots.
- This mirrors where both the leading open-source and commercial products converged.

### Gaps
- No controlled experiment comparing copilot vs. full-auto outcomes was found.
