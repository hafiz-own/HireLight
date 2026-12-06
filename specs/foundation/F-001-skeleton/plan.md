# Plan F-001: Repo skeleton

Spec: `spec.md` (approved 3 Dec 2026). Shape: plain Python (D27). Branch: `spec/F-001-skeleton`.

## Files

| File | Change |
|---|---|
| `pyproject.toml` | Edit: description, authors without email, script `hirelight.cli:app`, `[tool.ruff]`, `[tool.ruff.lint]`, `[tool.pytest.ini_options]` |
| `src/hirelight/__init__.py` | Edit: remove the generated `main()`; keep a one-line module docstring |
| `src/hirelight/cli.py` | New: Typer app with `--version` |
| `tests/test_cli.py` | New: two CLI tests |
| `.gitignore` | New |
| `.env.example` | New |
| `.pre-commit-config.yaml` | New |
| `README.md` | Replace the empty file `uv init` made |

No `tests/__init__.py` or `conftest.py`: pytest's default rootdir discovery is enough until a spec needs shared fixtures.

## Code

`src/hirelight/cli.py`:

- `app = typer.Typer(no_args_is_help=True, help="HireLight: personal AI job-hunting copilot.")`
- `_print_version(value: bool) -> None`: eager option callback; prints `hirelight {version("hirelight")}` and raises `typer.Exit()`.
- `@app.callback() def main(version: Annotated[bool, typer.Option("--version", callback=_print_version, is_eager=True, help=...)] = False) -> None`, with a docstring. The callback is the place F-005 later hangs subcommands under.

Checked in a scratch run against the installed Typer 0.29.3: `--help` exits 0, `--version` exits 0 and prints, no arguments shows help and exits 2 (Click's usage-error convention). The spec allows this; the README and tests do not claim exit 0 for the no-argument case.

## pyproject sections

```toml
[tool.ruff]
line-length = 100
target-version = "py314"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-m 'not live and not eval'"
markers = [
    "live: calls real services (run with -m live)",
    "eval: runs a component eval (run with -m eval)",
]
filterwarnings = [
    # langsmith's own code; remove once langsmith stops calling the deprecated function
    "ignore:'asyncio.iscoroutinefunction' is deprecated:DeprecationWarning:langsmith.*",
]
```

Note on `-m live`: passing `-m` on the command line overrides the `-m` in `addopts` (the last one wins), so `uv run pytest -m live` selects live tests. This is verified in the acceptance step.

## Pre-commit

- `repo: local` hooks:
  - `ruff-check`: `entry: uv run ruff check --fix`, `language: system`, `types: [python]`
  - `ruff-format`: `entry: uv run ruff format`, `language: system`, `types: [python]`
  - `block-private-files`: `language: fail`, `files: '(^\.env$|^data/|\.pdf$)'`, with entry text explaining the file is private and must not be committed.
- `repo: https://github.com/pre-commit/pre-commit-hooks` with `trailing-whitespace`, `end-of-file-fixer`, `check-yaml`, `check-toml`, `check-added-large-files`. `rev` is set with `uv run pre-commit autoupdate` (fetches the latest tag from GitHub; one network call, at setup only).

## Contracts touched

None.

## Tests

| Test | Proves |
|---|---|
| `tests/test_cli.py::test_version_prints_package_version` | `--version` exits 0 and output equals `hirelight {importlib.metadata.version("hirelight")}` (not a hard-coded `0.1.0`, so a version bump does not break it) |
| `tests/test_cli.py::test_help_exits_zero` | `--help` exits 0 and mentions `--version` |

The private-file guard, markers and warning filter are checked by the acceptance commands, not by unit tests (they are config, not code).

## New dependencies

None. Everything used is already in `pyproject.toml` (Typer, pytest, ruff, pre-commit). `pre-commit-hooks` is fetched by pre-commit into its own cache, not a project dependency.

## Order of work

1. `.gitignore`, then `git status` to confirm caches and `.venv` are hidden.
2. `pyproject.toml` edits, `uv sync` (reinstalls the package with the new script).
3. Tests first (`tests/test_cli.py`), see them fail.
4. `cli.py` and `__init__.py`; tests pass.
5. `.env.example`, `README.md`.
6. `.pre-commit-config.yaml`, `uv run pre-commit autoupdate`, `uv run pre-commit install`, `uv run pre-commit run --all-files`.
7. Run every acceptance check, including the manual hook-guard test, and show the output.
8. Commit series on the branch: `chore(foundation): repo skeleton with CLI, lint, tests and hooks`, plus the decision and spec docs.

## Risks

- `end-of-file-fixer` and `trailing-whitespace` will rewrite existing docs (PRDs, research notes) on the first `--all-files` run. That is whitespace only; I will show the diff stat and commit it separately as `style: normalise whitespace` so the skeleton commit stays readable.
