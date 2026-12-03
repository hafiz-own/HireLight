# CLAUDE.md: Rizzume

Rizzume is a supervised AI job-hunting assistant for Pakistani students and fresh graduates. It finds jobs from permitted sources, scores them against the user's verified profile, writes an honest tailored CV and cover letter, and sends an application **only after the user approves it**. Read `PRD.md` for the product. This file is about **how we write the code**.

It is a teaching project for the PUCIT Agentic AI Lab. Students will read this code, so clear and simple beats clever.

## How we work: spec-driven development (SDD)

We build one feature at a time. Never start coding a feature without its spec and plan.

1. **Interview.** When I name a feature, interview me until you can write the spec. Ask about behaviour, inputs, outputs, edge cases and what is out of scope. Ask a few questions at a time, not twenty at once.
2. **Spec.** Write `specs/NNN-feature-name/spec.md` from `specs/TEMPLATE-spec.md`. It must have an **Acceptance checks** section: the exact tests or commands that prove the feature works. Stop and wait for my approval.
3. **Plan.** In plan mode, write `specs/NNN-feature-name/plan.md`: files to add or change, functions and models, test list, and any new dependency with the reason. Stop and wait for my approval.
4. **Implement.** Write the tests first where it is practical, then the code. Keep to the plan. If the plan turns out wrong, stop and tell me; don't quietly change direction.
5. **Verify.** Run `uv run pytest` and `uv run ruff check .`. Every acceptance check must pass. Show me the output, including failures.
6. **Commit.** One feature per commit (or a short series), message like `feat(sources): add Mustakbil RSS adapter`. Never commit `.env`, `data/`, CVs or tokens. Don't start the next feature until I say so.

If a request is outside the current spec, say so and suggest it as a new spec instead of doing it.

## Research and decisions: save everything

The PRD only holds what was chosen. Whenever you research something (a site, an API, a library, an endpoint test) or I paste research:

1. Write the full findings to a dated note, `research/notes/YYYY-MM-DD_<topic>.md`: sources with links, numbers, what you verified and how, what you rejected and why. Keep pasted material close to verbatim.
2. Add every resource to `research/RESOURCES.md` with its status and decision.
3. Add every product decision to `research/DECISIONS.md` (who decided, why, what was turned down).
4. Only then update `PRD.md`.

If you exclude or restrict something you found, tell me at the top of your reply.

## Stack and versions

- **Python 3.14** (course default), managed with **uv**. Add packages with `uv add <pkg>`, never `pip install`. Run everything with `uv run ...`.
- **LangChain v1, latest release** (`langchain`, `langchain-core`, `langgraph`). Before using a LangChain API, check the installed version (`uv pip show langchain`) and the current docs at docs.langchain.com (use the LangChain docs MCP server if available). Do **not** rely on memory: these APIs changed a lot in 2025-2026.
- **Ruff** for lint and format (`uv run ruff format .`). Type hints everywhere. Pydantic v2 for every data model.
- **pytest** for tests.
- **python-telegram-bot** (v22+) for the bot, the main user interface. Button presses resume HITL interrupts with `Command(resume=...)`; one thread id per job (`{chat_id}:{job_id}`).

## LangChain rules (course conventions)

Use:

- The Copilot is a **deep agent**: `from deepagents import create_deep_agent` (decided by bitbyte, 1 Dec 2026). Subagents are dictionary `SubAgent` specs passed to `subagents=`; HITL via `interrupt_on=`; persistent files via a `CompositeBackend` with `StoreBackend` routes. Check the Deep Agents docs (docs.langchain.com/oss/python/deepagents) before using any argument. Use `create_agent` only for a small standalone helper agent, and a LangGraph `StateGraph` only for a fixed pipeline with no LLM decisions; say why in the plan.
- `from langchain.agents.middleware import ...` for prebuilt middleware: `HumanInTheLoopMiddleware`, `SummarizationMiddleware`, `ModelCallLimitMiddleware`, `ToolCallLimitMiddleware`, `ModelFallbackMiddleware`, `PIIMiddleware`, `ToolErrorMiddleware`. Write custom middleware with the decorators (`@before_model`, `@wrap_tool_call`, ...) only when no prebuilt one fits.
- `from langchain.tools import tool` and `ToolRuntime` for tools. The docstring is what the model reads: make it precise.
- `from langchain.messages import HumanMessage, AIMessage, ...`.
- `from langchain.chat_models import init_chat_model` and `from langchain.embeddings import init_embeddings`.
- Structured output: `create_agent(..., response_format=Model)` or `model.with_structured_output(Model)`.
- Memory: a checkpointer (`InMemorySaver` in tests, `SqliteSaver` for real runs) for threads; a store (`runtime.store`) for the long-term profile.
- HITL resume: `Command(resume={"decisions": [{"type": "approve"}]})` (also `edit`, `reject`).
- MCP, if ever needed: `from langchain.mcp import MCPAdapter`.

Never use (removed, legacy or sunset):

- `AgentExecutor`, `initialize_agent`, `create_react_agent` (langgraph.prebuilt), `LLMChain`, `ToolExecutor`.
- `.with_fallbacks()` (use `ModelFallbackMiddleware`), `MultiServerMCPClient` (use `MCPAdapter`).
- `langchain-community` and anything imported from it (sunset 2026, prints a warning). That includes `PyPDFLoader` and `FAISS`. Use `pypdf` directly and `InMemoryVectorStore` or another maintained package.
- `from langchain.text_splitter import ...` (use `langchain_text_splitters`).

## Models and keys

- All chat models come from **one file, `src/rizzume/llm.py`**. Nothing else calls `init_chat_model`.
- Default: an OpenAI-compatible **OmniRoute** endpoint. Base URL, model name and key come from `.env` (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`), loaded with `python-dotenv`. Fallback: Groq (`groq:openai/gpt-oss-20b`) or local Ollama, wired through `ModelFallbackMiddleware`.
- Embeddings: `init_embeddings("ollama:nomic-embed-text")` (local, free).
- Free tiers are small (Groq is about 8K tokens a minute). Send only the facts a step needs, never the whole profile or a whole web page. Log token usage per run.
- Never hard-code keys. Never print them. `.env.example` lists every variable with a dummy value.
- Tracing: LangSmith through env vars only (`LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, ...). No code changes needed.

## Product rules: these are hard limits, not preferences

1. **Nothing leaves without approval.** Any tool that sends or submits (email, form) is listed in `HumanInTheLoopMiddleware(interrupt_on=...)`. A test must prove sending is impossible without an approve decision.
2. **Sources from the PRD only.** Read jobs only from sources in `PRD.md` section 7. Keep a polite per-site rate and cache, and store `source` and `source_url` on every job (show them in the UI). Do not build a public combined job feed.
3. **Public listings yes, personal accounts never.** Public job listings may be fetched even past bot blocks: plain requests, then realistic headers, then the shared Playwright browser fetcher (PRD F2.12). JobSpy (`python-jobspy`, F2.11) covers LinkedIn guest search, Indeed, Glassdoor and Bayt (its Google Jobs scraper is currently down); proxies only if configured. Never log in to, or act through, the user's LinkedIn, Indeed, Rozee or other accounts: no Easy Apply, no messaging, no applying on those sites.
   WhatsApp and Facebook groups are export, share or paste only. An unofficial WhatsApp client (wacli) may exist only as an opt-in, read-only adapter that is off by default and warns about the ban risk.
4. **No acting as the user on websites.** Never store a user's site passwords and never log in as them. When a step needs the user's account (applying on a job board, a login), hand off with a clear message and the link.
5. **No government portal automation** (NJP, FPSC, PPSC, NTS). Discover, summarise and remind only.
6. **No invented CV content.** Every generated bullet and cover-letter claim carries `source_fact_ids` pointing to facts in the user's verified profile. A deterministic validator rejects anything untagged, and any number, organisation or skill not in the cited facts. Missing skills are shown to the user as gaps, never written into the CV.
7. **Privacy by default.** Data stays local in `data/` (git-ignored). Mask CNIC and phone numbers in logs and traces (`PIIMiddleware` or a custom detector). Do not ask for CNIC unless a feature truly needs it. Provide a "delete my data" command.

## Project layout

```
src/rizzume/
  llm.py            # the only place models are created
  agent.py          # create_deep_agent: Copilot + subagents + middleware
  subagents.py      # Scout, Tailor, Reviewer SubAgent specs
skills/             # deep-agent skills (SKILL.md folders): tailor-cv-pk, cover-letter, screening-answers
  models.py         # Pydantic: CandidateProfile, Fact, JobPosting, JobRequirements, Application ...
  sources/          # one adapter per job source, all return list[JobPosting]
  tools/            # @tool functions the agent can call (thin wrappers over services)
  services/         # plain Python logic: parsing, scoring, tailoring, validation, rendering, email
  storage.py        # SQLite tracker + store setup
  cli.py            # entry point: uv run rizzume
  bot.py            # Telegram bot (python-telegram-bot, long polling, owner chat id only)
specs/              # NNN-feature/spec.md + plan.md, TEMPLATE-spec.md
tests/              # mirrors src/; fixtures/ holds saved JDs, RSS and API responses
data/               # user data, CVs, outputs (git-ignored)
```

Keep tools thin: the logic lives in `services/` as normal functions, so it can be tested without an agent.

## Testing rules

- Unit tests never call a real LLM or the network. Use saved fixtures in `tests/fixtures/` and a fake chat model (`GenericFakeChatModel` subclass with `bind_tools` returning `self`).
- Mark tests that hit real APIs or models with `@pytest.mark.live`; they are skipped by default (`uv run pytest -m live` to run them).
- Every source adapter has a test against a saved response. Every validator has tests with planted fabrications (a "trap" skill from the JD that is not in the profile must never appear).
- Agent-level tests check behaviour (which tool was called, that the run paused at the HITL interrupt), not exact wording.

## Commands

```bash
uv sync                      # install
uv run rizzume                # run the CLI
uv run pytest                # tests (offline)
uv run pytest -m live        # tests that call real services
uv run ruff check . && uv run ruff format .
```

## Style

- Small functions, clear names, docstrings on every public function and every tool.
- Comments explain **why**, not what.
- Prefer the standard library and the packages already in `pyproject.toml`. Ask before adding a dependency, and say why in the plan.
- Errors: tools return a short readable error message for the model instead of crashing the run (`ToolErrorMiddleware` or try/except in the tool).
- No emojis in code, logs or docs.
