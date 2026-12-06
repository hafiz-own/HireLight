# Plan F-009: LangSmith settings from `.env`

## Context

Spec `specs/foundation/F-009-langsmith-env/spec.md` (approved by "plan it", 4 Dec 2026; D40, D41). The `LANGSMITH_*` lines in `.env` do nothing today, because langsmith reads only `os.environ` and nothing exports `.env`. Meanwhile the shell's LangSmith variables (other tooling) leak into HireLight.

After F-009, HireLight's LangSmith config comes only from `.env`. It is applied at startup, and `doctor` reports on it. Shape: plain Python. Branch: `spec/F-009-langsmith-env` (already created off `main`).

First step after approval: copy this plan to `specs/foundation/F-009-langsmith-env/plan.md`, mark the spec Approved, and write `tasks.md`.

## Verified before planning

- **pydantic-settings ignores the shell when told to.** With `settings_customise_sources` returning `(init_settings, dotenv_settings)`, a temp `.env` (`LANGSMITH_TRACING=true`, a key) is read and a shell `LANGSMITH_PROJECT=shellproj` is ignored (scratch run).
- **langsmith reads the environment through cached functions.** `get_env_var` tries `LANGSMITH_` then `LANGCHAIN_` and is `lru_cache`d; `get_tracer_project` is cached too. Both must be cleared after the environment changes (research note).
- **Doctor tests stub `doctor.urlopen` and route by URL** (`tests/test_doctor.py` `services` fixture). Three tests assert exactly 7 lines; those become 8.

## Files

| File | Change |
|---|---|
| `src/hirelight/config.py` | `LangSmithSettings`, plus a shared `_validation_reason()` helper reused by `AppSettings.load` |
| `src/hirelight/log.py` | `apply_langsmith_settings()` |
| `src/hirelight/cli.py` | The callback calls `apply_langsmith_settings()` instead of `configure_tracing()`; a `ConfigError` there is logged and tracing stays off, so `doctor` still runs |
| `src/hirelight/evals/harness.py` | `run_eval` applies the settings; the upload key check uses `LangSmithSettings` |
| `src/hirelight/doctor.py` | `check_langsmith()`, added to `run_checks` after Ollama |
| `.env.example` | LangSmith block comment plus `# LANGSMITH_ENDPOINT=...` |
| `tests/test_config.py`, `tests/test_log.py`, `tests/test_doctor.py`, `tests/evals/test_harness.py` | New tests; doctor line count goes from 7 to 8; the `services` fixture routes `/settings` |
| `tests/conftest.py` | The `no_langsmith` fixture also clears `get_tracer_project`'s cache |

## Code

### `config.py`

```python
PLACEHOLDER_KEYS = frozenset({"", "changeme"})


class LangSmithSettings(BaseSettings):
    """LangSmith tracing settings, read only from `.env` (D41): the shell's are ignored."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "hirelight"
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        # Shell LANGSMITH_* belong to other tools; HireLight must never send with them.
        return (init_settings, dotenv_settings)

    @property
    def api_key(self) -> str | None:
        """The key, or `None` when missing, blank or the `.env.example` placeholder."""
        ...

    @classmethod
    def load(cls) -> LangSmithSettings:
        """Read `.env`; an invalid value raises `ConfigError` with one line."""
```

The `ValidationError`-to-one-line formatting in `AppSettings.load` moves into `_validation_reason(error)`, so both loaders share it.

### `log.apply_langsmith_settings(settings: LangSmithSettings | None = None) -> bool`

1. For every name in `os.environ` starting with `LANGSMITH_` or `LANGCHAIN_`: `del os.environ[name]`.
2. `settings = settings or LangSmithSettings.load()`; `tracing = settings.langsmith_tracing and settings.api_key is not None`. If tracing was asked for but there is no key, log the one warning from the spec (it never contains the key).
3. Sets `LANGSMITH_TRACING`, `LANGSMITH_PROJECT` and `LANGSMITH_ENDPOINT`, plus `LANGSMITH_API_KEY` when there is a key.
4. `get_env_var.cache_clear()`, `get_tracer_project.cache_clear()`, `run_trees.configure(client=None)`.
5. `configure_tracing()`; returns `tracing`.

`config.py` doesn't import `log.py`, so there is no import cycle: `log.py` imports `config`.

### `cli.py` callback

```python
setup_logging()
try:
    apply_langsmith_settings()
except ConfigError as error:
    logger.warning("LangSmith tracing off: %s", error)  # doctor shows the details
```

On `ConfigError`, clearing the inherited variables must still happen before re-raising, so step 1 runs before `load()`. The callback then just logs the warning.

### `harness.run_eval`

- Replace `configure_tracing()` with `settings = LangSmithSettings.load(); apply_langsmith_settings(settings)`.
- The upload check becomes `if upload and settings.api_key is None: raise EvalError("--upload needs LANGSMITH_API_KEY in .env")`.
- The pinning check stays first.
- `ConfigError` from a bad `.env` propagates. `add_eval_command` adds `ConfigError` to the exceptions it prints in one line.

### `doctor.check_langsmith() -> CheckResult`

The rows from the spec table:

- `LangSmithSettings.load()`; a `ConfigError` gives fail.
- With tracing off, no request.
- With tracing on and a key: `_get(f"{endpoint.rstrip('/')}/settings", {"x-api-key": key})`. 200 gives ok (`tracing to project <p>`), 401 or 403 gives fail, any other status or `_Unreachable` gives warn.
- The key never appears in the detail text.

`run_checks` appends it after `_ollama_check`, and its docstring now says "eight checks".

## Contracts touched

None.

## Tests

`tests/test_config.py` (using `isolated`, which chdirs to an empty tmp folder, so the `.env` is a temp file):

- `test_langsmith_defaults`;
- `test_langsmith_reads_dotenv`;
- `test_langsmith_ignores_shell` (shell sets all four, `.env` sets nothing, so defaults);
- `test_langsmith_placeholder_key` (parametrized `changeme`, blank, missing: `api_key is None`);
- `test_langsmith_invalid_value` (`ConfigError`, one line, names `langsmith_tracing`).

`tests/test_log.py`:

- `test_apply_langsmith_clears_shell`: `LANGSMITH_API_KEY`, `LANGCHAIN_TRACING_V2` and `LANGSMITH_AGENT_ID` from the shell are gone afterwards, and tracing is off.
- `test_apply_langsmith_exports_dotenv`: tracing on with a key gives `os.environ` values set, `tracing_is_enabled()` true, and `get_cached_client()._anonymizer` set.
- `test_apply_langsmith_no_key_warns_once`: `caplog` shows one warning, tracing is off, and the key doesn't appear.
- `test_apply_langsmith_key_without_tracing`: the key is exported and `LANGSMITH_TRACING=false`.
- `test_apply_langsmith_twice`.

`tests/evals/test_harness.py`:

- `test_upload_needs_key` becomes "shell has `LANGSMITH_API_KEY`, `.env` has none: `EvalError` naming `.env`".
- `test_upload_masks_examples...` writes the key to the temp `.env` instead of the shell.

`tests/test_doctor.py`:

- The `services` fixture gains `"langsmith"` (default `None` meaning not contacted), and `fake_urlopen` routes URLs ending in `/settings` to it.
- The three 7-line assertions become 8, with `"LangSmith"` added to the names list.
- `test_langsmith_rows` is parametrized over the 7 spec rows. Each writes a temp `.env` and sets `state["langsmith"]`, then checks the status, the detail substring, that the key is never printed, and that no request is made when tracing is off.

`tests/conftest.py` `no_langsmith`: also `get_tracer_project.cache_clear()`.

## New dependencies

None.

## Order of work

1. Plan copy, spec Approved, `tasks.md`.
2. `LangSmithSettings` and its config tests.
3. `apply_langsmith_settings` and its log tests; CLI callback.
4. Harness changes and tests.
5. `check_langsmith`, doctor tests and the line counts; `.env.example`.
6. Real run: `uv run hirelight doctor` in this repo shows `LangSmith: off`, even with the shell's `LANGSMITH_TRACING=true`. Also `uv run hirelight --help` prints no 401 noise.
7. Full suite, ruff, format, pre-commit.
8. Commits:
   - `docs(foundation): F-009 spec, plan and tasks; D41`;
   - `feat(foundation): read LangSmith settings only from .env; doctor LangSmith check`.
9. Fast-forward `main`.

## Verification

- `uv run pytest tests/test_config.py tests/test_log.py tests/test_doctor.py tests/evals -k "langsmith or upload" -v`
- `uv run hirelight doctor` (real run)
- `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run pre-commit run --all-files`

## Risks

- **Every child process inherits the cleaned environment:** if a future component runs another LangSmith-aware tool as a subprocess, it won't see your shell's LangSmith setup. That's intended (D41).
- **The key check is unverified live:** there is no real key in `.env`, and the shell key is off-limits (D40). It is covered by stubbed responses.
