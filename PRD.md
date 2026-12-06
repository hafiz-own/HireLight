# PRD: HireLight (main)

| | |
|---|---|
| Status | **Draft v1.1 for bitbyte's review** (3 Dec 2026; v1.1 folds in the 5 follow-up answers, D26). Restructured around standalone components. Previous single-agent PRD: `research/history/PRD.v0.11.md` |
| Owner | bitbyte (Lab instructor, PUCIT Agentic AI Lab) |
| Name | HireLight ("gives your resume rizz") |
| Repo | Private GitHub repo `hirelight`; the folder `LABS/Lab10/hirelight` is the repo root |
| Component PRDs | `prd/00-foundation.md` to `prd/08-orchestrator.md` |
| Decisions | `research/DECISIONS.md` (D17 onwards cover this restructure) |

## 1. Summary

HireLight is a personal AI job-hunting product. It knows the user (CV, GitHub and any file they hand it), finds and triages jobs, writes an honest tailored resume and application material for the jobs the user picks, sends applications only after the user approves them, tracks everything, keeps the user's portfolio up to date (v2), and helps them prepare for interviews.

It is built as **independent components**. Each one does one job as well as it can, has its own way of judging quality, and can be run and tested on its own from the command line. At the end, an **Orchestrator** combines them into one product with a proper web interface, where the user can switch any component on or off and work the way they want.

It is also a teaching project. Students see how every course idea (tools, structured output, memory, middleware, human-in-the-loop, RAG, multi-agent, deep agents, MCP, evals, deployment) becomes part of a real product.

## 2. Problem

- Jobs for Pakistani graduates are scattered across LinkedIn, Rozee, Mustakbil, newspaper ads, company career pages, WhatsApp groups and remote boards. Checking them daily is tedious.
- Students send one generic CV everywhere. Tailored CVs get about twice the interview rate (Huntr data: 5.75% vs 2.68%), but tailoring by hand is slow, so it rarely happens.
- Existing AI "auto-apply" tools are US-focused, spray low-quality applications and invent skills on CVs. No tool is built around a Pakistani jobseeker's real profile.
- A student's real evidence (GitHub repos, projects, certificates) rarely makes it into their CV or portfolio, and both go stale.

## 3. Users

- **v1: one user**, running HireLight on their own laptop (bitbyte first). No login, no accounts inside the app.
- **Later:** multiple users (accounts, separate data per user). v1 code keeps a `user_id` everywhere so this is an extension, not a rewrite.
- **Builders:** the lab class sees the code and the build process. The code must be high quality and readable; that is the only constraint for teaching.

## 4. Goals and non-goals

**Goals**

1. A shared, verified memory of the user that every component reads, kept fresh from the CV, GitHub and any file the user gives it.
2. A tailored, ATS-safe, one-page resume (in the user's own Jake's Resume LaTeX template) for any job description, with zero invented claims.
3. A daily, triaged list of real jobs that match the profile, from many sources, where the user chooses what to apply to.
4. Application material (cover letter, email, screening answers) and sending or handoff, always after approval.
5. A tracker of every job and application, with employer replies picked up automatically.
6. (v2) A portfolio that updates itself from the verified memory, with the user approving every change.
7. Interview preparation for shortlisted jobs (optional, last).
8. One web product (Orchestrator) where all of the above can be done easily, with components toggled on or off.
9. Each component judged by its own measurable criteria (evals), so we know it is good before we combine it.

**Non-goals (v1)**

- Multi-user accounts and login (later).
- Cloud deployment inside v1's build cycles (it is the next lab; the Telegram channel follows it, still within v1).
- Fully autonomous applying without the user's approval.
- Writing skills, numbers or experience the user does not have.
- Paid APIs or paid models by default (more providers come later).

## 5. Principles

1. **Best component first, product second.** Build each component until it meets its own judgment criteria before moving on. No hurry to squash things; fast, quality work, step by step.
2. **Copilot, not autopilot.** The agent does the work. Anything that leaves the machine (an email, a portfolio change, a form submission) waits for the user's approval.
3. **Honest by construction.** Every resume line, cover-letter claim and portfolio statement traces back to a fact the user confirmed. Missing requirements are shown as gaps, never written in.
4. **Reason before remembering.** When the user hands HireLight a file, it reasons about what is in it and asks questions when unsure, instead of blindly adding everything to memory.
5. **The user chooses the connectors.** Any connector the user adds (GitHub, Gmail, Drive, others) is supported properly, with the narrowest permissions that do the job. There is no blanket ban on personal accounts any more (D18).
6. **One memory, one data format.** All components share the Profile vault and the shared contracts (section 7). No component keeps its own private picture of the user.
7. **Private by default.** Data stays on the laptop in `data/`. PII is masked in logs and traces. The user can delete everything.

## 6. Components

| # | Component | One job | Agent shape (decide at the start of its cycle) | Main judgment criteria |
|---|---|---|---|---|
| 0 | **Foundation** | Shared core: contracts, storage, config, `llm.py`, connector framework, CLI, eval harness, fixtures | Plain Python, no agent | Contracts validate all fixtures; tests pass offline |
| 1 | **Profile vault** | The shared memory of the user: ingest CV, GitHub and any file; reason about it; ask questions; propose facts; keep them fresh | Deep agent (D42): skills, read-only sources folder, proposal tools, StoreBackend memory | No unconfirmed fact is ever used; extraction recall and precision on a hand-checked CV; questions asked when the evidence is ambiguous |
| 2 | **Resume tailor** | Job description in, tailored one-page resume out (Jake's template, PDF + .tex), with change list and gaps | Deep agent likely (Tailor + Reviewer subagent, LaTeX skill) | Zero fabrication on trap JDs (hard fail); compiles; one page; keyword coverage; LLM recruiter-judge score |
| 3 | **Job scout** | Find jobs from many sources, normalise, dedupe, triage against the profile, store | Deep agent for triage; adapters are plain Python | Triage agrees with ~30 hand-labelled jobs; dedupe rate; no expired or knocked-out job ranked high |
| 4 | **Application writer** | Cover letter, application email, answers to screening questions | Agent or pipeline (decide) | Zero fabrication; tone and length rules; unknown answers flagged, never guessed |
| 5 | **Apply and track** | Send email applications after approval, build handoff packs for every other channel, track status, read replies | Pipeline + HITL; small agent for reply classification | Sending is impossible without approval (test); never sends twice; reply classification accuracy |
| 6 | **Portfolio updater** (v2) | Keep the user's portfolio in sync with the verified memory, proposing changes for approval | Agent (decide) | Changes trace to facts; nothing published without approval; site still builds |
| 7 | **Interview prep** (optional, last) | Likely questions, company brief and mock interview for a shortlisted job | Agent | Questions grounded in the JD and profile; feedback quality judged on a small set |
| 8 | **Orchestrator** | One product: deep agent over all components, FastAPI backend, Next.js web UI, component toggles, approvals, chat; later deployment and Telegram | Deep agent with components as subagents and tools | End-to-end flows work with any subset of components switched on; UI usable without the CLI |

**Agent shape rule:** before each component's cycle, we reason about and decide whether it is a deep agent, a `create_agent` agent, a LangGraph workflow or plain Python, and record it in `research/DECISIONS.md`. The table gives the starting recommendation only.

**No UI for components 0 to 7.** Each runs through the CLI and a Python API. The Orchestrator is the only UI, unless a component strictly needs one (none does today).

## 7. Shared contracts and shared memory

### 7.1 Contracts

All components exchange data only through Pydantic v2 models in `src/hirelight/contracts/`. Each model carries `schema_version`. JSON Schemas are exported to `contracts/schemas/` and sample instances live in `fixtures/contracts/` so any component can be tested before the component that normally produces its input exists.

| Contract | Produced by | Used by |
|---|---|---|
| `Fact` (atomic, true statement with kind, details, evidence, status: proposed / confirmed / rejected; v2 keeps the document wording in `original_text` after a user edit, D46) | Profile vault | All |
| `Evidence` (where a fact came from: file, page or line, repo, commit, URL) | Profile vault | All |
| `Profile` (contact, facts, preferences, links) | Profile vault | All |
| `Preferences` (roles, cities from profile, remote, experience level, salary floor optional and unset by default, daily send cap) | Profile vault / Settings | Scout, Apply |
| `SourceDocument` (any ingested file or connector item, with type and text) | Connectors | Profile vault |
| `VaultQuestion` (a question the vault needs the user to answer, with context; v2 adds kind conflict / ambiguity and options that each set the related fact, D47) | Profile vault | Orchestrator UI, CLI |
| `IngestReport` (per ingested document: type, status, facts proposed and unchanged, questions, ignored items, contact outcome, tokens, memory suggestions; D43, D46) | Profile vault | Orchestrator UI, CLI |
| `MemorySuggestion` (a how-to-work rule the vault agent suggests, pending until the user accepts or rejects it; D46) | Profile vault | Orchestrator UI, CLI |
| `JobPosting` (normalised job with source, source_url, freshness fields, flags) | Job scout, or pasted by the user | Tailor, Writer, Apply, Interview prep |
| `JobRequirements` (must-haves, nice-to-haves, knockouts, apply method) | Job scout (or Tailor when given a raw JD) | Tailor, Writer |
| `TriageResult` (score, matched, missing, reason, knockout flags) | Job scout | Orchestrator, Apply |
| `ResumeDocument` (structured resume: heading, ordered sections, entries, bullets with `source_fact_ids`, free custom sections) | Resume tailor | Writer, Apply, Portfolio |
| `TailorResult` (ResumeDocument + PDF and .tex paths + change list + gaps + scores) | Resume tailor | Orchestrator, Apply |
| `ApplicationPack` (cover letter, email draft, screening answers, attachments, apply link) | Application writer | Apply |
| `Application` (job id, status, paths, sent_at, channel, notes) | Apply and track | Orchestrator |
| `ApprovalRequest` (what will leave the machine, who it goes to, preview, approve / edit / reject) | Any component with an outward action | Orchestrator UI, CLI, later Telegram |
| `PortfolioChange` (proposed diff to the portfolio, with source facts) | Portfolio updater | Orchestrator, Apply-style approval |

Rule: a contract changes only through a spec, with a version bump and updated fixtures. No component defines its own copy of a shared model.

### 7.2 Shared memory

- **Profile vault is the only writer of facts.** Other components read through a `ProfileReader` interface. When another component learns something new (for example the user tells the Tailor "I also know Docker"), it files a `Fact` with status `proposed` into the vault's queue; it never edits facts directly.
- **Storage:** a LangGraph store (SQLite locally, Postgres when deployed) for profile, facts, preferences and questions, namespaced by `user_id`; SQLite tables for jobs, applications and approvals; files (CVs, generated PDFs, .tex) under `data/`.
- **Agent memory vs user facts:** deep agents may keep their own `AGENTS.md`-style memory for how to work (for example "the user likes short bullets"). That is behaviour memory and is separate from facts about the user, which live only in the vault.
- **Fallback for building out of order:** any component can read a hand-written `fixtures/contracts/profile.json` instead of the live vault (`--profile <file>`). We try to build in an order that avoids this, and use it only when unavoidable.

## 8. Connectors (plugins)

The user can add any connector they want, and every connector we ship is built properly (auth, scopes, errors, tests). Connectors are plugins behind one interface in the Foundation, so new ones do not touch component code.

- **Interface:** name, auth type (none, file, token, OAuth, MCP server), scopes, capabilities (read files, read repos, write repo, send email, read email, read drive), and `fetch()` returning `SourceDocument`s, or an action method for outward capabilities.
- **MCP connectors** are allowed through `MCPAdapter` (Lab 7), for example a GitHub MCP server.
- **Outward actions** (send email, push or open a PR, submit a form) always go through an `ApprovalRequest`.
- **Least privilege:** read-only scopes unless the user turns on an outward action; repo access only for repos the user allows.

| Connector | Capabilities | First used by | v1 |
|---|---|---|---|
| File upload (PDF, .tex, .docx, .md, .txt, images) | read | Profile vault, Tailor (JD files), Scout (pasted jobs, chat exports) | Yes |
| GitHub | read repos the user allows (public and private); in v2, write to the portfolio repo the user points at | Profile vault; Portfolio updater (v2) | Yes (read); write in v2 |
| Gmail | send (after approval), read replies to threads HireLight sent | Apply and track | Yes |
| LinkedIn data export (file) | read | Profile vault | Yes (as a file type) |
| Google Drive | read chosen files | Profile vault | Should (if time allows) |
| Telegram | channel to control the deployed agent | Orchestrator | v1, after deployment |
| Job sources (JobSpy, RSS, APIs, Playwright fetcher) | read public listings | Job scout | Yes (see `prd/03-job-scout.md`) |

## 9. Building order

Each step is testable on its own or with what has been built so far. Arrows show which earlier steps it uses. Where a step would need something not yet built, it reads a fixture in the shared format.

| Step | Component | Uses | Testable on its own because |
|---|---|---|---|
| 1 | Foundation | none | Pure library: contracts, storage, config, CLI, connector framework, eval harness |
| 2 | Profile vault | 1 | Takes files and connectors, writes the store; CLI to ingest, review, answer questions |
| 3 | Resume tailor | 1, 2 | Reads the vault (or `profile.json`), takes a JD text, file or URL |
| 4 | Job scout | 1, 2 | Reads preferences and profile from the vault; adapters tested on saved fixtures |
| 5 | Application writer | 1, 2, (3) | Uses the vault and a job; uses the tailored resume when present, otherwise the master resume |
| 6 | Apply and track | 1, (3), (5) | Takes any `ApplicationPack`; dry-run mode needs no Gmail |
| 7 | Portfolio updater (**v2**, not in v1) | 1, 2 | The user connects GitHub and points it at the portfolio repo; proposes a diff; PR only after approval |
| 8 | Interview prep (optional) | 1, 2, (3) | Takes a job and the vault |
| 9 | Orchestrator + web UI | 1 and whatever is built | Component registry: switched-off or missing components are hidden and the manual path is offered |
| 10 | Deployment (next lab) | 9 | |
| 11 | Telegram channel (v1) | 9, 10 | Controls the deployed agent |

Parentheses mean optional: the step works without it. The Lab 10 demo shows as much of this as is built by Monday 7 Dec 2026 at good quality; we do not cut corners to reach further.

## 10. Orchestrator and web product (summary)

Full detail in `prd/08-orchestrator.md`.

- **Backend:** FastAPI. Wraps the Orchestrator deep agent and every component's Python API; streams agent runs to the browser (server-sent events); exposes approvals, jobs, profile, tracker and settings as REST endpoints. LangGraph checkpointer for threads and pending approvals.
- **Frontend:** Next.js (TypeScript). Pages: Dashboard, Jobs, Tailor, Profile and memory, Approvals, Tracker, Interview prep, Settings (Portfolio page in v2) (component toggles, connectors, models, salary floor). A chat panel to ask the Orchestrator anything.
- **Toggles:** a switched-off component disappears from the agent's subagents and tools and from the UI, and the UI offers the manual path (for example "upload your own resume" when the Tailor is off).
- **v1 runs on localhost only**, bound to 127.0.0.1, no login. Deployment is the next lab. Telegram is the second channel, added after deployment, to show students ways to control a deployed agent.

## 11. Evals and judgment

- Every component ships `evals/<component>/` with a small LangSmith dataset and evaluators that encode its judgment criteria (section 6). A component is not "done" until its eval passes the thresholds written in its PRD.
- Offline unit tests never call a real model or the network (fixtures and fake models). Live and eval runs are marked and run on demand.
- Evals pin one model with OmniRoute auto-routing off so scores are comparable across runs.
- Fabrication is tested with planted "trap" requirements in job descriptions: a trap skill must never appear in any generated document.

## 12. Models and cost

- Everything goes through OmniRoute (OpenAI-compatible), configured in `llm.py`. Free tiers only at first; more providers later.
- A component can pin a cheaper model for judging or grading. Embeddings default to local Ollama.
- Token usage is logged per run and per component. Target under 20K tokens per tailored resume.

## 13. Non-functional requirements

- **Quality:** clean, typed, tested, readable code. That is the bar for students too.
- **Reliability:** a failing source, connector or component logs a clear error and the rest keeps working.
- **Testability:** each component testable alone; offline tests by default.
- **Privacy:** local data in `data/` (git-ignored), PII masked in logs and traces, `hirelight delete-my-data`.
- **Security:** tokens and `.env` never committed; OAuth scopes as narrow as possible; web server on localhost in v1.
- **Rate limits:** each job source enforces its own polite interval and cache.

## 14. Risks

| Risk | Mitigation |
|---|---|
| Resume fabrication | Fact vault with evidence, `source_fact_ids`, deterministic validator, Reviewer judge, change list for the user, trap-skill evals |
| LaTeX breaks on LLM output | Fill the user's fixed Jake's template from a structured `ResumeDocument`, escape text, compile check in the loop |
| Gold-plating one component eats the week | Each component PRD has explicit done criteria; we stop when they pass |
| Contracts drift between components | One contracts package, versioned, fixtures validated in CI |
| Integration pain at the end | Every component exposes the same shape (CLI, Python API, subagent adapter) from day one |
| Connector misuse or over-broad tokens | Least-privilege scopes, allowlists, outward actions behind approval |
| Sites block scraping | Three-tier fetcher, polite rates, proxy ladder, pasted-job path always works |
| Free-tier limits | Send only needed facts, cheaper models for judges, Ollama fallback |
| Wrong memory from a messy file | Vault reasons first, asks questions, only confirmed facts are used |

## 15. Open questions

All 34 questions in `research/open-questions-2026-12-03.md` and the 5 follow-ups of 3 Dec 2026 are answered (D17 to D26). Questions that belong to one component are listed in that component's PRD and are settled in its interview.

## 16. Prior art

Carried over from v0.11 (section 16 there): JobSpy (core dependency), Resume-Matcher (idea for deterministic pre-score), job-ops (ideas only, licence), JobNavigator, RenderCV (no longer the renderer: we use the user's Jake's LaTeX template), browser-use and Crawl4AI (candidates), curl_cffi (fetcher tier 2), AIHawk (counter-example for spray-applying). Full table: `research/history/PRD.v0.11.md`.
