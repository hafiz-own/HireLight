# Free proxy options for avoiding rate limits (24 Nov 2026)

Asked by bitbyte: "what options (free obv) do we have for proxies, to avoid rate limiting". Researched with web search plus page reads on 24 Nov 2026.

## How much traffic we actually need

Rough estimate from PRD defaults: JobSpy at 25 results per site, 3 runs a day, 4 sites (LinkedIn, Indeed PK, Glassdoor, Bayt). LinkedIn guest search returns about 10 jobs per page, so about 3 page requests per site per run, plus detail pages. That is on the order of **tens of requests per run and a few hundred a day**, mostly small HTML/JSON. JobSpy's README says LinkedIn 429s "clear within about a minute" and recommends proxies only "for larger searches"; it also says Indeed has no rate limiting and Glassdoor limits above about 2 requests a second (see `2026-11-24_caveats_failure_modes.md`). So at our volume, pacing (jitter, backoff) is the main defence and proxies are a fallback.

## Options found

| Option | What you get free | Type of IP | Limits and catches | Source |
|---|---|---|---|---|
| **Home connection + pacing** | Unlimited | Residential (PTCL, Nayatel, StormFiber...) | One IP; a burst gets a 429 that clears in about a minute (LinkedIn) | JobSpy README |
| **Mobile data hotspot** (Jazz, Zong, Telenor, Ufone) | Your data bundle | Mobile carrier IP, usually shared through carrier NAT; toggling airplane mode often gives a new IP | Uses your data; behaviour per carrier **not verified** (general knowledge) | none (unverified) |
| **Webshare free plan** | 10 proxies, "up to 1GB/month of data usage", "never expire" | Datacenter, shared with other users | "may be blocked by some sites"; card requirement and rotation not stated | [Webshare help](https://help.webshare.io/en/articles/8375287-do-you-offer-proxies-for-free), [TechRadar](https://techradar.com/best/best-free-proxies) |
| **Oxylabs free proxies** | 5 US-only IPs, up to 20 concurrent sessions, 5GB/month | Datacenter, US only | Figures from TechRadar (updated 9 Feb 2026), **not checked on Oxylabs' own site** | [TechRadar](https://techradar.com/best/best-free-proxies) |
| **ScraperAPI free plan** | "1,000 API Credits per month (with a maximum of 5 concurrent connections)"; 5,000 credits for the first 7 days | Their managed pool, handles retries and anti-bot | Per-request credits; JS rendering or premium pools cost more credits per request; card requirement not stated | [ScraperAPI docs](https://docs.scraperapi.com/resources/faq/plans-and-billing) |
| **AWS API Gateway rotation** (`requests-ip-rotator`, 1.7k stars, GPL-3.0) | API Gateway free for "the first million requests per region" (README), then about $3 per million + $0.09/GB | AWS datacenter, a new IP per request | Needs an AWS account (card); requests carry AWS headers like `X-Amzn-Trace-Id` and "can be easily identified and blocked"; must shut gateways down or "you may be charged"; AWS free-tier terms may have changed for new accounts (not checked) | [GitHub](https://github.com/Ge0rg3/requests-ip-rotator), [PyPI](https://pypi.org/project/requests-ip-rotator) |
| **IPRoyal free proxy list**, other public lists | Lists updated every ten minutes | Random public proxies | See the free-proxy study below | [TechRadar](https://techradar.com/best/best-free-proxies) |
| **Free web proxies** (Hide.me, VPNBook) | Browser web proxies (NL/DE/FI; US/UK/CA) | Proxy sites | Made for browsing by hand, not for scripts | [TechRadar](https://techradar.com/best/best-free-proxies) |
| **Tor** | Free | Tor exit nodes | Exit-node IPs are public and widely blocked (general knowledge, **not tested**) | none |

## What to avoid and why

- **Free public proxy lists.** "Free Proxies Unmasked" (arXiv 2403.02445) tested 640,693 proxies from 11 free providers daily for 30 months. "Only 34.5% of proxies were active at least once", and on average only 3.36% per run actually worked. 16,923 proxies manipulated content (most from misconfiguration, a small share malicious). Many ran on MikroTik routers with known CVEs. So they are unreliable and can tamper with traffic: never send tokens or cookies through them. [arXiv](https://arxiv.org/html/2403.02445v1)
- **Free "residential" proxy networks and free VPNs that sell bandwidth.** The FBI (IC3 alert I-031226-PSA, 12 March 2026) says residential proxy pools are built from devices enrolled without real consent: paid SDKs hidden in apps, "Free VPN services may enroll users' devices in a residential proxy network, without obtaining their consent", compromised IoT devices (streaming boxes, picture frames, car infotainment), malware in free or pirated software, and passive-income bandwidth apps. Using such a pool means routing through other people's hijacked devices. [IC3](https://www.ic3.gov/PSA/2026/PSA260312), also [Kaspersky](https://www.kaspersky.com/blog/residential-proxies-risks-and-mitigation/50991/), [Spamhaus](https://aica7woo3ohwoomaechaecoiph4xayah.spamhaus.org/resource-hub/compromised/lets-talk-about-the-danger-of-residential-proxy-networks/), [CSA research note](https://labs.cloudsecurityalliance.org/wp-content/uploads/2026/08/CSA_research_note_residential_proxy_botnet_ecosystem_20260813-csa-styled.pdf)

## Recommendation (Claude)

A small **proxy ladder** in config, tried in order only when a site returns 429 or 403 repeatedly:

1. Home connection with jitter and backoff (default, no proxy).
2. Mobile hotspot as a second network, switched by hand or by running the fetch job on a second device.
3. Webshare's 10 free datacenter proxies (1GB/month is plenty for HTML/JSON listings), passed to JobSpy's `proxies=` list and to the fetcher.
4. ScraperAPI's 1,000 monthly credits as the last resort for the hardest pages (Rozee), not for every request.

Optional for later: AWS API Gateway rotation if an AWS account already exists. Avoid public proxy lists and free residential networks.

Implementation sketch: `proxies:` section in config with named pools and per-site policy; health check each proxy at start (one request to a neutral URL); drop proxies that fail twice; log which pool served each request; never send Gmail or Telegram traffic through a proxy.

## Sources

- [Webshare help: do you offer proxies for free](https://help.webshare.io/en/articles/8375287-do-you-offer-proxies-for-free)
- [ScraperAPI plans and billing](https://docs.scraperapi.com/resources/faq/plans-and-billing)
- [requests-ip-rotator on GitHub](https://github.com/Ge0rg3/requests-ip-rotator)
- [Free Proxies Unmasked (arXiv 2403.02445)](https://arxiv.org/html/2403.02445v1)
- [FBI IC3 PSA I-031226-PSA](https://www.ic3.gov/PSA/2026/PSA260312)
- [TechRadar best free proxies 2026](https://techradar.com/best/best-free-proxies)
- Background read, not quoted: [Kaspersky on residential proxies](https://www.kaspersky.com/blog/residential-proxies-risks-and-mitigation/50991/), [Spamhaus](https://aica7woo3ohwoomaechaecoiph4xayah.spamhaus.org/resource-hub/compromised/lets-talk-about-the-danger-of-residential-proxy-networks/), [Rhino Security Labs on API Gateway IP rotation](https://rhinosecuritylabs.com/aws/bypassing-ip-based-blocking-aws/), [Proxyway Webshare review](https://proxyway.com/reviews/webshare-proxies), [ScrapingBee pricing write-up](https://www.activepieces.com/blog/scrapingbee-pricing-2026-plans-and-credit-costs)

## Follow-up: JobSpy's proxy support and maintenance (24 Nov 2026)

bitbyte asked whether "JobSpy is actively maintained ... with proxy support built in rather than bolted on" is true.

**Proxy support (JobSpy README, read 24 Nov):**
- `proxies`: "in format ['user:pass@host:port', 'localhost'], or a single proxy as a string"; "each job board scraper will round robin through the proxies". `localhost` is not defined in the README; it appears only as a list entry (likely "no proxy").
- "socks proxies on LinkedIn, Indeed and BDJobs need pip install "requests[socks]""
- `ca_cert`: "path to CA Certificate file for proxies"
- Overview: "Proxy support to bypass blocking". FAQ: "Try using the proxies param to change your IP address." `fetch_description` "Adds one request per job, so use proxies for larger searches".
- So: built in as a parameter that rotates through proxies you supply. JobSpy does not provide proxies itself.

**Maintenance (PyPI release history, read 24 Nov):** 1.5.0 on 20 Nov 2026, 1.4.1 on 23 Oct 2026, 1.4.0 on 19 Oct 2026, 1.3.0 on 8 Oct 2026, 1.2.0 on 2 Oct 2026, and before that 1.1.82 on 28 Jul 2025. So very active since October 2026 after a gap of about 14 months. Its Google Jobs scraper is currently down (FAQ), so not every board keeps pace.

**Residential proxies:** free residential pools are the ones the FBI warns about (see above). Paid residential providers exist (not free, so out of scope for now). A mobile hotspot is the free way to get a consumer (non-datacenter) IP. If a paid residential pool is ever added, it is only a new entry in the F2.15 ladder config.

Sources: [JobSpy README](https://github.com/speedyapply/JobSpy), [python-jobspy on PyPI](https://pypi.org/project/python-jobspy/)
