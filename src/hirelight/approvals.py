"""Approvals: nothing leaves the machine without the user's decision (CLAUDE.md rule 1).

A component files an `ApprovalRequest` with the exact payload it wants to send, the user
decides (CLI here, the Orchestrator UI later), and the component's action runs only through
`ApprovalStore.run_approved`: approved, unchanged since approval, and at most once.
For agents, `interrupt_on` adds a pause on top; the helpers at the bottom map LangChain's
interrupt requests and decisions onto these models.
"""

import hashlib
import json
import logging
import os
import shlex
import sqlite3
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import typer
from pydantic import JsonValue

from hirelight.contracts import ApprovalDecision, ApprovalRequest, ApprovalStatus, utc_now

logger = logging.getLogger(__name__)

Payload = dict[str, JsonValue]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    component TEXT NOT NULL,
    action TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS approvals_status ON approvals (status);
"""


class ApprovalError(Exception):
    """An approval cannot be filed or decided as asked."""


class NotApprovedError(ApprovalError):
    """An action was asked to run without a valid, unused approval. Nothing ran."""


def _attachments(payload: Payload) -> list[str]:
    """The payload's attachment paths; raises `ApprovalError` if they are not a list of strings."""
    attachments = payload.get("attachments") or []
    if not isinstance(attachments, list) or not all(isinstance(p, str) for p in attachments):
        raise ApprovalError("attachments must be a list of file paths")
    return attachments


def _resolve_attachments(payload: Payload) -> Payload:
    """Make attachment paths absolute, so the request runs the same from any folder."""
    attachments = _attachments(payload)
    if not attachments:
        return payload
    return {**payload, "attachments": [str(Path(p).expanduser().resolve()) for p in attachments]}


def payload_hash(payload: Payload) -> str:
    """Hash the payload and the contents of every file in its `attachments` list.

    A changed attachment changes the hash, so what goes out is exactly what was approved.
    """
    attachments = _attachments(payload)
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode())
    for path in attachments:
        try:
            digest.update(hashlib.sha256(Path(path).read_bytes()).digest())
        except FileNotFoundError as error:
            raise ApprovalError(f"attachment not found: {path}") from error
        except OSError as error:  # a folder, no permission: never leave a request half-claimed
            raise ApprovalError(f"attachment unreadable: {path}: {error}") from error
    return digest.hexdigest()


class ApprovalStore:
    """Approval requests in SQLite, and the one gate outward actions go through."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._conn.executescript(_SCHEMA)

    def _save(self, request: ApprovalRequest) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO approvals (id, component, action, status, created_at, data) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                request.id,
                request.component,
                request.action,
                request.status,
                request.created_at.isoformat(),
                request.model_dump_json(),
            ),
        )

    def create(
        self,
        component: str,
        action: str,
        target: str,
        summary: str,
        preview: str,
        payload: Payload,
    ) -> ApprovalRequest:
        """File a pending request; every attachment must exist, because it is hashed now."""
        payload = _resolve_attachments(payload)
        request = ApprovalRequest(
            component=component,
            action=action,
            target=target,
            summary=summary,
            preview=preview,
            payload=payload,
            payload_hash=payload_hash(payload),
        )
        self._save(request)
        # Ids and actions only: payloads and previews hold contact details.
        logger.info("approval %s filed by %s for %s", request.id, component, action)
        return request

    def get(self, request_id: str) -> ApprovalRequest | None:
        """Return the request, or `None` if there is no such id."""
        row = self._conn.execute(
            "SELECT data FROM approvals WHERE id = ?", (request_id,)
        ).fetchone()
        return ApprovalRequest.model_validate_json(row[0]) if row else None

    def list(self, status: ApprovalStatus | None = None) -> list[ApprovalRequest]:
        """Return requests, oldest first, optionally only those with one status."""
        query = "SELECT data FROM approvals"
        params: tuple[str, ...] = ()
        if status is not None:
            query += " WHERE status = ?"
            params = (status,)
        rows = self._conn.execute(query + " ORDER BY created_at, id", params).fetchall()
        return [ApprovalRequest.model_validate_json(row[0]) for row in rows]

    def decide(self, request_id: str, decision: ApprovalDecision) -> ApprovalRequest:
        """Record the user's decision on a pending request; an edit is approved as edited."""
        request = self.get(request_id)
        if request is None:
            raise ApprovalError(f"no approval request {request_id}")
        if request.status != "pending":
            raise ApprovalError(f"{request_id} is {request.status}, not pending")
        update: dict[str, Any] = {"decided_at": utc_now()}
        if decision.type == "reject":
            update |= {"status": "rejected", "message": decision.message}
        else:
            update["status"] = "approved"
        if decision.type == "edit" and decision.payload is not None:
            update |= _edited_fields(request, _resolve_attachments(decision.payload))
        decided = request.model_copy(update=update)
        self._save(decided)
        logger.info("approval %s %s", request_id, decided.status)
        return decided

    def run_approved_action[T](
        self, action: str, payload: Payload, run: Callable[[Payload], T]
    ) -> T:
        """Run an agent tool's call through the gate, found by its action and exact arguments.

        After an agent resumes, the tool only has its arguments, not a request id. The oldest
        approved request for `action` whose hash matches these arguments is run with
        `run_approved`; without one, `NotApprovedError` is raised and nothing runs.
        """
        wanted = payload_hash(_resolve_attachments(payload))
        for request in self.list("approved"):
            if request.action == action and request.payload_hash == wanted:
                return self.run_approved(request.id, run)
        raise NotApprovedError(f"no approved {action} request with exactly these arguments")

    def _status_of(self, request_id: str) -> str:
        request = self.get(request_id)
        return request.status if request else "unknown"

    def run_approved[T](self, request_id: str, action: Callable[[Payload], T]) -> T:
        """Run `action` with the approved payload, at most once; otherwise raise and run nothing.

        Raises `NotApprovedError` if the request is not approved, was already run, or its
        payload or attachments changed since approval. If `action` raises, the request is
        marked failed and needs a new approval, so a send can never happen twice.
        """
        # Atomic claim: of two concurrent callers exactly one changes the row.
        claimed = self._conn.execute(
            "UPDATE approvals SET status = 'executing' WHERE id = ? AND status = 'approved'",
            (request_id,),
        ).rowcount
        if not claimed:
            raise NotApprovedError(f"{request_id} is {self._status_of(request_id)}, not approved")
        request = self.get(request_id)
        assert request is not None  # the claim just matched this row
        try:
            unchanged = payload_hash(request.payload) == request.payload_hash
            reason = "payload or attachments differ"
        except ApprovalError as error:
            unchanged, reason = False, str(error)
        if not unchanged:
            self._save(request)  # the JSON still says approved: put the column back too
            raise NotApprovedError(f"{request_id} changed since approval: {reason}")
        self._save(request.model_copy(update={"status": "executing"}))
        try:
            result = action(request.payload)
        except Exception as error:
            self._save(request.model_copy(update={"status": "failed", "error": str(error)}))
            logger.warning("approval %s failed", request_id)
            raise
        self._save(request.model_copy(update={"status": "executed", "executed_at": utc_now()}))
        logger.info("approval %s executed", request_id)
        return result


def _edited_fields(request: ApprovalRequest, payload: Payload) -> dict[str, Any]:
    """New payload, hash, preview and target after an edit, so the record shows what will run."""
    target = payload.get("to") or payload.get("target")
    return {
        "payload": payload,
        "payload_hash": payload_hash(payload),
        "preview": "Edited by you:\n" + json.dumps(payload, indent=2, ensure_ascii=False),
        "target": target if isinstance(target, str) else request.target,
    }


def edit_text(text: str) -> str | None:
    """Open `text` in the user's editor and return the saved text, or `None` on failure."""
    # shortcut: Typer 0.29 has no editor helper (it vendors click); use one if it returns.
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or "vi"
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as file:
        file.write(text)
        path = Path(file.name)
    try:
        if subprocess.run([*shlex.split(editor), str(path)]).returncode != 0:
            return None
        return path.read_text()
    except OSError:
        return None
    finally:
        path.unlink(missing_ok=True)


def _ask_for_edit(request: ApprovalRequest) -> ApprovalDecision | None:
    """Let the user edit the payload; return an edit decision only if they confirm a change."""
    original = json.dumps(request.payload, indent=2, ensure_ascii=False)
    edited_text = edit_text(original + "\n")
    try:
        edited = json.loads(edited_text) if edited_text is not None else None
    except json.JSONDecodeError:
        edited = None
    if not isinstance(edited, dict) or edited == request.payload:
        typer.echo("Not a changed JSON object; nothing changed.")
        return None
    typer.echo(json.dumps(edited, indent=2, ensure_ascii=False))
    if not typer.confirm("Approve this edited version?", default=False):
        return None
    return ApprovalDecision(type="edit", payload=edited)


def prompt_decision(request: ApprovalRequest) -> ApprovalDecision | None:
    """Show a request in the terminal and ask for a decision; `None` leaves it pending."""
    typer.echo(f"\n{request.id}  {request.component} wants to {request.action}")
    typer.echo(f"To: {request.target}")
    typer.echo(f"Summary: {request.summary}\n")
    typer.echo(request.preview)
    typer.echo("\nPayload:")
    typer.echo(json.dumps(request.payload, indent=2, ensure_ascii=False))
    while True:
        choice = typer.prompt("[a]pprove, [e]dit, [r]eject, [s]kip").strip().lower()
        if choice == "a":
            return ApprovalDecision(type="approve")
        if choice == "e" and (decision := _ask_for_edit(request)) is not None:
            return decision
        if choice == "r":
            reason = typer.prompt("Reason (optional)", default="", show_default=False).strip()
            return ApprovalDecision(type="reject", message=reason or None)
        if choice == "s":
            return None


def request_from_action(
    store: ApprovalStore, component: str, action_request: dict[str, Any], target: str = ""
) -> ApprovalRequest:
    """File a request from one entry of a LangChain HITL interrupt's `action_requests`.

    `target` comes from the caller: only the component knows which argument is the recipient.
    """
    name, args = action_request["name"], action_request.get("args", {})
    preview = action_request.get("description") or f"{name} {json.dumps(args)}"
    return store.create(
        component=component,
        action=name,
        target=target,
        summary=preview.splitlines()[0][:120],
        preview=preview,
        payload=args,
    )


def to_hitl_decision(request: ApprovalRequest, decision: ApprovalDecision) -> dict[str, Any]:
    """Turn a decision into the dict `Command(resume={"decisions": [...]})` expects."""
    if decision.type == "edit":
        return {"type": "edit", "edited_action": {"name": request.action, "args": decision.payload}}
    if decision.type == "reject" and decision.message:
        return {"type": "reject", "message": decision.message}
    return {"type": decision.type}
