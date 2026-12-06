# Component 0: Foundation

| | |
|---|---|
| Status | Draft v1.0 for review (3 Dec 2026) |
| Build step | 1 (first) |
| Depends on | nothing |
| Agent shape | Plain Python, no agent (decided, D27): nothing here needs judgment; Foundation supplies the building blocks agents use (model roles, contracts, store and checkpointer, approvals for `interrupt_on`, the `as_subagent()` contract, fake model, eval harness). Tools and skills belong to components |

## 1. Purpose

The shared core that every component stands on, so components can be built and tested independently and still fit together at the end. It contains no product feature of its own.

## 2. Scope

- Repo skeleton: uv project, `pyproject.toml`, ruff, pytest, pre-commit, `.env.example`, `.gitignore` (`data/`, `.env`, tokens).
- `src/hirelight/llm.py`: the only place models are created (OmniRoute through `init_chat_model`), named roles (`main`, `cheap`, `judge`), embeddings, model pinning for evals.
- `src/hirelight/contracts/`: every shared Pydantic model from main PRD section 7.1, with `schema_version`; JSON Schema export; fixtures.
- `src/hirelight/storage/`: LangGraph store setup (SQLite locally), SQLite tables (jobs, applications, approvals), `data/` paths, `ProfileReader` interface with two implementations (live store, fixture file).
- `src/hirelight/config.py`: settings from `hirelight.toml` + `.env` (pydantic-settings): enabled components, connectors, models, preferences overrides.
- `src/hirelight/connectors/base.py`: connector plugin interface and registry; the file-upload connector as the first built-in.
- `src/hirelight/approvals.py`: `ApprovalRequest` model and a CLI approval prompt (the Orchestrator UI reuses the same model later).
- `src/hirelight/cli.py`: `uv run hirelight <component> <command>`, with each component registering its own subcommands (Typer).
- `src/hirelight/registry.py`: component manifest (name, description, version, enabled, required contracts, connectors used, CLI app, Python API entry, subagent factory). The Orchestrator reads this later.
- Eval harness: helpers to create or update a LangSmith dataset, run evaluators, pin the model, and print a pass/fail table against thresholds.
- Test helpers: fake chat model, fixture loaders, temporary data dir.
- Logging with PII masking (CNIC, phone, email patterns).

## 3. Component contract (what every later component must provide)

Each component lives in `src/hirelight/components/<name>/` and exposes:

1. `manifest.py`: its `ComponentManifest`.
2. `api.py`: plain Python functions (the component's public API) that take and return shared contracts.
3. `cli.py`: Typer subcommands calling `api.py`.
4. `agent.py` (if it has an agent): a factory returning the compiled graph, and `as_subagent()` returning a `SubAgent` dict or `CompiledSubAgent` for the Orchestrator.
5. `evals/`: dataset builder + evaluators + thresholds.
6. Its own tests under `tests/components/<name>/`.

## 4. Functional requirements

- FD-1 Must validate every fixture in `fixtures/contracts/` against its model in a test.
- FD-2 Must let any component read a profile either from the live store or from a JSON file with the same `ProfileReader` interface.
- FD-3 Must create all models through `llm.py`; a test fails if `init_chat_model` is imported anywhere else.
- FD-4 Must load secrets only from `.env`; never log them.
- FD-5 Must mask PII in logs.
- FD-6 Must discover components from the registry and show only enabled ones in the CLI.
- FD-7 Must provide `hirelight doctor`: checks Python, uv, `.env` keys present, OmniRoute reachable, Ollama reachable, TeX engine present, store writable.
- FD-8 Must provide `hirelight delete-my-data` (asks for confirmation).

## 5. Specs (one SDD cycle each)

| Spec | Goal | Acceptance (summary) |
|---|---|---|
| `F-001-skeleton` | uv project, lint, tests, CI-ready layout, `.env.example` | `uv run pytest` and `uv run ruff check .` pass on an empty project |
| `F-002-llm` | `llm.py` with roles, OmniRoute config, pinning, embeddings | Unit test with env vars builds each role; live test (marked) gets a reply |
| `F-003-contracts` | The contracts whose fields are settled (`Evidence`, `Fact`, `Preferences`, `Profile`, `SourceDocument`, `VaultQuestion`, `JobPosting`, `JobRequirements`) + JSON Schema export + fixtures on bitbyte's real profile (D31, D32) | FD-1 test passes; schemas regenerate identically |
| `F-004-storage` | Store, `jobs` and `job_requirements` tables, `ProfileReader` (store + file), checkpointer (D34; `applications` and `approvals` tables come with A-001 and F-007) | Round-trip tests for profile, facts, questions, jobs |
| `F-005-config-registry-cli` | Settings, component manifest registry, CLI root, `doctor`, `delete-my-data` | `uv run hirelight --help` lists enabled components; `doctor` reports each check |
| `F-006-connectors-base` | Connector interface, registry, file-upload connector | A PDF, a .tex and a .docx fixture become `SourceDocument`s |
| `F-007-approvals` | `ApprovalRequest` and CLI approve / edit / reject prompt | Test: an action with no approval decision never runs |
| `F-008-eval-harness` | Dataset + evaluator + threshold helpers | A toy eval runs with a fake model and prints pass/fail |
| `F-009-langsmith-env` | LangSmith settings read only from `.env` (D40, D41), applied at startup; `doctor` LangSmith check | With the shell exporting LangSmith variables and a placeholder key in `.env`, nothing is sent and `doctor` shows LangSmith off |

### Contracts added later (D31)

Each is added to `src/hirelight/contracts/` at `schema_version` 1, with schema and fixture, by the spec that first needs it. That spec's interview settles the fields.

| Contract | Added by |
|---|---|
| `ApprovalRequest` | `F-007-approvals` |
| `ResumeDocument`, `TailorResult` | `T-001-master-template` (`prd/02-resume-tailor.md`) |
| `TriageResult` | first Scout spec that needs it (`prd/03-job-scout.md`) |
| `ApplicationPack` | first Writer spec (`prd/04-application-writer.md`) |
| `Application` | `A-001-tracker` (`prd/05-apply-and-track.md`) |
| `PortfolioChange` | first Portfolio spec, v2 (`prd/06-portfolio-updater.md`) |

## 6. Judgment criteria (done when)

- All specs above pass their acceptance checks.
- A new dummy component can be added by creating its folder and manifest only, and appears in the CLI (test).

## 7. Out of scope

Any product behaviour, any UI, any job source.

## 8. Open questions

- None. Typer for the CLI and pydantic-settings for config are confirmed (D28).
