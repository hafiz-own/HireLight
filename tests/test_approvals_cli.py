"""Tests for `hirelight approvals list` and `hirelight approvals review`."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hirelight import approvals, cli
from hirelight.approvals import ApprovalStore
from hirelight.cli import build_app
from hirelight.contracts import ApprovalDecision, ApprovalRequest
from hirelight.storage import connect

runner = CliRunner()
EMAIL = {"to": "hr@example.com", "subject": "Application", "body": "Hello"}


@pytest.fixture
def store(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> ApprovalStore:
    """The approvals table the CLI reads, in a temporary data folder, with a fake terminal."""
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(isolated / "data"))
    monkeypatch.setattr(cli, "_is_interactive", lambda: True)
    return ApprovalStore(connect(isolated / "data" / "hirelight.db"))


@pytest.fixture
def file_request(store: ApprovalStore) -> Callable[[], ApprovalRequest]:
    """Return a function that files one pending email request."""

    def make() -> ApprovalRequest:
        return store.create(
            component="apply",
            action="send_email",
            target="hr@example.com",
            summary="Application email",
            preview="To: hr@example.com\n\nHello",
            payload=EMAIL,
        )

    return make


def _review(*args: str, input: str) -> object:
    return runner.invoke(build_app(), ["approvals", "review", *args], input=input)


def test_list_pending_and_all(store: ApprovalStore, file_request) -> None:
    pending, decided = file_request(), file_request()
    store.decide(decided.id, ApprovalDecision(type="reject"))

    pending_out = runner.invoke(build_app(), ["approvals", "list"]).output
    all_out = runner.invoke(build_app(), ["approvals", "list", "--all"]).output

    assert pending.id in pending_out and decided.id not in pending_out
    assert pending.id in all_out and decided.id in all_out
    assert "rejected" in all_out


def test_review_approve(store: ApprovalStore, file_request) -> None:
    request = file_request()

    result = _review(input="a\n")

    assert result.exit_code == 0
    assert "To: hr@example.com" in result.output
    assert f"{request.id} approved" in result.output
    assert store.get(request.id).status == "approved"


def test_review_reject_with_reason(store: ApprovalStore, file_request) -> None:
    request = file_request()

    _review(request.id, input="r\nWrong city\n")

    stored = store.get(request.id)
    assert stored.status == "rejected"
    assert stored.message == "Wrong city"


def test_review_reject_without_reason(store: ApprovalStore, file_request) -> None:
    request = file_request()

    _review(request.id, input="r\n\n")

    assert store.get(request.id).message is None


def test_review_skip_leaves_pending(store: ApprovalStore, file_request) -> None:
    request = file_request()

    result = _review(input="s\n")

    assert "skipped" in result.output
    assert store.get(request.id).status == "pending"


def test_review_edit_saves_edit(
    store: ApprovalStore, file_request, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = file_request()
    edited = {**EMAIL, "subject": "Application (Lahore)"}
    monkeypatch.setattr(approvals, "edit_text", lambda text: json.dumps(edited))

    result = _review(input="e\ny\n")

    stored = store.get(request.id)
    assert f"{request.id} approved (edited)" in result.output
    assert stored.payload == edited


@pytest.mark.parametrize("editor_output", ["{not json", "[1, 2]", None, json.dumps(EMAIL)])
def test_review_edit_without_change_returns_to_menu(
    editor_output: str | None,
    store: ApprovalStore,
    file_request,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = file_request()
    monkeypatch.setattr(approvals, "edit_text", lambda text: editor_output)

    result = _review(input="e\ns\n")

    assert "nothing changed" in result.output
    assert store.get(request.id).status == "pending"


def test_review_edit_declined_returns_to_menu(
    store: ApprovalStore, file_request, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = file_request()
    monkeypatch.setattr(approvals, "edit_text", lambda text: json.dumps({**EMAIL, "body": "x"}))

    _review(input="e\nn\ns\n")

    assert store.get(request.id).status == "pending"


def test_review_needs_terminal(
    store: ApprovalStore, file_request, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = file_request()
    monkeypatch.setattr(cli, "_is_interactive", lambda: False)

    result = _review(input="a\n")

    assert result.exit_code == 1
    assert "Not a terminal" in result.output
    assert store.get(request.id).status == "pending"


def test_review_unknown_id(store: ApprovalStore) -> None:
    result = _review("apr_missing0", input="a\n")

    assert result.exit_code == 1
    assert "unknown, not pending" in result.output


def test_review_empty_queue(store: ApprovalStore) -> None:
    result = _review(input="")

    assert result.exit_code == 0
    assert "No pending approvals." in result.output
