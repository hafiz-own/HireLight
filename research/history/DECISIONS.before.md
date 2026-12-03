# Rozgar Copilot: decision log

Every product decision, newest last, with who decided, why, and what it changed. The PRD shows the current state; this file keeps the history and the options that were turned down.

| # | Date | Decision | Decided by | Why | Alternatives turned down | Changed |
|---|---|---|---|---|---|---|
| D1 | 2026-11-22 | Supervised copilot, not an auto-applier | bitbyte (decision card) | Research: auto-apply bots get accounts banned and low response; tailored applications convert about 2x better (Huntr data) | Fully autonomous applying | PRD v0.1 |
| D2 | 2026-11-22 | Add chat-group sources (WhatsApp export/paste, Telegram, Facebook paste, Reddit, company ATS watchlist) | bitbyte | Pakistani software jobs are posted daily in WhatsApp groups | Official-API-only sources | PRD v0.2 |
| D3 | 2026-11-22 | Telegram bot is the main interface: notify, review, press Apply | bitbyte | Fast review on the phone; buttons map to HITL resume | Web dashboard first | PRD v0.3 |
| D4 | 2026-11-22 | WhatsApp watcher via wacli, read-only, opt-in | bitbyte | Safer and steadier than a WhatsApp Web extension or whatsapp-web.js | Browser extension, whatsapp-web.js, Baileys | PRD F2.10 |
| D5 | 2026-11-22 | Project moves to Lab 9 (phases Lab 9 to 11) | bitbyte | Needs more time; Lab 8 got the coding agent | Lab 8 | PRD v0.4 |
| D6 | 2026-11-24 | Add JobSpy as a source (first opt-in, limited) | bitbyte ("yes add it"); option from Claude's card | Biggest single source of listings without accounts | Keep LinkedIn/Indeed paste-only (Claude's earlier silent exclusion, which bitbyte flagged) | PRD v0.5 |
| D7 | 2026-11-24 | Merge bitbyte's source map: WWR RSS, Workable jobs.md, JSearch, Bayt, GulfTalent, company career pages; LinkedIn guest search only via JobSpy | Claude, from bitbyte's research | Verified endpoints; one place enforces caps | Separate LinkedIn scraper | PRD v0.6 |
| D8 | 2026-11-24 | **Remove the "respect blocks / robots.txt / no proxies / no CAPTCHA" rule.** Keep only: never use or log into the user's accounts, never store site passwords | bitbyte: "remove the get around blocks condition if it doesn't compromise my account, remove it totally" | bitbyte won't use personal LinkedIn or WhatsApp accounts (except opt-in read-only wacli), so blocks only risk an IP, not an account | Keeping the no-circumvention rule | PRD v0.7, CLAUDE.md rules 2-4 |
| D9 | 2026-11-24 | Rozee via a Playwright headless browser (shared fetcher F2.12) | bitbyte: "playwright for now" | Rozee returns WAF 403 to plain requests | Paste/JSearch only; slow plain fetch from home IP | PRD F2.12, backlog 019 |
| D10 | 2026-11-24 | JobSpy becomes a normal on-by-default source; optional proxies in config | Claude, following D8 | No reason left for opt-in once D8 removed the rule | Opt-in with warning | PRD F2.11 |
| D11 | 2026-11-24 | Prior-art merge: drop Google from JobSpy (down per its FAQ), deterministic pre-score (F3.5), Gmail reply tracking (F7.4), prior-art section | Claude, from bitbyte's landscape report after verifying repos | Cheap filter before LLM spend; status updates without manual work | Integrating FormFilla (proprietary), Discord alerts, AIHawk-style applying | PRD v0.8 |
| D12 | 2026-11-24 | Caveats merge: three-tier fetcher (requests, curl_cffi, Playwright), fuzzy dedupe, freshness and ghost-job flags, agency flag, eligibility knockouts, screening-question rule, Workday handoff only | Claude, from bitbyte's caveats report after verifying the tools | Cheapest working fetch first; clean data before scoring; no wrong visa or salary answers | Crawl4AI as the fetcher (kept as candidate: bitbyte chose Playwright), browser-use form filling now (Phase 3 candidate), Discord alerts | PRD v0.9 |
| D13 | 2026-11-24 | Proxy ladder (F2.15): home IP, then mobile hotspot, then Webshare free, then ScraperAPI free for hard pages; pacing stays the main defence | Claude recommendation, after bitbyte asked for free options | Our volume is a few hundred small requests a day; JobSpy says 429s clear in about a minute | Public proxy lists (3.36% working, tampering), free residential networks (FBI: hijacked devices), Tor (blocked), AWS rotator for now (needs card, detectable) | PRD v0.10 |

## Standing working rules (from bitbyte)

- Anything found and excluded or restricted goes at the **top** of the reply, never only in a file (24 Nov).
- Save **all** research in full under `research/notes/`, resources in `research/RESOURCES.md`, decisions here; the PRD only holds what was chosen (24 Nov).
