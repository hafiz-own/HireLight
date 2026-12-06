# Spec F-001: Repo skeleton

| | |
|---|---|
| Status | Done (3 Dec 2026) |
| Component | foundation (`prd/00-foundation.md`) |
| Spec ID | F-001 |
| PRD refs | Foundation section 2 (repo skeleton), FD-4 (secrets only from `.env`) |
| Contracts touched | None |

## Goal

A clean, local-only Python project that later specs build on. A developer can clone the repo, run `uv sync`, and get a working `hirelight` command, passing tests and lint, and git hooks that block common mistakes.

## User stories

- As the builder, I want `uv sync` then `uv run pytest` and `uv run ruff check .` to pass on a fresh clone, so every later spec starts from a green baseline.
- As the builder, I want `uv run hirelight --help` and `--version` to work, so later specs only add subcommands.
- As the builder, I want a commit containing `.env`, anything under `data/`, or a PDF to be refused, so private data and generated CVs never reach git.
- As a student reading the repo, I want a short README with the setup commands.

## Behaviour

Already done by hand before this spec (D28, and the workspace fix of 3 Dec 2026): `uv init --package`, Python pinned to 3.14 (`.python-version`), own `uv.lock` and `.venv`, dependencies added. This spec covers the rest.

1. **`pyproject.toml`**
   - `description = "Personal AI job-hunting copilot"`. `authors` keeps the name and drops the email.
   - `[project.scripts] hirelight = "hirelight.cli:app"` (replaces `hirelight:main`).
   - `[tool.ruff]`: `line-length = 100`, `target-version = "py314"`. `[tool.ruff.lint] select = ["E", "F", "I", "B", "UP"]`.
   - `[tool.pytest.ini_options]`: `testpaths = ["tests"]`; markers `live` (calls real services) and `eval` (runs a component eval); `addopts = "-m 'not live and not eval'"` so both are skipped by default; a `filterwarnings` entry that ignores only the langsmith `asyncio.iscoroutinefunction` DeprecationWarning.
2. **`src/hirelight/cli.py`**: a Typer app `app` with a `--version` option that prints `hirelight <version>`. The version is read with `importlib.metadata.version("hirelight")`. `--help` lists the options; there are no subcommands yet (F-005 adds them). `src/hirelight/__init__.py` loses the `main()` stub that `uv init` generated.
3. **`tests/test_cli.py`**: tests through Typer's `CliRunner`.
4. **`.gitignore`**: `.env`, `data/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `*.pdf`, plus the LaTeX build outputs `*.aux`, `*.log`, `*.out`.
5. **`.env.example`**: every variable known today, with dummy values and a one-line comment each: `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `OLLAMA_BASE_URL`, `LANGSMITH_TRACING=false`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`. F-002 refines them. No code reads them yet.
6. **`.pre-commit-config.yaml`**
   - Local hooks `uv run ruff check --fix` and `uv run ruff format`, so the hooks use the locked ruff version.
   - From `pre-commit/pre-commit-hooks`: `trailing-whitespace`, `end-of-file-fixer`, `check-yaml`, `check-toml`, `check-added-large-files`.
   - A local `language: fail` hook named `block-private-files` that matches `^\.env$`, `^data/` and `\.pdf$` and refuses the commit with a clear message.
7. **`README.md`**: one paragraph saying what HireLight is, the setup steps (`uv sync`, `uv run pre-commit install`, `cp .env.example .env`), the common commands (CLAUDE.md section 11, only the ones that work today) and pointers to `PRD.md` and `CLAUDE.md`.

## Edge cases and errors

- `hirelight` with no arguments: Typer shows the help text and exits 0. Typer's `no_args_is_help` gives exit code 2 by default; whatever we set must be checked in the test.
- A `.env.example` change must never contain a real key: values are obvious placeholders (`changeme`, `http://localhost:...`).
- Fixtures under `fixtures/` (later specs) may include a dummy `.tex`. The block hook targets only `.pdf`, `.env` and `data/`, so `.tex` fixtures are allowed.
- `.env.example` must not be caught by the `^\.env$` pattern (anchored, so it is not).

## Out of scope

- CI (D29: local only for now).
- A type checker (decided later).
- Folders for later specs (`contracts/`, `storage/`, ...). Each spec creates its own.
- Config loading, `doctor`, subcommands, component registry (F-005).
- Model setup (F-002).

## Judgment criteria

Foundation is done when every spec passes its acceptance checks (`prd/00-foundation.md` section 6). This spec adds the green baseline: tests and lint pass offline, and the hooks refuse private files.

## Acceptance checks

- [x] `uv sync` finishes with no errors.
- [x] `uv run pytest`: passes; `tests/test_cli.py` has at least these tests:
  - `test_version_prints_package_version`: `--version` exits 0 and prints `hirelight 0.1.0`.
  - `test_help_exits_zero`: `--help` exits 0.
- [x] `uv run pytest` output shows no langsmith DeprecationWarning.
- [x] `uv run pytest -m live` runs and collects no tests (the marker is registered, so pytest does not warn about an unknown marker).
- [x] `uv run ruff check .` and `uv run ruff format --check .` pass.
- [x] Manual: `uv run hirelight --version` prints `hirelight 0.1.0`; `uv run hirelight --help` shows the help text.
- [x] `uv run pre-commit run --all-files` passes.
- [x] Manual, hook guard: in a throwaway commit attempt, staging a file `data/x.txt`, a file `.env` (each with `git add -f`), or `x.pdf` makes `git commit` fail with the `block-private-files` message. The attempt is then unstaged and the files deleted.
- [x] `git status` after setup shows no `.venv/`, `.env` or cache folders.

## Open questions

None. Answers from the interview (3 Dec 2026): ruff defaults with I, B and UP and line length 100; no type checker; no CI; entry point `hirelight.cli:app`; pre-commit with ruff, basic hooks and the private-file guard; `live`/`eval` markers skipped by default; full `.env.example`; only F-001's files; email dropped from `authors`.
