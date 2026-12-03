# Reading job posts from chat groups and social feeds (WhatsApp, Telegram, Facebook, LinkedIn, Discord): Pakistan software-engineering jobs, late 2026

Researched 2026-11-22. Rules for the research: nothing was joined and nothing was logged into. Only public web pages and t.me web previews were read. Every claim cites a URL. Stale items are flagged **[STALE?]**.

## WhatsApp: official Cloud API, unofficial linked-device libraries, chat export, forwarding, Channels

### Takeaway
No official Meta API can read messages from WhatsApp groups or Channels that the user joined as a member. The Cloud API Groups API works only for groups a business creates through the API, and those groups are capped at 8 participants. Unofficial linked-device libraries (whatsmeow/wacli, Baileys, whatsapp-web.js) can technically read groups, but they breach WhatsApp's Terms and put the user's personal number at risk of a ban. For a student project, the legal routes are manual chat export (.txt) or the user manually forwarding or pasting posts.

### Cited Findings
**Official WhatsApp Business Platform / Cloud API**
- The Groups API lets businesses create invite-only groups through the API. The limits are **max 8 participants** and 10,000 groups per business number. It requires an Official Business Account. Groups are "not available for WhatsApp Business app phone numbers". Supported content is text, media and template messages. Unsupported features include interactive messages, disappearing messages and view-once. — [Meta Groups API docs](https://developers.facebook.com/documentation/business-messaging/whatsapp/groups.md)
- A developer community post from Sept 2026 says the Groups API "works only for groups created through the API, so existing community groups can't be adopted", and that "Channels and Communities have no API". The poster's unofficial number was banned on 2026-09-09 after sending about 1,225 messages over six months. Meta staff had not replied. — [Meta Developer Community thread](https://developers.facebook.com/community/threads/1084199161066371/)
- Webhooks exist for messages in API-created groups. — [Group messages webhook reference](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/group/); [Group messaging docs](https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/groups-messaging.md)
- New WhatsApp Business Solution Terms took effect **January 15, 2026**. They bar "AI providers" from using the Business API to distribute general-purpose AI assistants where AI is the main functionality. Businesses using AI to serve their own customers are still allowed. — [TechCrunch](https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform/); [respond.io](https://respond.io/blog/whatsapp-general-purpose-chatbots-ban)

**WhatsApp Terms of Service (consumer)**
- Users must not access or use the Services "through automated or other means" in harmful or unauthorized ways. Specifically barred: "(a) reverse engineer, alter, modify, create derivative works from…", "(c) gain or attempt to gain unauthorized access", "(f) collect information of or about our users in any impermissible or unauthorized manner", "(i) create software or APIs that function substantially the same as our Services". Bulk messaging and auto-messaging are barred. Meta "may… disabl[e] or suspend… your account". The page shows an effective date of Jan 4, 2021 (the version served). — [WhatsApp Terms of Service](https://www.whatsapp.com/legal/terms-of-service)

**Unofficial linked-device libraries**
- **wacli (openclaw/wacli)** is a Go CLI built on **whatsmeow**. It pairs as a linked device over the WhatsApp Web protocol. It syncs messages into local SQLite (`sync --follow`), offers offline search with JSON output, and has a **read-only mode** that prevents changes to WhatsApp or the local store. History is "best-effort". It can also send. It says it is not affiliated with WhatsApp/Meta and says nothing about ban risk. — [wacli README](https://raw.githubusercontent.com/openclaw/wacli/main/README.md); [GitHub](https://github.com/openclaw/wacli)
- **whatsapp-web.js** is Node.js that drives WhatsApp Web through Puppeteer (about 22.8k stars). Its README says: "it is not guaranteed you will not be blocked by using this method" and notes that WhatsApp does not allow bots or unofficial clients. — [GitHub pedroslopez/whatsapp-web.js](https://github.com/pedroslopez/whatsapp-web.js)
- **Baileys** (a WebSocket TypeScript library) has many forks on npm. Socket.dev flags some Baileys-derived packages, and the search results showed a wider npm supply-chain warning. This is a security risk on top of ToS risk. — [socket.dev @k4la/baileys](https://socket.dev/npm/package/%40k4la%2Fbaileys)
- Ban reports in 2026 are mostly anecdotal: the Meta community thread above (Sept 2026 ban), plus vendor blogs. — [kraya blog, 2026](https://kraya-blog-platform.vercel.app/whatsapp-automation-ban-risk). These are low-quality, marketing-style sources, so treat them as indicative only.
- Neonize (Python bindings over whatsmeow) was not verified in this session. See Gaps.

### Inferences
- Read-only linked-device sync (wacli `--read-only`, no sending) is lower risk than bulk messaging. The Sept 2026 ban involved *sending*. Even so, it still breaks ToS clauses (a), (f) and (i) and still risks the user's main personal number. No source shows that read-only clients are immune to bans.
- Manual **"Export chat" (.txt, without media)** is a first-party feature. Parsing a file the user exported themselves raises no ToS issue. It is batch, not real-time.
- **Forwarding to a bot number:** an official Cloud API number can *receive* messages a user forwards one-to-one. This is a normal user-initiated business conversation. However, the Jan 2026 terms bar general-purpose AI assistants, so a narrowly scoped "job-post parser" for your own use is the defensible framing. Cost and OBA requirements apply. A simpler option is a Telegram bot or a web paste box as the "forward target".
- **WhatsApp Channels:** no read API (per the community thread). Treat them as manual-only.
- **Recommendation:** use manual export/paste/share-sheet as the default. Optionally offer read-only wacli as an "advanced, at your own risk, ToS-violating" mode with a dedicated number. For a project that must stay legal, it is better to leave this out. Never send anything.

### Gaps
- No official WhatsApp statement found that specifically addresses read-only linked-device clients. No quantitative 2025–2026 ban-rate data.
- Neonize and other Python options were not checked, and no current GitHub issue threads on 2026 bans were read (stayed within the tool budget).
- Whether a Cloud API number may receive forwarded group content from third parties for AI processing under the 2026 terms is not addressed explicitly in any source.

## Telegram: Bot API, MTProto user clients (Telethon/Pyrogram), ToS, FloodWait, Pakistani channels

### Takeaway
Telegram is the most automation-friendly channel. A bot reads all messages in channels where it is a member (in channels it must be added, normally as admin) and in groups where it is admin or has privacy mode off. A user client (Telethon) using the user's own api_id can read public channels the user follows, and Telegram's API ToS allows this provided data is not used to train AI and basic functionality is not interfered with. FloodWait limits apply. Bans mostly hit spam behaviour.

### Cited Findings
- Bot privacy mode is on by default, "except bots added to a group as admins", which receive all messages. With privacy on, a bot receives only commands, replies to it, and similar. With privacy off it receives all messages, and it must be re-added for the change to take effect. "Regardless of the setting", it gets "all messages from channels where it is a member". Bots cannot join chats on their own; a user adds them (startgroup link, `/setjoingroups`). — [Telegram Bot Features](https://core.telegram.org/bots/features)
- Telegram API ToS (for apps with their own api_id): users must be told the app uses the Telegram API. Do not use "Telegram" in the app name unless preceded by "Unofficial". Do not interfere with basic functionality (acting for users without consent, faking read status, "ghost mode"). §1.5 **prohibits "using, accessing or aggregating data obtained from the Telegram platform" to train or develop AI/ML models**. Apps that show channels must support sponsored messages. For breaches, Telegram notifies the developer and may cut API access after 10 days. — [Telegram API Terms of Service](https://core.telegram.org/api/terms)
- Telethon FAQ: "Any third-party library is prone to cause the accounts to appear banned". Spam-like misuse makes bans more likely. Telegram may ban VoIP numbers and limit some countries. It recommends well-established accounts and checking @SpamBot. `FloodWaitError.seconds` gives the wait time, and parallelism "only makes them occur sooner". — [Telethon FAQ](https://docs.telethon.dev/en/stable/quick-references/faq.html)
- Public channels have a logged-out web preview at `t.me/s/<channel>`, which shows recent posts without an account. — e.g., [t.me/s/pakistanijobs](https://t.me/s/pakistanijobs)

**Pakistani job Telegram channels (examples; public links only)**
- "Jobs in Pakistan 🇵🇰" — https://t.me/pakistanijobs — 691 subscribers. **[STALE]**: visible posts mostly date from 2020 and are mostly government jobs; few are software jobs. — [t.me/s/pakistanijobs](https://t.me/s/pakistanijobs)
- "Jobs in Pakistan - Jobs.com.pk" — https://t.me/jobscompk — 488 subscribers, promotes the jobs.com.pk portal. Activity was not verified. — [t.me/jobscompk](https://t.me/jobscompk)

### Inferences
- Best Telegram design for a student: (1) the user creates a bot through @BotFather and the user adds it to channels/groups they administer, **or** the user forwards posts to the bot's DM (bots always get private messages). (2) For public channels the user does not admin, the options are a Telethon user client with the user's own api_id doing read-only `iter_messages` polling at low frequency, or fetching the public `t.me/s/` preview. Both are lower risk than WhatsApp.
- §1.5 means you must **not** use collected Telegram posts to fine-tune or train models. Inference-time LLM extraction is not training, but keep no training datasets and document this in the project.
- The small subscriber counts suggest that Pakistani SWE hiring on Telegram is thin compared with WhatsApp and LinkedIn.

### Gaps
- No verified *active, SWE-focused* Pakistani Telegram channel was found. Searches returned general and government job channels. Pyrogram's maintenance status in 2026 was not checked. Whether a channel bot must specifically be admin is not stated on the features page (in practice channels only allow adding bots as admins, but this was unverified this session).

## Facebook groups

### Takeaway
There has been no third-party read access to Facebook Groups since Meta removed the Groups API with Graph API v19 (Zapier and Make integrations died **April 22, 2024**). Logged-in scraping breaches Meta terms and has led to litigation. The only safe path in 2026 is the user copying, pasting or sharing posts.

### Cited Findings
- Meta deprecated the Facebook Groups API in Graph API v19.0 (Jan 2024). — [Graph API v19 changelog](https://developers.facebook.com/docs/graph-api/changelog/version19.0/); [Meta dev blog](https://developers.facebook.com/blog/post/2024/01/23/introducing-facebook-graph-and-marketing-api-v19/)
- Zapier's Facebook Groups app stopped working on April 22, 2024, with no direct replacements in v19. — [Zapier help](https://help.zapier.com/hc/en-us/articles/23970212345357-App-update-Facebook-Groups-app-removal); Make also discontinued its app — [Make community](https://community.make.com/t/due-to-the-deprecation-of-the-facebook-groups-api-we-make-will-be-discontinuing-our-facebook-groups-app/32624.md); TechCrunch coverage — [TechCrunch 2024-02-05](https://techcrunch.com/2024/02/05/meta-cuts-off-third-party-access-to-facebook-groups-leaving-developers-and-customers-in-disarray/amp) (page could not be fetched).
- *Meta v. Bright Data* (N.D. Cal., Jan 2024): the court ruled for Bright Data because Meta did not show **logged-in** scraping. A logged-out "visitor" was not bound by user terms. Meta later dropped the suit (Feb 2024). Implication: scraping *while logged in* (the only way to see most groups) is where the terms bind. — [TechCrunch ruling](https://techcrunch.com/2024/01/24/court-rules-in-favor-of-a-web-scraper-bright-data-which-meta-had-used-and-then-sued); [TechCrunch drop](https://techcrunch.com/2024/02/26/meta-drops-lawsuit-against-web-scraping-firm-bright-data-that-sold-millions-of-instagram-records/)
- Example Pakistani page: "Software Engineer Jobs in Pakistan" — https://www.facebook.com/www.softwarejobs.pk/ (found in search; Facebook blocked fetching, so activity is unverified). — [search result](https://www.facebook.com/www.softwarejobs.pk/)

### Inferences
- Groups are members-only, so automating them means logged-in scraping on the user's account. That brings both ToS breach and account checkpoint/ban risk. Recommend manual paste, the mobile share sheet into the app (PWA share target), or screenshots that go through vision OCR.

### Gaps
- No 2026 confirmation was found that Meta has reintroduced any Groups read access. The names of active Pakistani SWE Facebook groups could not be verified (Facebook blocks fetching).

## LinkedIn feed "we're hiring, send CV" posts

### Takeaway
No public API exposes feed posts to individual developers. LinkedIn forbids scrapers, bots and automation extensions. Use paste only, or share-to-app.

### Cited Findings
- LinkedIn has a help page on "Prohibited software and extensions" (crawlers, bots, browser plug-ins that scrape or automate). — [LinkedIn Help a1341387](https://www.linkedin.com/help/linkedin/answer/a1341387) (robots-blocked; its content was not read this session). A summary of the User Agreement's scraping ban is at [ConductAtlas](https://conductatlas.com/platform/linkedin/linkedin-user-agreement/prohibition-on-scraping-and-automated-data-collection/).
- LinkedIn obtained a court order against hiQ affirming its anti-scraping positions (Nov 2022). — [LinkedIn news](https://news.linkedin.com/2022/november/court-order-affirms-linkedin-s-legal-positions-against-hiq-in-da). It has also sued bot users and scrapers, for example *LinkedIn v. Mantheos* — [Docket Alarm](https://www.docketalarm.com/cases/California_Northern_District_Court/4--22-cv-00651/LinkedIn_Corporation_v._Mantheos_Pte._Ltd/1/)

### Inferences
- Paste only. The "never auto-send" rule matters especially here, because "send CV to" posts tempt automatic emailing. Generate a draft email with the CV attached, and the user clicks send.

### Gaps
- The current User Agreement text was not quoted directly (LinkedIn blocks fetch). Section numbering ("8.2") is unverified.

## Discord servers (Pakistani dev communities)

### Takeaway
A bot can read messages only in servers where an admin adds it. Message Content is a privileged intent. Small bots can switch it on in the Developer Portal without review.

### Cited Findings
- Message Content (content, embeds, attachments, and other message fields) is one of three privileged intents. **Since June 10, 2026**, review is needed once more than 10,000 unique users can see the app (this replaces the old 100-server rule). Below that, intents can be toggled in the Developer Portal. Approved apps must reapply annually. — [Discord privileged intent review docs](https://docs.discord.com/developers/gateway/getting-started-with-privileged-intent-review.md)

### Inferences
- This is workable only if a Pakistani dev server's moderators agree to add the bot to a #jobs channel. Self-bots (automating a user account) are against Discord's rules (not verified this session).

### Gaps
- No specific active Pakistani developer Discord servers were verified.

## Parsing messy posts (Roman Urdu/English, flyers) and deduplication

### Takeaway
No source-specific evidence was gathered within the budget. The approach below is inference.

### Inferences
- Use LLM structured extraction (JSON schema: title, company, city/remote, stack, experience, salary, apply method, deadline, source group, raw text). Prompt it to handle Roman Urdu or Urdu mixed with English, and to return "unknown" rather than guess.
- For flyer images, use a vision-capable model or OCR first, then the same schema.
- Deduplicate by normalising text, hashing, and using embedding similarity plus a key of company, title and apply contact, because the same post gets cross-posted across many groups.
- Keep the raw text and source so the user can verify. Never auto-apply; generate drafts only.

### Gaps
- No benchmarks on Roman-Urdu extraction accuracy were researched.

## Privacy and Pakistani law (PECA s.16, consent)

### Takeaway
Job posts contain recruiters' phone numbers and emails, and group exports contain other members' names and numbers. PECA 2016 makes unauthorized obtaining or use of "identity information" an offence. Minimise and keep data local.

### Cited Findings
- The PECA "unauthorized use of identity information" offence covers anyone who "obtains, sells, possesses, transmits or uses another person's identity information without authorization". The penalty is up to 3 years' imprisonment, a fine of up to Rs 5 million, or both. — [KP CERC](https://kpcerc.kpitb.gov.pk/node/229) (the page does not label it as s.16; DLA Piper's overview is [here](https://www.dlapiperdataprotection.com/?c=PK))
- Telegram API ToS requires apps to "guard their users' privacy with utmost care". — [Telegram API ToS](https://core.telegram.org/api/terms)

### Inferences
- Strip sender phone numbers and member names from WhatsApp exports before storage or LLM calls. Keep only the job's own published apply contact, which the poster published to be contacted. Store locally and let the user delete it. Do not build contact databases and do not share data. Pakistan's Personal Data Protection Bill status in 2026 was not checked.

### Gaps
- Whether a recruiter's publicly posted contact counts as "identity information" used "without authorization" has not been tested in any source found. The status of Pakistan's data protection bill as of late 2026 is unverified.

## Pakistani SWE job group examples (aggregated)

### Takeaway
Verified public examples are few and weak. The listings below are the best found. Aggregator sites list WhatsApp group invite links, but their quality and activity are unverified.

### Cited Findings
- Telegram: https://t.me/pakistanijobs (691 subs, mostly 2020, **stale**) — [source](https://t.me/s/pakistanijobs); https://t.me/jobscompk (488 subs) — [source](https://t.me/jobscompk)
- Facebook page: https://www.facebook.com/www.softwarejobs.pk/ — [source](https://www.facebook.com/www.softwarejobs.pk/)
- WhatsApp group-link aggregators for Pakistan jobs (general, not SWE-specific; links are unverified and may be spam): [jobz.pk WhatsApp group jobs](https://www.jobz.pk/whatsapp-group-jobs/), [jobz.pk group link page](https://www.jobz.pk/jobs-whatsapp-group-link-pakistan/), [jobistan.com.pk](https://jobistan.com.pk/join-our-whatsapp-group/)

### Gaps
- No active, SWE-specific Pakistani WhatsApp Channel, Telegram channel or Discord server could be confirmed without joining or logging in. Reddit r/PakistaniTech, ProPakistani and TechJuice were not reached within the tool budget.
