"""Shared test fixtures."""

from collections.abc import Callable

import pytest

from rizzume.config import LLMSettings

_MODEL_ENV_VARS = (
    "LLM_BASE_URL",
    "LLM_API_KEY",
    "LLM_MODEL",
    "LLM_MODEL_MAIN",
    "LLM_MODEL_CHEAP",
    "LLM_MODEL_JUDGE",
    "LLM_EVAL_MODEL",
    "LLM_TIMEOUT",
    "LLM_MAX_RETRIES",
    "EMBEDDINGS_MODEL",
    "EMBEDDINGS_DIMS",
    "OLLAMA_BASE_URL",
)


@pytest.fixture
def llm_settings(monkeypatch: pytest.MonkeyPatch) -> Callable[..., LLMSettings]:
    """Return a factory for `LLMSettings` that ignores the developer's shell and `.env`.

    Only `LLM_MODEL` and `LLM_API_KEY` are set; keyword arguments override any field.
    """
    for name in _MODEL_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_MODEL", "base-model")
    monkeypatch.setenv("LLM_API_KEY", "test-secret-key")

    def make(**overrides: object) -> LLMSettings:
        return LLMSettings(_env_file=None, **overrides)

    return make
