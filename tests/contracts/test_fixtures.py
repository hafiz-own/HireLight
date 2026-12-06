"""Every fixture in `fixtures/contracts/` validates against its contract (FD-1)."""

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from hirelight.approvals import payload_hash
from hirelight.contracts import CONTRACTS, ApprovalRequest, Profile

Loader = Callable[[str], dict[str, Any]]


def test_every_contract_has_a_fixture(fixture_dir: Path) -> None:
    missing = [name for name in CONTRACTS if not (fixture_dir / f"{name}.json").exists()]

    assert missing == []


def test_every_fixture_has_a_contract(fixture_dir: Path) -> None:
    orphans = [path.name for path in fixture_dir.glob("*.json") if path.stem not in CONTRACTS]

    assert orphans == []


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_fixture_validates(name: str, load_fixture: Loader) -> None:
    CONTRACTS[name].model_validate(load_fixture(name))


def test_profile_facts_all_confirmed_with_cv_evidence(load_fixture: Loader) -> None:
    """D32: the profile fixture is bitbyte's CV, every fact confirmed and traceable to a line."""
    profile = Profile.model_validate(load_fixture("profile"))

    for fact in profile.facts:
        assert fact.status == "confirmed", fact.id
        evidence = fact.evidence[0]
        assert evidence.source_type == "cv", fact.id
        assert re.fullmatch(r"line \d+", evidence.location or ""), fact.id
        assert evidence.quote, fact.id


def test_approval_fixture_hash_matches_payload(
    load_fixture: Loader, fixture_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fixture is a real request: its hash covers bitbyte's committed CV PDF (D37)."""
    monkeypatch.chdir(fixture_dir.parents[1])  # the attachment path is relative to the repo
    request = ApprovalRequest.model_validate(load_fixture("approval_request"))

    assert payload_hash(request.payload) == request.payload_hash
