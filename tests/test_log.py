"""Tests for PII-masked logging."""

import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from langchain_core.tracers.langchain import LangChainTracer
from langsmith import run_trees
from langsmith.utils import get_env_var

from rizzume.log import configure_tracing, mask_pii, setup_logging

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
    logger = logging.getLogger("rizzume.anything")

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

    assert [h.get_name() for h in logging.getLogger().handlers].count("rizzume") == 1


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
