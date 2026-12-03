"""Tests for settings loading."""

from collections.abc import Callable

import pytest
from pydantic import ValidationError

from rizzume.config import LLMSettings


def test_reads_values_from_environment(
    llm_settings: Callable[..., LLMSettings], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_MODEL_JUDGE", "judge-model")
    monkeypatch.setenv("LLM_TIMEOUT", "15")

    settings = llm_settings()

    assert settings.llm_model == "base-model"
    assert settings.llm_model_judge == "judge-model"
    assert settings.llm_timeout == 15.0
    assert settings.llm_base_url == "http://localhost:20128/v1"
    assert settings.llm_max_retries == 2
    assert settings.embeddings_model == "ollama:nomic-embed-text"


def test_missing_model_raises_validation_error(
    llm_settings: Callable[..., LLMSettings], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LLM_MODEL")

    with pytest.raises(ValidationError, match="llm_model"):
        llm_settings()


def test_api_key_hidden_in_repr(llm_settings: Callable[..., LLMSettings]) -> None:
    settings = llm_settings()
    key = settings.llm_api_key.get_secret_value()

    assert key not in repr(settings)
    assert key not in str(settings)
