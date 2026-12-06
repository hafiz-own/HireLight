# Plan F-002: Model setup (`llm.py`)

Spec: `spec.md` (approved 4 Dec 2026). Shape: plain Python (D27). Branch: `spec/F-002-llm`.

## Files

| File | Change |
|---|---|
| `src/hirelight/config.py` | New: `LLMSettings` |
| `src/hirelight/llm.py` | New: roles, factories, pinning, usage tracking |
| `tests/test_config.py` | New |
| `tests/test_llm.py` | New: offline tests incl. FD-3 |
| `tests/test_llm_live.py` | New: two `@pytest.mark.live` tests |
| `tests/conftest.py` | New: `llm_settings` fixture (shared by both offline test files) |
| `.env.example` | Update model lines and optional settings |

## Code

### `config.py`

```python
class LLMSettings(BaseSettings):
    """Model settings, read from environment variables and `.env`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_base_url: str = "http://localhost:20128/v1"
    llm_api_key: SecretStr
    llm_model: str
    llm_model_main: str | None = None
    llm_model_cheap: str | None = None
    llm_model_judge: str | None = None
    llm_eval_model: str | None = None
    llm_timeout: float = 60.0
    llm_max_retries: int = 2
    embeddings_model: str = "ollama:nomic-embed-text"
    ollama_base_url: str = "http://localhost:11434"
```

Field names map to env vars case-insensitively (pydantic-settings default), so `LLM_MODEL` fills `llm_model`.

### `llm.py`

- `Role = Literal["main", "cheap", "judge"]`, `ROLES: tuple[Role, ...] = get_args(Role)`.
- `class ModelNotPinnedError(RuntimeError)`.
- `_check_role(role: str) -> None`: `ValueError("Unknown model role 'x'. Valid roles: main, cheap, judge.")`.
- `model_name_for(role, settings) -> str`: `settings.llm_eval_model or getattr(settings, f"llm_model_{role}") or settings.llm_model`.
- `get_chat_model(role="main", settings=None) -> BaseChatModel`: the only `init_chat_model` call; keyword arguments built as a dict, `temperature=0` added for `judge`; `api_key=settings.llm_api_key.get_secret_value()` at the call only.
- `get_embeddings(settings=None) -> Embeddings`: the only `init_embeddings` call; passes `base_url` only when the provider prefix is `ollama`.
- `pinned_model(settings=None) -> str`.
- `@contextmanager track_usage(component: str) -> Iterator[UsageMetadataCallbackHandler]`: `with get_usage_metadata_callback() as cb: yield cb`, then in `finally` logs one line per model: `"%s used %s: %d in, %d out, %d total"`. Uses `logger = logging.getLogger(__name__)` (`hirelight.llm`).

Verified in a scratch run (4 Dec 2026): `GenericFakeChatModel` returning an `AIMessage` with `usage_metadata` and `response_metadata={"model_name": "fake"}` is captured by `get_usage_metadata_callback` as `{"fake": {...}}`; the built `ChatOpenAI` exposes `request_timeout`, `max_retries`, `stream_usage`, and its `repr()` does not contain the key.

## Contracts touched

None.

## Tests

`tests/conftest.py`: fixture `llm_settings(monkeypatch)` clears every `LLM_*`, `EMBEDDINGS_MODEL`, `OLLAMA_BASE_URL` env var, sets `LLM_MODEL=base-model`, `LLM_API_KEY=test-secret-key`, and returns a factory `make(**overrides) -> LLMSettings(_env_file=None, **overrides)`.

`tests/test_config.py`

| Test | Proves |
|---|---|
| `test_reads_values_from_environment` | env vars fill fields; defaults for the rest |
| `test_missing_model_raises_validation_error` | no `LLM_MODEL` -> `ValidationError` naming `llm_model` |
| `test_api_key_hidden_in_repr` | key not in `repr()` or `str()` |

`tests/test_llm.py`

| Test | Proves |
|---|---|
| `test_role_uses_own_model_or_falls_back` (parametrised over roles) | override wins; otherwise `LLM_MODEL` |
| `test_eval_model_pins_every_role` | `llm_eval_model` overrides role settings |
| `test_judge_has_temperature_zero` | judge 0; main keeps default (`None`) |
| `test_chat_model_uses_settings` | base URL, `stream_usage`, timeout, retries; key not in `repr()` |
| `test_unknown_role_raises_value_error` | message lists valid roles |
| `test_pinned_model_raises_when_unset` / `test_pinned_model_returns_name` | pinning helper |
| `test_embeddings_use_ollama_settings` | `OllamaEmbeddings`, model and URL |
| `test_track_usage_logs_token_totals` | `caplog` has component, model and `5 total` after a fake model call |
| `test_model_factories_only_in_llm_py` | scans `src/**/*.py` text; only `llm.py` may contain `init_chat_model` or `init_embeddings` (FD-3) |

`tests/test_llm_live.py` (`pytestmark = pytest.mark.live`, uses the real `.env`)

| Test | Proves |
|---|---|
| `test_main_model_replies` | non-empty reply to "Reply with the word ok."; `usage_metadata["total_tokens"] > 0` |
| `test_embeddings_return_vector` | `embed_query("hello")` returns a non-empty list of floats |

## New dependencies

None (pydantic-settings, langchain, langchain-openai, langchain-ollama already installed).

## Order of work

1. `tests/conftest.py`, `tests/test_config.py`; red.
2. `config.py`; green.
3. `tests/test_llm.py`; red.
4. `llm.py`; green.
5. `tests/test_llm_live.py`; `.env.example` update.
6. Offline suite, ruff, pre-commit; then the live tests (needs your `.env`: `cp .env.example .env` works as is with your local OmniRoute).
7. Commit: `feat(foundation): llm.py with model roles, pinning, embeddings and usage logging`, plus docs commit.

## Risks

- The FD-3 test is a text scan, so a comment mentioning `init_chat_model` in another file would fail it. That is intended: the rule is "nowhere else".
- `.env` is read relative to the working directory; commands run from the repo root (as all our commands are). F-005 may anchor it if that changes.
