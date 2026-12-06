# Spec F-009: LangSmith settings from `.env`

| | |
|---|---|
| Status | Approved (4 Dec 2026) |
| Component | foundation (`prd/00-foundation.md`) |
| Spec ID | F-009 |
| PRD refs | CLAUDE.md sections 6 ("LangSmith tracing through env vars only", "never hard-code or print keys") and 7 rule 7 (privacy); Foundation section 2 (config, eval harness) |
| Contracts touched | None |
| Decisions | D40 (found after F-008), D41 (this interview); research in `research/notes/2026-12-04_langsmith_evals.md` (section "LangSmith settings from .env") |

## Goal

`.env.example` lists `LANGSMITH_TRACING`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT`, but today they do nothing: langsmith reads only real environment variables, and HireLight never exports `.env`. Whatever the shell exports wins instead, and in this setup the shell's LangSmith variables belong to other tooling.

After F-009, HireLight's LangSmith config comes **only** from `.env`. Tracing (with PII masking), `eval --upload` and `doctor` all use it. The shell's LangSmith variables never reach HireLight's process.

## User stories

- As the user, I set `LANGSMITH_TRACING=true` and a key in `.env`, and HireLight traces to my `hirelight` project, masked.
- As the user, I leave `.env` as in `.env.example` (`changeme`), and nothing is sent anywhere, even though my shell has LangSmith variables for other tools.
- As the user, `hirelight doctor` tells me whether LangSmith is off, working, or misconfigured.
- As a component author, I call nothing new: the CLI and `run_eval` apply the settings.

## Behaviour

### `LangSmithSettings` (`src/hirelight/config.py`)

Fields, read from `.env` only (no shell variables, see below):

| Field | Env var | Default |
|---|---|---|
| `langsmith_tracing: bool` | `LANGSMITH_TRACING` | `False` |
| `langsmith_api_key: SecretStr \| None` | `LANGSMITH_API_KEY` | `None` |
| `langsmith_project: str` | `LANGSMITH_PROJECT` | `"hirelight"` |
| `langsmith_endpoint: str` | `LANGSMITH_ENDPOINT` | `"https://api.smith.langchain.com"` |

- `.env` is the only source. `settings_customise_sources` returns the init and dotenv sources, so shell variables are ignored (D41). Keyword arguments still work, for tests.
- `api_key` property: the key, or `None` if it is missing, blank or `changeme`.
- An invalid value, such as `LANGSMITH_TRACING=maybe`, raises `ConfigError` with one line, the same way `hirelight.toml` errors are reported.

### Applying them (`log.apply_langsmith_settings(settings=None) -> bool`)

1. Removes every `LANGSMITH_*` and `LANGCHAIN_*` variable from `os.environ`. This changes only HireLight's own process; the shell and other tools are untouched. langsmith reads both prefixes.
2. If tracing is on and `api_key` is `None`, it logs one warning, `"LANGSMITH_TRACING is on but LANGSMITH_API_KEY is not set; tracing is off"`, and leaves tracing off.
3. Otherwise it sets `LANGSMITH_TRACING` (`"true"` or `"false"`), `LANGSMITH_PROJECT` and `LANGSMITH_ENDPOINT`, plus `LANGSMITH_API_KEY` when there is a key (even with tracing off, so `eval --upload` can use it).
4. Clears langsmith's cached environment reads (`get_env_var`, `get_tracer_project`) and the global client, so the new values take effect.
5. Calls `configure_tracing()`, which sets the masking client when tracing is on.
6. Returns whether tracing is on.

- It is called from the CLI root callback, in place of the bare `configure_tracing()` there now, and at the start of `run_eval`.
- It is safe to call more than once.
- The key is never logged or printed.

### `eval --upload`

- `run_eval(upload=True)` checks the key through `LangSmithSettings().api_key`, after applying the settings.
- Without a key it still raises `EvalError("--upload needs LANGSMITH_API_KEY in .env")`, now naming `.env`.

### `doctor` (`check_langsmith`)

An eighth check, after Ollama:

| Situation | Status | Detail / fix |
|---|---|---|
| Tracing off, no key | ok | `off` |
| Tracing off, key set | ok | `off (key set; used by eval --upload)` (no request) |
| Tracing on, no or placeholder key | warn | `tracing on but no API key` / `set LANGSMITH_API_KEY in .env` |
| Tracing on, `GET {endpoint}/settings` with `x-api-key` gives 200 | ok | `tracing to project <project>` |
| 401 or 403 | fail | `API key rejected` / `fix LANGSMITH_API_KEY in .env` |
| Other status or no answer | warn | `unreachable at <endpoint> (...)` / `check LANGSMITH_ENDPOINT or your network` |
| Invalid `.env` value | fail | the `ConfigError` line |

Only the tracing-on case makes a request. It uses the existing `_get` helper, so tests stub it with saved responses.

### Docs

- `.env.example`: the LangSmith block gains `# LANGSMITH_ENDPOINT=https://api.smith.langchain.com`, with a comment that HireLight reads these only from `.env`.
- The tests' autouse `no_langsmith` fixture stays: tests never read `.env` for LangSmith, because they run from an isolated working folder or pass settings directly.

## Edge cases

- **No `.env` at all:** defaults apply, tracing is off, and nothing is sent.
- **Shell has `LANGSMITH_TRACING=true` and a key, `.env` has nothing:** the shell values are cleared in HireLight's process, tracing is off, and nothing is sent. This is the D40 case.
- **Legacy `LANGCHAIN_TRACING_V2` / `LANGCHAIN_API_KEY` in the shell:** also cleared.
- **Child processes that HireLight starts** (TeX, the editor) inherit the cleaned environment. That's harmless.
- **Masking still applies:** traces go through `masking_client()` (F-008).

## Out of scope

- LangSmith workspace ids, sampling rates and `hide_inputs`/`hide_outputs` options (add when needed).
- Reading other providers' keys this way (they already go through `LLMSettings`).
- Changing how `LLMSettings` and `StorageSettings` read the shell. They keep the standard order, where the shell overrides `.env`; only LangSmith is `.env`-only (D41).

## Acceptance checks

- [ ] `uv run pytest tests/test_config.py -k langsmith`, covering:
  - defaults with no `.env`;
  - values read from a temp `.env`;
  - shell variables ignored;
  - `changeme` and blank give `api_key is None`;
  - an invalid boolean raises `ConfigError`.
- [ ] `uv run pytest tests/test_log.py -k langsmith`, covering:
  - shell `LANGSMITH_*` and `LANGCHAIN_*` variables are cleared;
  - `.env` values are exported and `tracing_is_enabled()` follows them;
  - tracing on with no key gives one warning and tracing off, and the key never appears in the log output;
  - with tracing on and a key, the masking client is the global client;
  - calling it twice is fine.
- [ ] `uv run pytest tests/evals/test_harness.py -k upload`: upload without a `.env` key raises `EvalError` naming `.env`, even when the shell has a key.
- [ ] `uv run pytest tests/test_doctor.py -k langsmith`: each row of the doctor table, with `_get` stubbed; no network.
- [ ] `uv run hirelight doctor` (real run, this repo, placeholder key in `.env`) shows `LangSmith ... off`, even though the shell has `LANGSMITH_TRACING=true`.
- [ ] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files` pass.

## Open questions

None. Interview answers (4 Dec 2026): all defaults (D41).
