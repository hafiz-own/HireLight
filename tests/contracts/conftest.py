"""Shared helpers for contract tests."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "contracts"


@pytest.fixture
def fixture_dir() -> Path:
    """The folder holding one sample instance per contract."""
    return FIXTURE_DIR


@pytest.fixture
def load_fixture() -> Callable[[str], dict[str, Any]]:
    """Return a loader: `load_fixture("profile")` reads `fixtures/contracts/profile.json`."""

    def load(name: str) -> dict[str, Any]:
        return json.loads((FIXTURE_DIR / f"{name}.json").read_text())

    return load
