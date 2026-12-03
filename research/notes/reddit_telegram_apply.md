# Reddit, Telegram UI, One-Tap Apply, and LinkedIn Links: Implementation Feasibility (as of 2026-11-22)

Research note: the shared web-fetch budget ran out near the end. LinkedIn's legal pages (User Agreement, robots.txt, the help page on prohibited software) returned robots_disallowed to the fetcher. Every claim about LinkedIn below is therefore marked UNCONFIRMED where it rests on search-result titles or prior knowledge rather than a fetched page.

## 1. Reddit Data API in 2026 (registration, OAuth, limits, terms, PRAW, .json)

### Takeaway
A new Reddit API integration started in late 2026 is close to a dead end. Self-service API keys ended on 2025-11-11: any new OAuth token now needs approval. Reddit stopped accepting new requests for public API access on 2026-10-31. Unregistered apps start losing access on 2027-01-12, and the public Data API closes for all remaining apps and users in March 2027. Unauthenticated `.json` endpoints were reportedly shut down around June 2026. PRAW 8.0.3 still works for anyone who already holds approved credentials, but the copilot should not depend on Reddit as a source. Plan on users forwarding Reddit posts to the bot by hand, or drop Reddit.

### Cited Findings
- On 2025-11-11 Reddit published the "Responsible Builder Policy" in r/redditdev. Quotes: "Starting today, self-service access to Reddit's public data API will be closed", and the policy requires "approval for any new Oauth tokens". Existing access was "not affected". Developers are pointed to Devvit, researchers to a ticket form, and moderators to a request form. — [r/redditdev post (mirror)](https://r.datuan.dev/r/redditdev/s/gquSJqMgrM)
- On 2026-09-30 Reddit announced it is ending RSS feeds and public API access. Dates: RSS support ends 2026-11-13. Approved third-party apps and bots must register by 2027-01-12, after which Reddit removes API access for unregistered developers. Public API access ends in March 2027. AI assistants will need commercial deals for Reddit data. App registration is at developers.reddit.com/app-registration. — [TechCrunch, 2026-09-30](https://techcrunch.com/2026/09/30/reddit-is-killing-rss-feeds-ending-public-api-access-because-of-ai-bots/)
- The original Reddit posts, linked from TechCrunch but not fetched: [r/redditdev "Moving Data API apps to the Developer Platform"](https://www.reddit.com/r/redditdev/comments/1wubcvf/moving_data_api_apps_to_the_developer_platform/), [r/modnews infrastructure update](https://www.reddit.com/r/modnews/comments/1wubgvt/continuing_our_infrastructure_updates_whats/), and [the app registration page](https://developers.reddit.com/app-registration).
- PPC Land gives a fuller timeline:
  - ~June 2026: Reddit "shut down unauthenticated .json endpoints" and clarified Rule 8.
  - August 2026: Reddit asked Data API apps to register by 2026-09-30.
  - 2026-10-31: Reddit stops accepting new requests for public API access.
  - 2026-11-30: the Devvit migration bounty closes ($1,000 per migrated app).
  - 2027-01-12: access starts closing for apps that are not registered.
  - March 2027: the public Data API closes for all remaining apps and users.
  - Devvit is TypeScript-only, and Reddit has said Python support is not on its roadmap.
  - Rule 8 bans scraping "without an authorized agreement".
  - Apps must comply with the Developer Terms, Data API Terms and Responsible Builder Policy.

  — [PPC Land, 2026-10-04](https://ppc.land/reddit-to-halt-public-data-api-access-in-march-2027-as-14-000-apps-register/)
- Free-tier rate limit: "100 queries per minute per OAuth client ID for eligible free access", averaged over a 10-minute window. Commercial use needs a separate agreement. This is a secondary source citing the Reddit Data API Wiki; the wiki itself was not fetched. — [data365, Oct 2026](https://data365.co/blog/reddit-api-limits)
- PRAW's current version is 8.0.3, released 2026-08-12, and requires Python >= 3.10. It "internally follows all of Reddit's API rules". The script-app quickstart uses `client_id`, `client_secret`, `user_agent`, `username` and `password`. — [PyPI praw](https://pypi.org/project/praw/)
- PRAW read-only mode: `praw.Reddit(client_id=..., client_secret=..., user_agent=...)` gives an instance where `reddit.read_only` is True. The subreddit listing methods (`hot`, `new`, `top` and others) return a `ListingGenerator`. — [PRAW quick start](https://praw.readthedocs.io/en/latest/getting_started/quick_start.html)

### Inferences
- The code shape, if the user already holds a pre-2025-11 script app (client id and secret from reddit.com/prefs/apps):
  ```python
  reddit = praw.Reddit(client_id=..., client_secret=..., user_agent="pk-job-copilot/0.1 by u/<you>")
  for s in reddit.subreddit("PakistanTechJobs+developersPak").new(limit=50): ...
  # or: for s in reddit.subreddit("PakistanTechJobs+developersPak").stream.submissions(skip_existing=True): ...
  ```
  The `+` multireddit syntax and `stream.submissions(skip_existing=True)` are standard PRAW features, but neither appeared on the page fetched here (UNCONFIRMED from fetched docs).
- Script apps use the OAuth "password" grant (client id, secret, username, password). Read-only access uses client credentials. This is long-standing Reddit and PRAW behaviour, and new tokens now need approval.
- A new developer in late 2026 most likely cannot get a new token at all. New requests closed on 2026-10-31, and personal non-commercial use has no carve-out in any source found. Even a working setup ends in March 2027.
- Unauthenticated `new.json` polling is not a legitimate fallback. It was reportedly shut down around June 2026, and Rule 8 forbids scraping without an agreement.
- Recommended design: treat Reddit as a "user forwards or pastes the post" channel through Telegram. If the code is built at all, keep it as an optional plugin.

### Gaps
- The Data API Terms, Developer Terms and Responsible Builder Policy pages on support.reddithelp.com could not be fetched (client error). I could not confirm their exact wording on non-commercial use or AI/ML training. Reddit's long-standing Data API Terms are understood to prohibit using data for model training without permission, but this was not verified this session.
- No source says whether a personal script that reads two subreddits counts as needing registration, or whether it could keep working through a registered or exempt status after March 2027.
- The ~June 2026 `.json` shutdown comes only from PPC Land. TechCrunch does not mention `.json`, and I did not see a primary Reddit post on it.

## 2. Telegram bot as the main UI (python-telegram-bot or aiogram)

### Takeaway
python-telegram-bot (PTB) v22.8 (June 2026, Bot API 10.0, Python 3.10+) covers everything needed out of the box:
- inline-keyboard job cards, handled with `CallbackQueryHandler`
- `send_document` for PDFs
- filters for forwarded messages, documents and photos
- `filters.Chat(chat_id=OWNER_ID)` to restrict the bot to its owner

Long polling (`run_polling`) is the right choice for a bot that runs on a laptop. Webhooks need a public HTTPS endpoint. To resume a LangChain HumanInTheLoopMiddleware interrupt, the callback handler calls `agent.invoke(Command(resume={"decisions":[...]}), config={"configurable":{"thread_id": str(chat_id)}})` on an agent compiled with a persistent checkpointer.

### Cited Findings
- python-telegram-bot's latest release is 22.8 (2026-06-12). It supports Python 3.10+ and Telegram Bot API 10.0. — [PyPI python-telegram-bot](https://pypi.org/project/python-telegram-bot/)
- The latest Bot API is 10.3 (2026-08-24), so PTB 22.8 is a few Bot API versions behind. Not an issue for the core features used here. — [Telegram Bot API](https://core.telegram.org/bots/api)
- The official PTB inline-keyboard example:
  - builds `InlineKeyboardButton("Option 1", callback_data="1")` and wraps the buttons in `InlineKeyboardMarkup`
  - sends with `reply_text(..., reply_markup=...)`
  - handles presses with `CallbackQueryHandler(button)`, which must `await query.answer()` ("CallbackQueries need to be answered, even if no notification to the user is needed")
  - runs with `application.run_polling(allowed_updates=Update.ALL_TYPES)`

  — [PTB v22.8 inlinekeyboard example](https://docs.python-telegram-bot.org/en/stable/examples.inlinekeyboard.html)
- PTB filters:
  - `filters.Chat(chat_id=...)`: "Which chat ID(s) to allow through". Also accepts a username.
  - `filters.FORWARDED`: "Messages that contain telegram.Message.forward_origin" (based on `forward_origin` since v20.8).
  - `filters.PHOTO`
  - Filters combine with `&`.

  — [PTB filters docs](https://docs.python-telegram-bot.org/en/stable/telegram.ext.filters.html)
- Bot API Message fields: `forward_origin` (where a forwarded message came from), `document` ("Message is a general file"), and `photo` (an array of PhotoSize). — [Telegram Bot API](https://core.telegram.org/bots/api)
- getUpdates `timeout`: "Timeout in seconds for long polling. Defaults to 0, i.e. usual short polling" (short polling is for testing only). setWebhook `secret_token` is sent in the header `X-Telegram-Bot-Api-Secret-Token`. — [Telegram Bot API](https://core.telegram.org/bots/api)
- Rate limits:
  - "In a single chat, avoid sending more than one message per second." Sustained bursts produce 429 errors.
  - Groups: 20 messages per minute.
  - Bulk: about 30 messages per second unless paid broadcasts are enabled (up to 1000 per second).
- Files and update delivery:
  - Uploads up to 50 MB.
  - `getFile` downloads only work for files up to 20 MB.
  - Long polling and webhooks are mutually exclusive.
  - Webhooks need SSL on port 443, 80, 88 or 8443.

  — [Telegram Bots FAQ](https://core.telegram.org/bots/faq)
- LangChain v1 HumanInTheLoopMiddleware:
  - Use `create_agent(..., middleware=[HumanInTheLoopMiddleware(interrupt_on={"send_email": True, "search": False})], checkpointer=...)`.
  - Invoke with `config={"configurable":{"thread_id": ...}}`.
  - Resume with `agent.invoke(Command(resume={"decisions":[{"type":"approve"}]}), config=config)` "Same thread ID to resume the paused conversation".

  — [LangChain guardrails: HITL](https://docs.langchain.com/oss/python/langchain/guardrails#human-in-the-loop)
- Decision types are `approve`, `edit` (`{"type":"edit","edited_action":{"name":..., "args":{...}}}`), `reject` (optional `message`) and `respond` (`message` required; "Use respond only when the human is acting as the tool", not to deny side-effecting tools). The batched interrupt payload has `action_requests` and `review_configs`, with one decision per action, in order. Further details:
  - Per-call mode exists: `interrupt_mode="per_call"`, langchain>=1.4.6. Resume it with a dict keyed by interrupt ID.
  - "You must configure a checkpointer". `InMemorySaver` is only for testing; use `AsyncPostgresSaver` or `MongoDBSaver` in production.
  - `version="v2"` returns a `GraphOutput` with `.interrupts`.

  — [LangChain human-in-the-loop](https://docs.langchain.com/oss/python/langchain/human-in-the-loop); [Resume each call by ID](https://docs.langchain.com/oss/python/langchain/human-in-the-loop#resume-each-call-by-id)
- When resuming you must use the same thread ID. The node restarts from its beginning, so code before `interrupt()` runs again. — [LangGraph interrupts](https://docs.langchain.com/oss/javascript/langgraph/interrupts#resuming-interrupts)

### Inferences
- Suggested wiring (PTB + LangChain):
  1. Agent compiled once with a durable checkpointer, e.g. `SqliteSaver` or `AsyncSqliteSaver` for a laptop. These come from the `langgraph-checkpoint-sqlite` package; the docs name Postgres and Mongo, so SQLite is my inference of a lighter local option.
  2. On a new job, run the agent with `thread_id=str(chat_id)`. Using a per-job thread id such as `f"{chat_id}:{job_id}"` avoids one pending interrupt blocking other conversations. This is a design inference: with one thread per chat, only one approval can be pending at a time.
  3. When `result.interrupts` is non-empty, render each `action_request` (tool `apply_via_email`, args to, subject, attachment) as a job card. The card has buttons `callback_data=f"ap|{job_id}"`, `f"ed|{job_id}"` and `f"sk|{job_id}"`. Telegram limits callback_data to 1-64 bytes (UNCONFIRMED this session; the API page section was not reached), so keep ids short and store details in your own DB.
  4. In `CallbackQueryHandler`:
     - first `await query.answer()`
     - map Apply to `{"type":"approve"}` and Skip to `{"type":"reject","message":"User skipped"}`
     - for Edit, prompt the user for text, then send `{"type":"edit","edited_action":{...}}`
     - then `await agent.ainvoke(Command(resume={"decisions":[d]}), config={"configurable":{"thread_id": tid}})`
     - finally `query.edit_message_text(...)` with the outcome
  5. Apply the owner-only guard to every handler: `filters.Chat(chat_id=OWNER_ID)`. CallbackQueryHandler takes no filters, so check `update.effective_user.id == OWNER_ID` inside the callback handler. That `CallbackQueryHandler` lacks a `filters` argument is my recollection of PTB, UNCONFIRMED this session.
- Inputs:
  - WhatsApp export `.txt`: a document message. Download with `await (await msg.document.get_file()).download_to_drive()`, under 20 MB.
  - Screenshots: `msg.photo[-1]` is the largest size. Send it to a vision model or OCR.
  - Forwarded posts: catch them with `filters.FORWARDED`.
- Outputs: tailored CV PDF via `await bot.send_document(chat_id, document=open(path,"rb"), filename="CV.pdf", caption=...)`.
- Polling vs webhook: on a laptop behind NAT, `run_polling()` needs no public URL or TLS certificate. Webhooks only make sense on a server, or with a tunnel. A single user is far under the 1 msg/s per-chat limit.
- aiogram 3 is a fine async alternative, but its current version was not checked this session. PTB is recommended for its documentation depth and official examples.

### Gaps
- aiogram's current version and API were not verified (fetch budget).
- The exact text on the Bot API `callback_data` limit and on `answerCallbackQuery` was not retrieved.
- There is no official LangChain example that combines Telegram with HITL. The wiring above is synthesised from the two sets of docs.

## 3. One-tap applying per channel

### Takeaway
"Press Apply and it's done" is only truly achievable, and legitimate, for email applications sent from the user's own Gmail (gmail.send). ATS candidate-submit APIs (Greenhouse, Lever, Workable) all need employer-issued keys or tokens, so a third-party candidate tool cannot use them. For ATS jobs, Rozee.pk and everything else, the honest pattern is a "prefilled handoff":
- open the apply URL with the CV and answers ready, or
- pre-fill the form locally with Playwright or an extension, with the user clicking the final Submit themselves.

This is the same pattern Simplify uses.

### Cited Findings
- Gmail API sending (Python):
  - build an `EmailMessage`
  - attach with `add_attachment(data, maintype, subtype, filename)`
  - encode with `base64.urlsafe_b64encode(msg.as_bytes()).decode()`
  - call `service.users().messages().send(userId="me", body={"raw": raw}).execute()`

  The Java sample uses scope `GMAIL_SEND` (`https://www.googleapis.com/auth/gmail.send`). — [Gmail API: Sending email](https://developers.google.com/workspace/gmail/api/guides/sending)
- Greenhouse Job Board API: "Job Board data is publicly available, so authentication is not required for any GET endpoints." Application submission is `POST https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs/{id}` with HTTP Basic auth using the employer's Job Board API key, which is "a secret key". Greenhouse advises routing form posts through your own servers so the key is not exposed. It recommends the Embedded Job Application over custom forms. — [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html)
- Lever Postings API: `GET /v0/postings/SITE` and `GET /v0/postings/SITE/POSTING-ID` need no auth. `POST /v0/postings/SITE/POSTING-ID?key=APIKEY` needs a key that a Lever Super Admin generates. The limit is 2 application POSTs per second (429 above that). The hosted form `jobs.lever.co/{site}/{posting-id}/apply` is recommended as best practice. — [lever/postings-api](https://github.com/lever/postings-api)
- Workable: `POST https://{subdomain}.workable.com/spi/v3/jobs/{shortcode}/candidates` needs scope `w_candidates` and a bearer token. `sourced` defaults to true (no "thank you for applying" email); `"sourced": false` creates an applied candidate. The use cases listed are employer-side (migrating candidates, custom website forms). — [Workable API: create candidate](https://workable.readme.io/reference/job-candidates-create)
- Simplify Copilot autofills supported application pages ("Autofill this page"). The user is told to "review the full application and choose the employer's final Submit button yourself." — [Simplify help: Installing and Setting up Copilot](https://help.simplify.jobs/articles/1749022-installing-and-setting-up-copilot)
- The Rozee app lets users "create your professional profile" and "review, apply or skip jobs on Rozee with simple swipes". The description does not spell out login or CV requirements. — [Rozee on App Store](https://apps.apple.com/us/app/rozee/id990916598)

### Inferences
- (a) Email: fully automatable after a single OAuth consent. `gmail.send` is a send-only scope. For personal use the app can stay in "Testing" with the user added as a test user. Google's verification requirements for sensitive scopes were not fetched this session (UNCONFIRMED), so check the OAuth consent-screen docs. Keep HITL approval before every send.
- (b) Greenhouse, Lever, Workable and JazzHR: no documented candidate-side submit endpoint works without employer credentials. Using an employer key you were not issued, or reverse-engineering the hosted forms' internal endpoints, would be an unauthorised use. Reading public job JSON is fine for Greenhouse and Lever, which say outright that GET needs no auth.
- JazzHR and Hirestream were not researched (budget); treat them as unknown.
- (c) Rozee.pk "Apply" almost certainly needs a logged-in Rozee account with a Rozee profile (implied, UNCONFIRMED). Automating Rozee logins or applications would need checking against Rozee's terms, which were not fetched. The safe pattern is a deep link that opens the Rozee job page for the user to tap Apply in the app or browser.
- (d) Prefilled handoff: the bot sends the apply URL, the tailored CV PDF, and copy-paste answers (cover note, expected salary, notice period). Optionally, a Playwright script on the user's own machine opens the form with a visible browser (`headless=False`) in the user's own browser profile, fills the fields, uploads the CV, and stops before Submit. This mirrors Simplify's documented "you click Submit" pattern. It is a user-initiated, one-form-at-a-time action, as opposed to bulk bot submission. It is likely acceptable, but any given ATS or site ToS may still forbid automated access, and those ToS were not reviewed. Do not attempt CAPTCHA bypass or mass auto-submission.

### Gaps
- No ATS terms-of-service text on candidate-side automation was retrieved: Greenhouse, Lever and Workable candidate privacy and terms pages were not fetched.
- JazzHR, Hirestream and Rozee.pk application flows and terms were not verified.
- The Gmail attachment size limit and Google OAuth app-verification requirements for `gmail.send` were not verified.

## 4. LinkedIn job links shared from chats

### Takeaway
The legal ways to get LinkedIn job text are user-initiated:
1. The user copies and pastes the job description into Telegram (simplest, zero risk).
2. A small browser extension or bookmarklet that the user clicks while viewing the job, which reads the DOM of the page they already have open and posts the text to the bot or local backend. This is how Simplify-style extensions work, though LinkedIn's prohibited-extensions policy still applies (see below).

A Telegram share from the LinkedIn app normally delivers only the URL (UNCONFIRMED). Server-side fetching of `linkedin.com/jobs/view/...` pages should be avoided: LinkedIn's robots.txt and User Agreement prohibit automated access and scraping. Our own fetch tool was refused with "robots_disallowed" on linkedin.com pages.

### Cited Findings
- linkedin.com/robots.txt, /legal/user-agreement and its help article on prohibited software all returned "robots_disallowed" to an automated fetcher this session. This is first-hand evidence that LinkedIn disallows generic crawlers. — fetch attempts on [robots.txt](https://www.linkedin.com/robots.txt), [User Agreement](https://www.linkedin.com/legal/user-agreement)
- LinkedIn publishes a help article titled "Prohibited software and extensions" and another titled "Automated activity on LinkedIn". Contents were not fetched. — [Prohibited software and extensions](https://www.linkedin.com/help/linkedin/answer/a1341387); [Automated activity on LinkedIn](https://www.linkedin.com/help/linkedin/answer/90586)
- A third-party summary indexes a LinkedIn User Agreement provision titled "prohibition on scraping and automated data collection". It was not fetched. — [ConductAtlas](https://conductatlas.com/platform/linkedin/linkedin-user-agreement/prohibition-on-scraping-and-automated-data-collection/)
- Simplify's extension operates on the page the user has open and leaves final submission to the user. — [Simplify help](https://help.simplify.jobs/articles/1749022-installing-and-setting-up-copilot)

### Inferences
- UNCONFIRMED (from prior knowledge, not fetched this session): the LinkedIn User Agreement's section 8.2 "Don'ts" bars the following:
  - developing, supporting or using "software, devices, scripts, robots or any other means or processes (including crawlers, browser plugins and add-ons...)" to scrape the Services
  - copying profiles and other data
  - automating activity

  Verify the current wording before relying on it.
- Because LinkedIn's terms name "browser plugins and add-ons", even a user-triggered extension carries some ToS risk on LinkedIn specifically. The lowest-risk design:
  1. The default flow is paste: the bot asks "paste the job description" whenever it sees a linkedin.com/jobs URL.
  2. Optionally, a one-click bookmarklet or extension button that sends `document.body.innerText` (or the job-description container) of the page the user is viewing, only when the user clicks it. It never crawls, opens tabs or paginates.
  3. Never fetch LinkedIn URLs server-side.
- Chrome extension mechanics: the `activeTab` permission plus `chrome.scripting.executeScript` on a toolbar click gives temporary access to only the current tab, with no broad host permissions. Chrome docs were not fetched this session (UNCONFIRMED).
- Telegram share sheet: sharing a LinkedIn job from the mobile app to Telegram typically sends a text message with the job URL, not the description. The bot receives a `Message.text` containing the URL (UNCONFIRMED; behaviour depends on the LinkedIn app).
- Teal and Huntr also offer "save job from LinkedIn" Chrome extensions that capture the job page being viewed. Their product pages were not fetched (UNCONFIRMED).

### Gaps
- The exact current text of the LinkedIn User Agreement and robots.txt could not be retrieved: the fetcher was blocked and the fetch budget ran out.
- Teal and Huntr product docs and Chrome `activeTab` docs were not fetched.
- No authoritative source was found on whether LinkedIn treats user-initiated, single-page text capture extensions as "prohibited software". The risk is real but unquantified.
