"""Approval requests: anything that would leave the machine waits for the user's decision."""

from functools import partial
from typing import Literal, Self

from pydantic import AwareDatetime, Field, JsonValue, model_validator

from hirelight.contracts.base import ContractModel, SchemaVersion1, new_id, utc_now

ApprovalStatus = Literal["pending", "approved", "rejected", "executing", "executed", "failed"]


class ApprovalRequest(ContractModel):
    """Something that would leave the machine (an email, a pull request), with its exact payload."""

    schema_version: SchemaVersion1 = 1
    id: str = Field(default_factory=partial(new_id, "apr"))
    component: str  # who asked, e.g. "apply"
    action: str  # what runs, e.g. "send_email" (the tool name for agent actions)
    target: str  # who or where it goes, e.g. "hr@company.com"
    summary: str  # one line for lists
    preview: str  # the full text the user reads before deciding
    payload: dict[str, JsonValue]  # the exact arguments the action runs with
    payload_hash: str  # sha256 of the payload and its attachment files
    status: ApprovalStatus = "pending"
    message: str | None = None  # reject reason
    error: str | None = None  # why the action failed
    created_at: AwareDatetime = Field(default_factory=utc_now)
    decided_at: AwareDatetime | None = None
    executed_at: AwareDatetime | None = None


class ApprovalDecision(ContractModel):
    """The user's answer: approve, edit (a new payload, approved as edited) or reject."""

    schema_version: SchemaVersion1 = 1
    type: Literal["approve", "edit", "reject"]
    payload: dict[str, JsonValue] | None = None
    message: str | None = None

    @model_validator(mode="after")
    def _check_fields_match_type(self) -> Self:
        if (self.type == "edit") != (self.payload is not None):
            raise ValueError("payload is required for edit and not allowed otherwise")
        if self.message is not None and self.type != "reject":
            raise ValueError("message is only allowed for reject")
        return self
