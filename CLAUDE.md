# CLAUDE.md: HireLight

HireLight is a personal AI job-hunting product. It is built as independent **components** (Profile vault, Resume tailor, Job scout, Application writer, Apply and track, Interview prep; Portfolio updater in v2) on a shared **Foundation**, combined at the end by an **Orchestrator** with a proper web UI where components can be switched on or off.

- Product: `PRD.md` (main) and `prd/NN-<component>.md` (one PRD per component, with its specs and judgment criteria).
- Decisions and research: `research/DECISIONS.md`, `research/RESOURCES.md`, `research/notes/`.
- This file is about **how we build**. If this file and a PRD disagree, stop and ask.

The code is shown to students of the PUCIT Agentic AI Lab. The only teaching rule is: write high-quality, readable code.

## 1. Before you do anything

1. Read `PRD.md`, then the PRD of the component we are working on. Read other component PRDs only for the contracts they touch.
2. Never start a component, spec or task I have not named. Never start the next one until I say so.
3. If something I ask is outside the current spec, say so and propose it as a new spec.
4. If you find a notable tool, library, source or approach and decide to exclude, restrict or defer it, tell me **at the top of your reply**, with one line on why. Never record an exclusion only in a file.

## 2. How we work: one SDD cycle per component

Each component (see `PRD.md` section 9 for the order) gets its own cycle. Its PRD lists its specs. For the component:

**0. Decide the agent shape.** Before the first spec, reason with me about whether this component is a deep agent (`create_deep_agent`), a `create_agent` agent, a LangGraph workflow, or plain Python, and what its subagents, skills, tools and memory are. Record the decision in `research/DECISIONS.md` and in the component PRD.

Then for each spec in the component PRD, in order:

1. **Interview.** Interview me until you can write the spec. Ask about behaviour, inputs, outputs, edge cases, judgment criteria and what is out of scope. A few questions at a time.
2. **Spec.** Write `specs/<component>/<ID>-<name>/spec.md` from `specs/TEMPLATE-spec.md`. It must have **Acceptance checks**: the exact tests, commands or eval runs that prove it works. Stop for my approval.
3. **Plan.** In plan mode, write `plan.md` next to it: files to add or change, functions and models, contracts touched (with version bumps), test list, new dependencies with reasons. Stop for my approval.
4. **Tasks.** Break the plan into small tasks (`tasks.md` checklist). Work through them in order.
5. **Implement.** Tests first where practical, then code. Keep to the plan. If the plan turns out wrong, stop and tell me.
6. **Verify.** `uv run pytest`, `uv run ruff check .`, and for web work `pnpm lint && pnpm test`. Every acceptance check must pass. Show me the output, including failures.
7. **Commit.** One spec per branch and commit series, message like `feat(tailor): render ResumeDocument into Jake's template`. Never commit `.env`, `data/`, tokens or generated PDFs (the CV fixture under `fixtures/` is the one exception, D37). Fixtures are built on bitbyte's own real profile and CV and are committed (D32).

8. **Handoff.** After a spec is committed (or a component's step 0 is recorded), tell me it is a good time to clear the session: overwrite `research/SESSION.md` (status, next step, the prompt for the next session), commit it, and give me the prompt. Never break mid-implementation.

A component is **done** when all its specs pass and its eval meets the thresholds in its PRD (section "Judgment criteria and thresholds"). Report the eval table to me.

## 3. Research and decisions: save everything

The PRDs only hold what was chosen. Whenever you research something (a site, an API, a library, an endpoint test) or I paste research:

1. Write the full findings to `research/notes/YYYY-MM-DD_<topic>.md`: sources with links, numbers, what you verified and how, what you rejected and why. Keep pasted material close to verbatim.
2. Add every resource to `research/RESOURCES.md` with status and decision.
3. Add every product decision to `research/DECISIONS.md` (who decided, why, what was turned down).
4. Only then update the PRDs.

## 4. Stack

- **Python 3.14**, managed with **uv**. `uv add <pkg>`, never `pip install`. Run with `uv run ...`.
- **LangChain v1 (latest), LangGraph, Deep Agents (`deepagents`)**. Before using any of their APIs, check the installed version (`uv pip show <pkg>`) and the current docs at docs.langchain.com (use the LangChain docs MCP server if available). Do not rely on memory: these APIs changed a lot in 2025-2026.
- **Pydantic v2** for every data model; **pydantic-settings** for config; **Typer** for the CLI.
- **FastAPI** + Uvicorn for the backend (Orchestrator only); server-sent events for streaming.
- **Next.js (App Router, TypeScript)** for the web UI, in `web/`, managed with **pnpm**; Tailwind + shadcn/ui unless the Orchestrator PRD decides otherwise. Playwright for UI tests.
- **LaTeX:** Tectonic by default, TeX Live as an option (setting `tex.engine`). pypdf for page count and text checks.
- **Job sources:** `python-jobspy`, `feedparser`, `curl_cffi`, Playwright (Python) for the three-tier fetcher, `rapidfuzz` for dedupe.
- **Ruff** (lint and format), **pytest**, type hints everywhere.

## 5. LangChain rules

Use:

- **Deep agents:** `from deepagents import create_deep_agent`. Subagents as `SubAgent` dicts (`name`, `description`, `system_prompt`, `tools`, optional `model`, `response_format`, `skills`, `interrupt_on`) or `CompiledSubAgent(name=, description=, runnable=)` for a component's own compiled graph. Human-in-the-loop via `interrupt_on=`. Files via backends (`StateBackend` default; `StoreBackend` for persistent memory; `FilesystemBackend(root_dir=<abs path>, virtual_mode=True)` for a confined real folder; `CompositeBackend` to route paths). Skills as `SKILL.md` folders passed with `skills=`. Turn off the general-purpose subagent when only named subagents should be used. Check the Deep Agents docs before using any argument.
- `create_agent` (`from langchain.agents import create_agent`) for a small single-purpose agent; a LangGraph `StateGraph` for a fixed workflow; plain Python where no LLM decision is needed. Say which and why in the plan.
- Prebuilt middleware from `langchain.agents.middleware` (`HumanInTheLoopMiddleware`, `SummarizationMiddleware`, `ModelCallLimitMiddleware`, `ToolCallLimitMiddleware`, `ModelFallbackMiddleware`, `PIIMiddleware`, `ContextEditingMiddleware`, `TodoListMiddleware`, ...). Custom middleware with the decorators only when no prebuilt one fits.
- Tools: `from langchain.tools import tool` and `ToolRuntime`. The docstring is what the model reads: make it precise.
- Messages: `from langchain.messages import ...`. Models: `init_chat_model`, embeddings: `init_embeddings` (both only inside `llm.py`).
- Structured output: `response_format=Model` or `model.with_structured_output(Model)`.
- Memory: checkpointer (`InMemorySaver` in tests, `SqliteSaver` for real runs) for threads; LangGraph store for long-term data.
- HITL resume: `Command(resume={"decisions": [{"type": "approve"}]})` (also `edit`, `reject`).
- MCP: `from langchain.mcp import MCPAdapter`.

Never use (removed, legacy or sunset):

- `AgentExecutor`, `initialize_agent`, `create_react_agent` from `langgraph.prebuilt`, `LLMChain`, `ToolExecutor`.
- `.with_fallbacks()` (use `ModelFallbackMiddleware`), `MultiServerMCPClient` (use `MCPAdapter`).
- `langchain-community` and anything from it (sunset 2026), including `PyPDFLoader` and `FAISS`. Use `pypdf` and maintained vector stores.
- `from langchain.text_splitter import ...` (use `langchain_text_splitters`).

## 6. Models and keys

- All models come from **`src/hirelight/llm.py`**, nothing else creates one. Roles: `main`, `cheap`, `judge`, `vision` (image transcription, defaults to `main`, D48), plus embeddings.
- Default provider: **OmniRoute** (OpenAI-compatible): `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` in `.env`. Other providers come later through the same file.
- Embeddings: local Ollama (`ollama:nomic-embed-text`) by default.
- Evals pin one model with auto-routing off.
- Send only what a step needs (retrieved facts, parsed requirements), never the whole profile or a whole page. Log tokens per run and per component.
- Never hard-code or print keys. `.env.example` lists every variable with a dummy value. LangSmith tracing through env vars only.

## 7. Product rules (hard limits)

1. **Nothing leaves without approval.** Any action that sends, publishes or submits (email, PR or push, form) goes through an `ApprovalRequest`, enforced in the component's own code, and is also listed in `interrupt_on` when an agent calls it. A test must prove the action is impossible without an approve decision.
2. **No invented content.** Every resume bullet, cover-letter claim, answer and portfolio statement carries `source_fact_ids` pointing to **confirmed** facts. A deterministic validator rejects anything untagged and any number, organisation, date, title or skill not in the cited facts. Missing requirements are gaps shown to the user, never written in.
3. **Reason before remembering.** The Profile vault proposes facts with evidence and asks questions when unsure. Only the user confirms facts. Only the vault writes facts; other components file proposals.
4. **Connectors are the user's choice.** Support whatever connector the user adds, with the narrowest scopes that work, allowlists for repos and folders, and tokens only in `.env` or the OS keychain. Never store a site password in plain text.
5. **Public job listings may be read**, including past bot blocks (three-tier fetcher, PRD `prd/03-job-scout.md`), at a polite rate with caching, and every job keeps `source` and `source_url`. Do not republish listings as a public feed.
6. **No government portal automation** (NJP, FPSC, PPSC, NTS): discover, remind, checklist only.
7. **Privacy by default.** Data in `data/` (git-ignored). Mask CNIC, phone and email in logs and traces. `hirelight delete-my-data` must work.

## 8. Shared contracts and components

- Shared models live only in `src/hirelight/contracts/`, with `schema_version`. Change one only through a spec, bump the version, regenerate JSON Schemas (`contracts/schemas/`) and update `fixtures/contracts/`.
- Never define a private copy of a shared model inside a component.
- Every component lives in `src/hirelight/components/<name>/` and provides: `manifest.py`, `api.py` (public functions over contracts), `cli.py` (Typer subcommands), `agent.py` with `as_subagent()` if it has an agent, `skills/` if it uses deep-agent skills, and `evals/`.
- A component may import from `hirelight.foundation`-level packages (`contracts`, `storage`, `connectors`, `llm`, `approvals`, `config`) and from another component's `api.py` only. Never from another component's internals.
- If a needed component is not built yet, read its output from `fixtures/contracts/` (for example `--profile fixtures/contracts/profile.json`). Prefer building in the PRD's order so this is rare.
- No UI inside components. The Orchestrator owns the only UI.

## 9. Project layout

```
# This folder is the repo root (private GitHub repo `hirelight`).
PRD.md                      # main PRD
prd/NN-<component>.md       # one PRD per component
CLAUDE.md
src/hirelight/
  llm.py                    # the only place models are created
  config.py                 # settings (hirelight.toml + .env)
  registry.py               # component manifests, enabled flags
  approvals.py              # ApprovalRequest flow (CLI prompt; UI reuses it)
  cli.py                    # root CLI: uv run hirelight <component> <command>
  contracts/                # shared Pydantic models (+ schemas/ export)
  storage/                  # store, SQLite tables, ProfileReader
  connectors/               # connector plugins: base, files, github, gmail, drive, telegram ...
  honesty/                  # shared validator for source_fact_ids and claims
  components/
    vault/  tailor/  scout/  writer/  apply/  prep/   (portfolio/ in v2)
  orchestrator/             # deep agent + FastAPI app
web/                        # Next.js app (Orchestrator UI)
evals/                      # shared eval harness helpers
fixtures/contracts/         # sample instances of every contract
specs/<component>/<ID>-<name>/  spec.md, plan.md, tasks.md
specs/TEMPLATE-spec.md
tests/                      # mirrors src/; tests/fixtures/ holds saved JDs, feeds, API responses, sample CVs
research/                   # DECISIONS.md, RESOURCES.md, notes/, history/
data/                       # user data, real master CV in data/master/, outputs, store (git-ignored)
fixtures/master/            # bitbyte's master Jake's Resume .tex and its PDF, real data (committed, D32, D37)
```

## 10. Testing rules

- Unit tests never call a real model or the network. Use fixtures and a fake chat model (a `GenericFakeChatModel` subclass whose `bind_tools` returns `self`).
- Mark tests that hit real services with `@pytest.mark.live` (skipped by default; `uv run pytest -m live`). Mark eval runs with `@pytest.mark.eval` or run them with `uv run hirelight <component> eval`.
- Every source adapter and connector has a test against a saved response.
- Every honesty check has tests with planted fabrications: a trap requirement from a JD that is not in the profile must never appear in any output.
- Every outward action has a test proving it cannot run without approval.
- Agent tests check behaviour (which subagent or tool ran, that the run paused at the interrupt), not exact wording.
- UI: Playwright tests for each page's main flow, against the API with fake models.

## 11. Commands

```bash
uv sync                          # install Python deps
uv run hirelight --help            # CLI (lists enabled components)
uv run hirelight doctor            # environment checks
uv run hirelight <component> eval  # component eval
uv run pytest                    # offline tests
uv run pytest -m live            # tests that call real services
uv run ruff check . && uv run ruff format .
uv run hirelight serve             # Orchestrator API (once built)
cd web && pnpm install && pnpm dev && pnpm test   # web UI (once built)
```

## 12. Style

- Small functions, clear names, docstrings on every public function and every tool.
- Comments explain why, not what.
- Prefer the standard library and existing dependencies. Ask before adding one, and say why in the plan.
- Tools return a short readable error to the model instead of crashing the run.
- No emojis in code, logs or docs.
