"""Live check: `--upload` syncs the toy dataset and experiment to LangSmith."""

import os
from collections.abc import Callable
from pathlib import Path

import pytest
from dotenv import dotenv_values

from rizzume.evals import EvalSpec, run_eval

_ENV_FILE = Path(__file__).parents[2] / ".env"


def _langsmith_key() -> str | None:
    """A real LangSmith key from the shell or the repo's `.env`, read before tests isolate."""
    key = os.environ.get("LANGSMITH_API_KEY") or dotenv_values(_ENV_FILE).get("LANGSMITH_API_KEY")
    return key if key and key != "changeme" else None


_KEY = _langsmith_key()


@pytest.mark.live
def test_upload_toy_eval(
    toy_spec: Callable[..., EvalSpec], pinned: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if _KEY is None:
        pytest.skip("needs a real LANGSMITH_API_KEY")
    monkeypatch.setenv("LANGSMITH_API_KEY", _KEY)
    report = run_eval(toy_spec(), upload=True)
    assert report.examples == 3
    assert report.passed
