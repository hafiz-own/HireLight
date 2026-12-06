"""Tests for PII-masked logging."""

import json
import logging
import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from langchain_core.tracers.langchain import LangChainTracer
from langsmith import run_trees
from langsmith.utils import get_env_var, tracing_is_enabled

from hirelight.config import ConfigError, LangSmithSettings
from hirelight.log import apply_langsmith_settings, configure_tracing, mask_pii, setup_logging

PROFILE_FIXTURE = Path(__file__).parent.parent / "fixtures" / "contracts" / "profile.json"


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("mail ali.khan+jobs@example.com now", "mail <email> now"),
        ("call +92 300 1234567", "call <phone>"),
        ("call +923001234567", "call <phone>"),
        ("call 92-300-1234567", "call <phone>"),
        ("call 0300-1234567", "call <phone>"),
        ("call 03001234567", "call <phone>"),
        ("call 0300-123-4567", "call <phone>"),
        ("call +92 300 123 4567", "call <phone>"),
        ("cnic 12345-1234567-1", "cnic <cnic>"),
        ("cnic 1234512345671", "cnic <cnic>"),
    ],
)
def test_mask_pii(text: str, masked: str) -> None:
    assert mask_pii(text) == masked


def test_leaves_years_and_versions() -> None:
    text = "Python 3.14 in 2026, job 42, salary 150000"

    assert mask_pii(text) == text


def test_masks_message_args_and_exception(capsys: pytest.CaptureFixture[str]) -> None:
    setup_logging()
    logger = logging.getLogger("hirelight.anything")

    logger.info("contact %s or %s", "ali@example.com", "+92 300 1234567")
    try:
        raise ValueError("bad cnic 12345-1234567-1")
    except ValueError:
        logger.exception("failed for 0300-1234567")

    err = capsys.readouterr().err
    assert "contact <email> or <phone>" in err
    assert "failed for <phone>" in err
    assert "bad cnic <cnic>" in err
    for secret in ("ali@example.com", "300 1234567", "0300-1234567", "12345-1234567-1"):
        assert secret not in err


def test_setup_logging_is_idempotent() -> None:
    setup_logging()
    setup_logging()

    assert [h.get_name() for h in logging.getLogger().handlers].count("hirelight") == 1


def test_masks_fixture_contact() -> None:
    # bitbyte's real phone and email (D32) must never survive masking.
    contact = json.loads(PROFILE_FIXTURE.read_text())["contact"]

    for value in (contact["phone"], contact["email"]):
        assert value not in mask_pii(f"contact: {value}")


@pytest.fixture
def no_trace_client() -> Iterator[None]:
    """Clear the global LangSmith client and langsmith's cached env reads around a test."""
    run_trees.configure(client=None)
    get_env_var.cache_clear()
    yield
    run_trees.configure(client=None)
    get_env_var.cache_clear()


def test_tracing_masks_pii(monkeypatch: pytest.MonkeyPatch, no_trace_client: None) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "test")
    configure_tracing()
    client = LangChainTracer().client
    assert client is run_trees.get_cached_client()
    masked = client._anonymizer({"a": {"b": "mail x@y.com or 0300-1234567"}})
    assert masked == {"a": {"b": "mail <email> or <phone>"}}


def test_tracing_off_configures_nothing(
    monkeypatch: pytest.MonkeyPatch, no_trace_client: None
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    configure_tracing()
    assert run_trees._CLIENT is None


def test_apply_langsmith_clears_shell(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("LANGSMITH_API_KEY", "LANGCHAIN_TRACING_V2", "LANGSMITH_AGENT_ID"):
        monkeypatch.setenv(name, "from-shell")
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    assert apply_langsmith_settings() is False
    assert "LANGSMITH_API_KEY" not in os.environ
    assert "LANGCHAIN_TRACING_V2" not in os.environ
    assert "LANGSMITH_AGENT_ID" not in os.environ
    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert not tracing_is_enabled()


def test_apply_langsmith_exports_dotenv(isolated: Path) -> None:
    (isolated / ".env").write_text("LANGSMITH_TRACING=true\nLANGSMITH_API_KEY=ls-key\n")
    assert apply_langsmith_settings() is True
    assert os.environ["LANGSMITH_API_KEY"] == "ls-key"
    assert os.environ["LANGSMITH_PROJECT"] == "hirelight"
    assert tracing_is_enabled()
    assert run_trees.get_cached_client()._anonymizer is not None


def test_apply_langsmith_no_key_warns_once(
    isolated: Path, caplog: pytest.LogCaptureFixture
) -> None:
    settings = LangSmithSettings(langsmith_tracing=True, langsmith_api_key="changeme")
    with caplog.at_level(logging.WARNING):
        assert apply_langsmith_settings(settings) is False
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "LANGSMITH_API_KEY is not set" in warnings[0].getMessage()
    assert "changeme" not in caplog.text
    assert "LANGSMITH_API_KEY" not in os.environ


def test_apply_langsmith_key_without_tracing(isolated: Path) -> None:
    apply_langsmith_settings(LangSmithSettings(langsmith_api_key="ls-key"))
    assert os.environ["LANGSMITH_API_KEY"] == "ls-key"
    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert run_trees._CLIENT is None


def test_apply_langsmith_twice(isolated: Path) -> None:
    settings = LangSmithSettings(langsmith_tracing=True, langsmith_api_key="ls-key")
    assert apply_langsmith_settings(settings) is True
    assert apply_langsmith_settings(settings) is True
    assert tracing_is_enabled()


def test_apply_langsmith_clears_shell_even_on_bad_dotenv(
    isolated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LANGSMITH_API_KEY", "from-shell")
    (isolated / ".env").write_text("LANGSMITH_TRACING=maybe\n")
    with pytest.raises(ConfigError):
        apply_langsmith_settings()
    assert "LANGSMITH_API_KEY" not in os.environ
