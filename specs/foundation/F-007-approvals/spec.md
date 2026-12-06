# Spec F-007: Approvals

| | |
|---|---|
| Status | Done (4 Dec 2026) |
| Component | foundation (`prd/00-foundation.md`) |
| Spec ID | F-007 |
| PRD refs | Main PRD section 2 rule 2 ("copilot, not autopilot"), section 8 (outward actions); CLAUDE.md product rule 1; Foundation section 2 (approvals), section 5 (F-007 acceptance); Apply and track A-002 (hash rule); Orchestrator OR-4, O-003 |
| Contracts touched | New `ApprovalRequest` v1 and `ApprovalDecision` v1 (D31: added by F-007), with JSON Schemas and fixtures |
| Decisions | D38; research in `research/notes/2026-12-04_langchain_hitl.md` |

## Goal

Nothing can leave the machine without the user's approval. A component files an `ApprovalRequest` that shows exactly what will be sent and to whom. The user approves, edits or rejects it in the CLI. The component's action runs only through `run_approved`, which refuses anything not approved, anything changed since approval, and anything already run. The same requests map onto LangChain's `interrupt_on` pauses, so the Orchestrator can reuse them.

## User stories

- As Apply and track, I file a request for an email (recipient, subject, body, attached CV) and send it only inside `run_approved`, so a bug in my code still cannot send without approval.
- As the user, I run `uv run hirelight approvals review`, read the full preview, and approve, edit the payload in my editor, or reject with a reason.
- As the user, if the attached PDF changes after I approved it, the send is refused, so what goes out is exactly what I saw.
- As the Orchestrator (O-003), when an agent pauses on an outward tool, I turn its action request into an `ApprovalRequest` in the same queue, then resume the agent with the user's decision.

## Behaviour

### Contracts (`contracts/approvals.py`)

`ApprovalRequest` (`schema_version: Literal[1]`, `extra="forbid"`):

| Field | Type | Meaning |
|---|---|---|
| `id` | `str`, default `new_id("apr")` | e.g. `apr_8f3a2c1d` |
| `component` | `str` | Who asked, e.g. `apply` |
| `action` | `str` | What will run, e.g. `send_email` (the tool name for agent actions) |
| `target` | `str` | Who or where it goes, e.g. `hr@company.com` or `bitbyte/portfolio` |
| `summary` | `str` | One line for lists |
| `preview` | `str` | The full text the user reads before deciding |
| `payload` | `dict[str, Any]` (JSON values) | The exact arguments the action runs with |
| `payload_hash` | `str` | sha256 of the payload and its attachments (below) |
| `status` | `Literal["pending", "approved", "rejected", "executing", "executed", "failed"]` | Default `pending` |
| `message` | `str \| None` | The reject reason, if given |
| `error` | `str \| None` | Why the action failed |
| `created_at`, `decided_at`, `executed_at` | `AwareDatetime` / `None` | UTC |

`ApprovalDecision` (`schema_version: Literal[1]`):

- `type: Literal["approve", "edit", "reject"]`;
- `payload: dict[str, Any] | None`, required for `edit` and forbidden otherwise;
- `message: str | None`, only for `reject`.

A model validator enforces these combinations. `respond` is not supported: it is not an approval (research note).

Both are added to `CONTRACTS`, with schemas regenerated and fixtures in `fixtures/contracts/`:

- `approval_request.json`: an application email from bitbyte to `hr@example.com`, attaching `fixtures/master/resume.pdf`;
- `approval_decision.json`: an edit.

### Hash (`approvals.payload_hash(payload) -> str`)

- The sha256 of the payload as canonical JSON (`sort_keys=True`, compact separators, UTF-8).
- When the payload has `attachments` (a list of file paths), the sha256 of each file's bytes is mixed in, in list order.
- A missing attachment raises `ApprovalError("attachment not found: <path>")`.

### Store (`approvals.ApprovalStore`)

`ApprovalStore(conn)` creates the table `approvals` on first use, with columns `id TEXT PRIMARY KEY`, `component TEXT`, `action TEXT`, `status TEXT` (indexed), `created_at TEXT` and `data TEXT` (the contract as JSON). This is the `JobStore` pattern, on the same `data/hirelight.db` connection (D34). Methods:

- `create(component, action, target, summary, preview, payload) -> ApprovalRequest`:
  - makes attachment paths absolute, so the request runs the same from any folder (edits do the same);
  - requires `attachments` to be a list of strings;
  - computes the hash (so attachments must exist; an unreadable one, such as a folder, raises `ApprovalError`);
  - saves the request as `pending` and returns it.
- `get(id) -> ApprovalRequest | None`.
- `list(status=None) -> list[ApprovalRequest]`, oldest first.
- `decide(id, decision) -> ApprovalRequest`. Only a `pending` request can be decided; anything else raises `ApprovalError`.
  - approve sets `approved`;
  - edit replaces `payload`, recomputes `payload_hash` and sets `approved`. It also rebuilds `preview` as `Edited by you:` plus the payload JSON, and takes `target` from `payload["to"]` or `payload["target"]` when present, so the record shows what will actually run (D38 addendum);
  - reject sets `rejected` and `message`;
  - all three set `decided_at`.
- `run_approved(id, action: Callable[[dict[str, Any]], T]) -> T`, **the only way an outward action runs**:
  1. Claims the request atomically, in one `UPDATE ... SET status='executing' WHERE id=? AND status='approved'`. If no row changed (unknown id, pending, rejected, already executing, executed or failed), it raises `NotApprovedError` naming the id and its status, and `action` is never called.
  2. Recomputes `payload_hash(payload)`. On a mismatch (an attachment changed) or a missing attachment, it puts the status back to `approved` and raises `NotApprovedError("... changed since approval")`; `action` is never called.
  3. Calls `action(payload)` with the stored (approved or edited) payload. On success: `executed` and `executed_at`, and the action's result is returned.
  4. If `action` raises: `failed`, `error = str(exc)`, then the exception is re-raised. Running it again needs a new request and a new approval (D38), so a send that went out before the error cannot be sent twice.
- Logs carry only ids, components, actions and statuses, never payloads or previews (they hold contact details).

### CLI prompt (`approvals.prompt_decision`)

`prompt_decision(request: ApprovalRequest) -> ApprovalDecision | None`:

1. Shows the component, action, target, summary, the full preview, and the payload as indented JSON.
2. Asks `[a]pprove, [e]dit, [r]eject, [s]kip`.
3. Each answer:
   - `a`: approve.
   - `e`: opens `$EDITOR` (`typer.edit`) on the payload JSON.
     - Saved, valid JSON that differs from the original becomes an edit, after showing the new payload and asking `Approve this edited version? [y/N]`.
     - Invalid JSON, a non-object, an unsaved or unchanged file, or a "no" goes back to the menu with a one-line note.
   - `r`: asks `Reason (optional)`; an empty answer means no message.
   - `s`: returns `None`, leaving the request pending.
   - Anything else asks again.

### CLI commands (`hirelight approvals ...`)

- A built-in `approvals` Typer group. `approvals` is added to the registry's `RESERVED_NAMES`.
- `approvals list [--all]`: pending requests, or all of them with `--all`. One line each: id, status, component, action, target, summary.
- `approvals review [ID]`: runs `prompt_decision` for that request, or for each pending one in turn, then saves the decision with `decide`.
  - When stdin is not a terminal it prints `Not a terminal: nothing was decided.` and exits 1. Nothing is ever approved without a person at the keyboard.
  - An unknown or non-pending ID prints one line and exits 1.
- The CLI only decides; it never runs actions. Components call `run_approved` themselves.

### LangChain HITL helpers (`approvals.py`)

- `request_from_action(store, component, action_request: dict, target: str = "") -> ApprovalRequest`: files a request from one item of an interrupt's `action_requests`.
  - `action` comes from `name`, `payload` from `args`, and `preview` from `description` (or `<name>` with its args as JSON when there is none);
  - `summary` is the first line of the preview;
  - `target` is given by the caller, because only the component knows which argument is the recipient.
- `to_hitl_decision(request, decision) -> dict`:
  - approve gives `{"type": "approve"}`;
  - edit gives `{"type": "edit", "edited_action": {"name": request.action, "args": decision.payload}}`;
  - reject gives `{"type": "reject", "message": decision.message}`, without `message` when it is `None`.
- The agent pause is the second layer (CLAUDE.md rule 1). After a resume the tool has only its arguments, so it calls `store.run_approved_action(action, args, run)`. That finds the oldest approved request for `action` whose hash matches these exact arguments and runs it through `run_approved`. Without a match it raises `NotApprovedError` and nothing runs (D38 addendum).

## Edge cases and errors

- **Deciding twice:** `decide` on a request that is no longer pending raises `ApprovalError`; the first decision stands.
- **Running twice, or two runs at once:** the atomic claim lets exactly one through; the other gets `NotApprovedError`.
- **Crash mid-action:** the request stays `executing` and is never run again automatically. The user sees it in `approvals list --all`.
- **Attachment changed or deleted after approval:** refused before the action runs, and the request stays `approved`, so restoring the file lets it run.
- **Edit with a new attachment path:** the new path is hashed at decision time, so a missing file is rejected then with `ApprovalError`.
- **Payloads must be JSON values:** a non-serialisable payload fails at `create` with a validation error.
- **Empty queue:** `approvals review` prints `No pending approvals.` and exits 0.
- **Unit tests** use `:memory:` or `tmp_path` databases, a fake editor, and a fake chat model; never `data/` or a real model.

## Out of scope

- Real outward actions (Gmail send, GitHub PR): A-002, P-004.
- Daily send cap and one-send-per-job (A-002).
- The Orchestrator's queue UI and resuming threads (O-003).
- Expiry of old approvals (D38 turned down a 24-hour expiry).
- The `respond` decision type.
- Telegram approvals (OR-11, after deployment).

## Judgment criteria

- Foundation section 5: "an action with no approval decision never runs". Checked by a test.
- CLAUDE.md section 10: "every outward action has a test proving it cannot run without approval". F-007 gives later specs the gate and the test pattern (a spy action that must never be called).
- Main PRD hard rule "no outward action without approval in any scenario". Covered by the tests below for every status, for a changed payload, and for repeat runs.

## Acceptance checks

- [x] `uv run pytest tests/test_approvals.py`, covering:
  - **no decision, no run:** a spy action is never called for a `pending` request; `run_approved` raises `NotApprovedError`;
  - a `rejected`, `executed`, `failed` or unknown request also never runs the spy (parametrized);
  - approve, then `run_approved`, calls the spy once with the payload and returns its result; status `executed`; a second `run_approved` raises and the spy is not called again;
  - edit replaces the payload and hash, and the spy receives the edited payload;
  - an attachment changed after approval is refused, the spy is not called, and the status stays `approved`; a deleted attachment is refused the same way;
  - an action that raises sets `failed` with the error, the exception propagates, and a retry raises `NotApprovedError`;
  - `decide` on a non-pending request raises `ApprovalError`;
  - `payload_hash` is stable across key order and changes when an attachment's bytes change;
  - `ApprovalDecision` validation: edit without a payload, approve with a payload, and a message on approve are all rejected;
  - requests survive closing and reopening the database file;
  - `list(status="pending")` returns oldest first.
- [x] `uv run pytest tests/test_approvals.py::test_agent_pause_and_resume`:
  - `create_agent` with a `GenericFakeChatModel` subclass, an `InMemorySaver` and `HumanInTheLoopMiddleware(interrupt_on={"send_email": True})` pauses before the tool, and the spy tool has not run;
  - `request_from_action` files the request;
  - resuming with `to_hitl_decision` runs the tool for approve, runs it with the edited args for edit, and does not run it for reject (parametrized);
  - the tool's own body goes through `run_approved_action`, so both layers are proven. The request ends `executed`, or `rejected` for a reject.
- [x] `uv run pytest tests/test_approvals.py` addendum tests:
  - `run_approved_action` refuses without a matching approval and with changed arguments, runs once, then refuses;
  - an edit refreshes the target and preview;
  - a relative attachment is stored absolute and runs from another folder;
  - an unreadable attachment and a malformed `attachments` value are refused without leaving the request stuck;
  - a nested run on the same id cannot get through.
- [x] `uv run pytest tests/test_approvals_cli.py` (fake editor; `isatty` faked):
  - `approvals list` shows pending requests only, and `--all` shows the others;
  - `review` with input `a` approves, `r` plus a reason rejects with that reason, and `s` leaves the request pending;
  - `e` with an edited payload and `y` saves an edit;
  - `e` with invalid JSON goes back to the menu;
  - a non-terminal stdin exits 1 with nothing decided;
  - an unknown ID exits 1;
  - an empty queue prints `No pending approvals.`;
  - a component named `approvals` is skipped as reserved.
- [x] `uv run pytest tests/contracts` passes with the two new fixtures, and `uv run python -m hirelight.contracts.export` leaves the schemas unchanged after they are committed.
- [x] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files` pass.

## Open questions

None. Interview answers (4 Dec 2026): all defaults (D38).
