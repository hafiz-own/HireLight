# Component 8: Orchestrator and web product

| | |
|---|---|
| Status | Draft v1.0 for review (3 Dec 2026) |
| Build step | 9 (then deployment in the next lab, then Telegram, all within v1) |
| Depends on | Foundation and whichever components are built and enabled |
| Agent shape | Deep agent (`create_deep_agent`) with the components as subagents and tools |

## 1. Purpose

Turn the components into one proper product. The user does everything from a web interface: see jobs, tailor, review and approve, track, manage memory and connectors, and switch any component on or off. A chat panel lets them ask the Orchestrator agent for anything in plain language.

## 2. Architecture

```
Next.js web app (TypeScript)  <->  FastAPI backend  <->  Orchestrator deep agent
                                         |                 |-- subagents: one per enabled component
                                         |                 |-- tools: component Python APIs
                                         |-- REST: jobs, profile, approvals, tracker, settings
                                         |-- SSE: streaming agent runs and job progress
                                         |-- scheduler: daily scout run, optional vault check
                                         '-- storage: shared store, SQLite, checkpointer
```

- **Orchestrator agent:** `create_deep_agent(model=..., tools=[...], subagents=[...], interrupt_on={...}, checkpointer=..., store=..., backend=...)`. Each enabled component contributes either a `SubAgent` dict or a `CompiledSubAgent` (its own compiled graph) through `as_subagent()`, plus thin tools over its `api.py`. The built-in general-purpose subagent is turned off so delegation goes only to real components.
- **Toggles:** the registry reads `enabled` per component from settings; the agent is rebuilt with only enabled components; the UI hides disabled ones and shows the manual path (for example "upload your own resume" when the Tailor is off, "paste a job" when the Scout is off).
- **Approvals:** every outward action from any component arrives as an `ApprovalRequest` (agent interrupts via `interrupt_on`, and component-level approvals) in one **Approvals** queue; the UI resumes with approve, edit or reject.
- **Threads:** one LangGraph thread per conversation and per job, so pending approvals never block each other.
- **Security (v1):** binds to 127.0.0.1, no login, CORS only for the local web app. Multi-user and auth come later.

## 3. Pages

| Page | What the user does |
|---|---|
| Dashboard | Today's new jobs, pending approvals, open vault questions, recent applications, component status |
| Jobs | All scouted roles with score, flags, source; filter and sort; pick to tailor; paste a job |
| Tailor | Choose a job or paste a JD; watch progress; view PDF, change list, gaps, scores; accept or ask for changes; download .tex/.pdf |
| Profile and memory | Facts by kind with evidence; confirm, edit, reject proposals; answer vault questions; upload any file; preferences |
| Connectors | Add, configure and remove connectors (GitHub, Gmail, Drive, files, Telegram later); scopes shown plainly |
| Approvals | Everything waiting to leave the machine, with preview and approve / edit / reject |
| Tracker | Applications by status, timeline, replies, reminders, CSV export |
| Portfolio (v2) | Proposed changes with diff and preview; publish after approval |
| Interview prep | Brief, questions, mock interview for a job |
| Settings | Component toggles, models (OmniRoute model per role), salary floor, daily send cap, TeX engine, schedule |
| Chat panel (on every page) | Ask the Orchestrator anything; it delegates to components and shows each step |

## 4. Functional requirements

- OR-1 Must load components from the registry and build the agent only from enabled ones.
- OR-2 Must expose each component's main actions through REST endpoints that call its `api.py`.
- OR-3 Must stream agent runs and long tasks to the UI (server-sent events), showing which component is working.
- OR-4 Must show one Approvals queue for all outward actions and resume the right thread on decision.
- OR-5 Must let the user toggle components and connectors in Settings without restarting the app.
- OR-6 Must offer the manual path when a component is off or missing.
- OR-7 Must schedule the daily scout run and optional vault check.
- OR-8 Must run fully on localhost in v1.
- OR-9 Must keep the UI usable without the CLI for every v1 flow.
- OR-10 Must show LangSmith trace links (when tracing is on) and token use per run.
- OR-11 (after deployment) Must offer a Telegram channel to control the deployed agent: notifications, job cards, approvals with buttons, commands, owner-only.

## 5. Specs

| Spec | Goal | Acceptance (summary) |
|---|---|---|
| `O-001-agent-and-registry` | Orchestrator deep agent built from enabled components. D58: the vault contributes a read-only subagent for chat questions about the profile, with the reader's lookups as tools (search, by kind, by skill, an entry with its bullets), confirmed facts only | With only the vault enabled, the agent has one subagent; toggling adds the next |
| `O-002-api` | FastAPI app: REST endpoints per component, SSE streaming | API tests with fake models for each endpoint |
| `O-003-approvals` | Unified approvals queue and resume | Approve resumes the right thread; reject records the reason |
| `O-004-web-shell` | Next.js app shell, layout, navigation, chat panel | Playwright test: pages load, chat streams a reply |
| `O-005-pages-core` | Dashboard, Profile and memory, Connectors, Settings | Playwright tests for confirm-fact and toggle flows |
| `O-006-pages-jobs-tailor` | Jobs and Tailor pages | Pick a job, tailor, view PDF and gaps |
| `O-007-pages-apply-track` | Approvals and Tracker pages | Approve a dry-run email; status updates |
| `O-008-pages-prep` | Interview prep page (Portfolio page in v2) | Mock interview renders |
| `O-009-scheduler` | Daily scout and vault check | Scheduled run creates new jobs and notifications |
| `O-010-e2e-eval` | End-to-end scenarios with subsets of components | Scenarios below pass |
| `O-011-deployment` | (next lab) Deployment of backend and agent | Decided in that lab |
| `O-012-telegram` | (after deployment) Telegram control channel | Owner-only bot: job card, approve button resumes the thread |

## 6. Judgment criteria and thresholds

- End-to-end scenarios pass: (a) vault only, (b) vault + tailor, (c) vault + scout + tailor + writer + apply (dry-run), (d) everything in v1 on.
- No outward action without approval in any scenario (hard fail).
- Every v1 flow doable in the UI (checklist reviewed by bitbyte).
- UI responsiveness: first streamed token visible within 2 s of sending a chat message on localhost (excluding model latency spikes).

## 7. Out of scope (v1)

Multi-user auth, mobile app, payments.

## 8. Open questions

- UI component library: shadcn/ui with Tailwind is my default (clean, common, Claude Code builds it well). Confirm at O-004.
- Deployment target is decided in the next lab (open there).
