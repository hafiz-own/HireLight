"""Tests for approval requests and the single-use approval gate (CLAUDE.md rule 1)."""

from pathlib import Path
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain.messages import AIMessage
from langchain.tools import tool
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import ValidationError

from rizzume.approvals import (
    ApprovalError,
    ApprovalStore,
    NotApprovedError,
    payload_hash,
    request_from_action,
    to_hitl_decision,
)
from rizzume.contracts import ApprovalDecision, ApprovalRequest
from rizzume.storage import connect

APPROVE = ApprovalDecision(type="approve")
EMAIL = {"to": "hr@example.com", "subject": "Application", "body": "Hello"}


def _file(store: ApprovalStore, payload: dict[str, Any] = EMAIL) -> ApprovalRequest:
    return store.create(
        component="apply",
        action="send_email",
        target="hr@example.com",
        summary="Application email",
        preview="To: hr@example.com\n\nHello",
        payload=payload,
    )


def test_pending_request_never_runs(approval_store: ApprovalStore, spy) -> None:
    request = _file(approval_store)

    with pytest.raises(NotApprovedError, match="pending"):
        approval_store.run_approved(request.id, spy)

    assert spy.calls == []
    assert approval_store.get(request.id).status == "pending"


@pytest.mark.parametrize("state", ["rejected", "executed", "failed", "unknown"])
def test_not_runnable_statuses(state: str, approval_store: ApprovalStore, spy) -> None:
    request = _file(approval_store)
    request_id = request.id
    if state == "rejected":
        approval_store.decide(request_id, ApprovalDecision(type="reject"))
    elif state == "executed":
        approval_store.decide(request_id, APPROVE)
        approval_store.run_approved(request_id, lambda payload: None)
    elif state == "failed":
        approval_store.decide(request_id, APPROVE)
        with pytest.raises(RuntimeError):
            approval_store.run_approved(request_id, _fail)
    else:
        request_id = "apr_missing0"

    with pytest.raises(NotApprovedError):
        approval_store.run_approved(request_id, spy)

    assert spy.calls == []


def _fail(payload: dict[str, Any]) -> None:
    raise RuntimeError("smtp down")


def test_approve_then_run_once(approval_store: ApprovalStore, spy) -> None:
    request = _file(approval_store)
    approval_store.decide(request.id, APPROVE)

    result = approval_store.run_approved(request.id, spy)

    assert result == "sent"
    assert spy.calls == [EMAIL]
    stored = approval_store.get(request.id)
    assert stored.status == "executed"
    assert stored.executed_at is not None
    with pytest.raises(NotApprovedError, match="executed"):
        approval_store.run_approved(request.id, spy)
    assert len(spy.calls) == 1


def test_edit_runs_edited_payload(approval_store: ApprovalStore, spy) -> None:
    request = _file(approval_store)
    edited = {**EMAIL, "subject": "Application (Lahore)"}

    decided = approval_store.decide(request.id, ApprovalDecision(type="edit", payload=edited))
    approval_store.run_approved(request.id, spy)

    assert decided.status == "approved"
    assert decided.payload == edited
    assert decided.payload_hash == payload_hash(edited) != request.payload_hash
    assert spy.calls == [edited]


def test_edit_refreshes_target_and_preview(approval_store: ApprovalStore) -> None:
    request = _file(approval_store)
    edited = {**EMAIL, "to": "jobs@example.com"}

    decided = approval_store.decide(request.id, ApprovalDecision(type="edit", payload=edited))

    assert decided.target == "jobs@example.com"
    assert decided.preview.startswith("Edited by you:")
    assert "jobs@example.com" in decided.preview


def test_relative_attachment_stored_absolute(
    approval_store: ApprovalStore, spy, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("cv.pdf").write_bytes(b"cv")
    request = _file(approval_store, {**EMAIL, "attachments": ["cv.pdf"]})
    approval_store.decide(request.id, APPROVE)
    monkeypatch.chdir(tmp_path.parent)  # run from another folder

    approval_store.run_approved(request.id, spy)

    assert request.payload["attachments"] == [str(tmp_path / "cv.pdf")]
    assert spy.calls[0]["attachments"] == [str(tmp_path / "cv.pdf")]


def test_run_approved_action_needs_matching_approval(approval_store: ApprovalStore, spy) -> None:
    request = _file(approval_store)

    with pytest.raises(NotApprovedError, match="no approved send_email"):
        approval_store.run_approved_action("send_email", EMAIL, spy)
    approval_store.decide(request.id, APPROVE)
    with pytest.raises(NotApprovedError):
        approval_store.run_approved_action("send_email", {**EMAIL, "body": "changed"}, spy)
    assert spy.calls == []

    assert approval_store.run_approved_action("send_email", EMAIL, spy) == "sent"
    assert approval_store.get(request.id).status == "executed"
    with pytest.raises(NotApprovedError):
        approval_store.run_approved_action("send_email", EMAIL, spy)
    assert len(spy.calls) == 1


def _with_attachment(store: ApprovalStore, tmp_path: Path) -> tuple[ApprovalRequest, Path]:
    cv = tmp_path / "cv.pdf"
    cv.write_bytes(b"version 1")
    request = _file(store, {**EMAIL, "attachments": [str(cv)]})
    store.decide(request.id, APPROVE)
    return request, cv


def test_changed_attachment_refused(approval_store: ApprovalStore, spy, tmp_path: Path) -> None:
    request, cv = _with_attachment(approval_store, tmp_path)
    cv.write_bytes(b"version 2")

    with pytest.raises(NotApprovedError, match="changed since approval"):
        approval_store.run_approved(request.id, spy)

    assert spy.calls == []
    assert approval_store.get(request.id).status == "approved"
    assert [r.id for r in approval_store.list(status="approved")] == [request.id]


def test_deleted_attachment_refused(approval_store: ApprovalStore, spy, tmp_path: Path) -> None:
    request, cv = _with_attachment(approval_store, tmp_path)
    cv.unlink()

    with pytest.raises(NotApprovedError, match="attachment not found"):
        approval_store.run_approved(request.id, spy)

    assert spy.calls == []
    assert approval_store.get(request.id).status == "approved"
    assert [r.id for r in approval_store.list(status="approved")] == [request.id]


def test_unreadable_attachment_refused(approval_store: ApprovalStore, spy, tmp_path: Path) -> None:
    request, cv = _with_attachment(approval_store, tmp_path)
    cv.unlink()
    cv.mkdir()  # same path, now a folder: reading it raises IsADirectoryError

    with pytest.raises(NotApprovedError, match="attachment unreadable"):
        approval_store.run_approved(request.id, spy)

    assert spy.calls == []
    assert [r.id for r in approval_store.list(status="approved")] == [request.id]


@pytest.mark.parametrize("attachments", ["cv.pdf", [1, 2]])
def test_attachments_must_be_a_list_of_paths(
    attachments: object, approval_store: ApprovalStore
) -> None:
    with pytest.raises(ApprovalError, match="list of file paths"):
        _file(approval_store, {**EMAIL, "attachments": attachments})


def test_nested_run_cannot_get_through(approval_store: ApprovalStore, spy) -> None:
    request = _file(approval_store)
    approval_store.decide(request.id, APPROVE)

    def action_that_reenters(payload: dict[str, Any]) -> str:
        with pytest.raises(NotApprovedError, match="executing"):
            approval_store.run_approved(request.id, spy)
        return "outer"

    assert approval_store.run_approved(request.id, action_that_reenters) == "outer"
    assert spy.calls == []
    assert approval_store.get(request.id).status == "executed"


def test_failing_action_marks_failed(approval_store: ApprovalStore, spy) -> None:
    request = _file(approval_store)
    approval_store.decide(request.id, APPROVE)

    with pytest.raises(RuntimeError, match="smtp down"):
        approval_store.run_approved(request.id, _fail)

    stored = approval_store.get(request.id)
    assert stored.status == "failed"
    assert stored.error == "smtp down"
    with pytest.raises(NotApprovedError, match="failed"):
        approval_store.run_approved(request.id, spy)
    assert spy.calls == []


def test_decide_twice_raises(approval_store: ApprovalStore) -> None:
    request = _file(approval_store)
    approval_store.decide(request.id, ApprovalDecision(type="reject", message="Wrong role"))

    with pytest.raises(ApprovalError, match="not pending"):
        approval_store.decide(request.id, APPROVE)

    stored = approval_store.get(request.id)
    assert stored.status == "rejected"
    assert stored.message == "Wrong role"


def test_missing_attachment_rejected_at_create(
    approval_store: ApprovalStore, tmp_path: Path
) -> None:
    with pytest.raises(ApprovalError, match="attachment not found"):
        _file(approval_store, {**EMAIL, "attachments": [str(tmp_path / "absent.pdf")]})


def test_payload_hash_stable_and_file_sensitive(tmp_path: Path) -> None:
    cv = tmp_path / "cv.pdf"
    cv.write_bytes(b"one")
    payload = {"to": "a@example.com", "attachments": [str(cv)], "body": "x"}
    reordered = {"body": "x", "attachments": [str(cv)], "to": "a@example.com"}

    before = payload_hash(payload)
    cv.write_bytes(b"two")

    assert payload_hash(reordered) != before
    cv.write_bytes(b"one")
    assert payload_hash(reordered) == before


@pytest.mark.parametrize(
    "fields",
    [
        {"type": "edit"},
        {"type": "approve", "payload": {"a": 1}},
        {"type": "approve", "message": "ok"},
        {"type": "edit", "payload": {"a": 1}, "message": "x"},
    ],
)
def test_decision_validation(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ApprovalDecision(**fields)


def test_survives_reopen(tmp_path: Path) -> None:
    db = tmp_path / "rizzume.db"
    request = _file(ApprovalStore(connect(db)))

    reopened = ApprovalStore(connect(db))

    assert reopened.get(request.id) == request


def test_list_pending_oldest_first(approval_store: ApprovalStore) -> None:
    first, second, third = (_file(approval_store) for _ in range(3))
    approval_store.decide(second.id, APPROVE)

    assert [r.id for r in approval_store.list(status="pending")] == [first.id, third.id]
    assert [r.id for r in approval_store.list()] == [first.id, second.id, third.id]


def test_hitl_decision_mapping(approval_store: ApprovalStore) -> None:
    request = _file(approval_store)
    edited = {**EMAIL, "subject": "New"}

    assert to_hitl_decision(request, APPROVE) == {"type": "approve"}
    assert to_hitl_decision(request, ApprovalDecision(type="edit", payload=edited)) == {
        "type": "edit",
        "edited_action": {"name": "send_email", "args": edited},
    }
    assert to_hitl_decision(request, ApprovalDecision(type="reject")) == {"type": "reject"}
    assert to_hitl_decision(request, ApprovalDecision(type="reject", message="No")) == {
        "type": "reject",
        "message": "No",
    }


class _FakeModel(GenericFakeChatModel):
    """Scripted chat model for agent tests; tools are bound by ignoring them."""

    def bind_tools(self, tools: Any, **kwargs: Any) -> _FakeModel:
        return self


@pytest.mark.parametrize(
    ("decision", "expected_calls"),
    [
        (APPROVE, [("hr@example.com", "Application")]),
        (
            ApprovalDecision(type="edit", payload={"to": "hr@example.com", "subject": "Edited"}),
            [("hr@example.com", "Edited")],
        ),
        (ApprovalDecision(type="reject", message="Not this job"), []),
    ],
)
def test_agent_pause_and_resume(
    decision: ApprovalDecision, expected_calls: list, approval_store: ApprovalStore
) -> None:
    sent: list[tuple[str, str]] = []

    @tool
    def send_email(to: str, subject: str) -> str:
        """Send an email."""

        def deliver(payload: dict[str, Any]) -> str:
            sent.append((payload["to"], payload["subject"]))
            return "sent"

        # The second layer: the tool's own code refuses unless this exact call was approved.
        payload = {"to": to, "subject": subject}
        return approval_store.run_approved_action("send_email", payload, deliver)

    model = _FakeModel(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "send_email",
                            "args": {"to": "hr@example.com", "subject": "Application"},
                            "id": "call_1",
                        }
                    ],
                ),
                AIMessage(content="Done."),
            ]
        )
    )
    agent = create_agent(
        model,
        tools=[send_email],
        checkpointer=InMemorySaver(),
        middleware=[HumanInTheLoopMiddleware(interrupt_on={"send_email": True})],
    )
    config = {"configurable": {"thread_id": "t1"}}

    paused = agent.invoke({"messages": [{"role": "user", "content": "Apply"}]}, config)
    action_request = paused["__interrupt__"][0].value["action_requests"][0]
    request = request_from_action(approval_store, "apply", action_request, target="hr@example.com")

    assert sent == []
    assert request.action == "send_email"
    assert request.payload == {"to": "hr@example.com", "subject": "Application"}
    assert request.status == "pending"

    decided = approval_store.decide(request.id, decision)
    agent.invoke(Command(resume={"decisions": [to_hitl_decision(decided, decision)]}), config)

    assert sent == expected_calls
    expected_status = "rejected" if decision.type == "reject" else "executed"
    assert approval_store.get(request.id).status == expected_status
