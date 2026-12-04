"""Offline tests for `rizzume.llm`. No network: building a model makes no request."""

import logging
from collections.abc import Callable
from pathlib import Path

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_ollama import OllamaEmbeddings

from rizzume import llm
from rizzume.config import LLMSettings

SRC_DIR = Path(llm.__file__).parent


@pytest.mark.parametrize("role", llm.ROLES)
def test_role_uses_own_model_or_falls_back(
    llm_settings: Callable[..., LLMSettings], role: str
) -> None:
    assert llm.model_name_for(role, llm_settings()) == "base-model"

    settings = llm_settings(**{f"llm_model_{role}": f"{role}-model"})
    assert llm.model_name_for(role, settings) == f"{role}-model"


def test_eval_model_pins_every_role(llm_settings: Callable[..., LLMSettings]) -> None:
    settings = llm_settings(llm_model_judge="judge-model", llm_eval_model="pinned-model")

    assert {llm.model_name_for(role, settings) for role in llm.ROLES} == {"pinned-model"}


def test_judge_has_temperature_zero(llm_settings: Callable[..., LLMSettings]) -> None:
    settings = llm_settings()

    assert llm.get_chat_model("judge", settings).temperature == 0
    assert llm.get_chat_model("main", settings).temperature is None


def test_chat_model_uses_settings(llm_settings: Callable[..., LLMSettings]) -> None:
    settings = llm_settings(
        llm_base_url="http://omniroute.test/v1", llm_timeout=12.5, llm_max_retries=4
    )

    model = llm.get_chat_model("main", settings)

    assert model.model_name == "base-model"
    assert model.openai_api_base == "http://omniroute.test/v1"
    assert model.stream_usage is True
    assert model.request_timeout == 12.5
    assert model.max_retries == 4
    assert settings.llm_api_key.get_secret_value() not in repr(model)


def test_unknown_role_raises_value_error(llm_settings: Callable[..., LLMSettings]) -> None:
    with pytest.raises(ValueError, match="main, cheap, judge, vision"):
        llm.get_chat_model("boss", llm_settings())


def test_pinned_model_raises_when_unset(llm_settings: Callable[..., LLMSettings]) -> None:
    with pytest.raises(llm.ModelNotPinnedError, match="LLM_EVAL_MODEL"):
        llm.pinned_model(llm_settings())


def test_pinned_model_returns_name(llm_settings: Callable[..., LLMSettings]) -> None:
    assert llm.pinned_model(llm_settings(llm_eval_model="pinned-model")) == "pinned-model"


def test_embeddings_use_ollama_settings(llm_settings: Callable[..., LLMSettings]) -> None:
    settings = llm_settings(ollama_base_url="http://ollama.test:11434")

    embeddings = llm.get_embeddings(settings)

    assert isinstance(embeddings, OllamaEmbeddings)
    assert embeddings.model == "nomic-embed-text"
    assert embeddings.base_url == "http://ollama.test:11434"


def test_track_usage_logs_token_totals(caplog: pytest.LogCaptureFixture) -> None:
    reply = AIMessage(
        "hi",
        usage_metadata={"input_tokens": 3, "output_tokens": 2, "total_tokens": 5},
        response_metadata={"model_name": "fake-model"},
    )
    model = GenericFakeChatModel(messages=iter([reply]))

    with caplog.at_level(logging.INFO, logger="rizzume.llm"):
        with llm.track_usage("test-component") as usage:
            model.invoke("hello")

    assert usage.usage_metadata["fake-model"]["total_tokens"] == 5
    assert "test-component" in caplog.text
    assert "fake-model" in caplog.text
    assert "5 total" in caplog.text


def test_model_factories_only_in_llm_py() -> None:
    """FD-3: models are created only in `llm.py`."""
    offenders = [
        path.relative_to(SRC_DIR)
        for path in SRC_DIR.rglob("*.py")
        if path.name != "llm.py"
        and any(name in path.read_text() for name in ("init_chat_model", "init_embeddings"))
    ]

    assert offenders == []


def test_vision_falls_back_to_main_then_shared_model(
    llm_settings: Callable[..., LLMSettings],
) -> None:
    """D48: vision uses its own model, else the main model, else `LLM_MODEL`; a pin wins."""
    assert llm.model_name_for("vision", llm_settings()) == "base-model"
    assert llm.model_name_for("vision", llm_settings(llm_model_main="main-model")) == "main-model"
    own = llm_settings(llm_model_main="main-model", llm_model_vision="vision-model")
    assert llm.model_name_for("vision", own) == "vision-model"
    pinned = llm_settings(llm_model_vision="vision-model", llm_eval_model="pinned-model")
    assert llm.model_name_for("vision", pinned) == "pinned-model"


def test_main_never_falls_back_to_vision(llm_settings: Callable[..., LLMSettings]) -> None:
    settings = llm_settings(llm_model_vision="vision-model")

    assert llm.model_name_for("main", settings) == "base-model"
    assert llm.get_chat_model("vision", settings).model_name == "vision-model"
