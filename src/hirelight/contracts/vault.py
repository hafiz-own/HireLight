"""What one Profile vault ingest did: per document, what was proposed, asked and ignored."""

from functools import partial
from typing import Any, Literal

from pydantic import AwareDatetime, Field, model_validator

from hirelight.contracts.base import (
    ContractModel,
    SchemaVersion1,
    SchemaVersion5,
    new_id,
    utc_now,
)

# What a file is (V-004, D48); the agent sets it with `classify_document`.
FileDocumentType = Literal["cv", "certificate", "transcript", "project_doc", "notes", "other"]
# Plus `github`, set by code for a batch of repos (V-005, D49); never picked by the agent.
DocumentType = Literal["cv", "certificate", "transcript", "project_doc", "notes", "other", "github"]


class IgnoredItem(ContractModel):
    """Something in a document the vault chose not to remember, and why."""

    item: str
    reason: str


class DocumentResult(ContractModel):
    """The outcome of reading one document."""

    document_id: str
    name: str
    document_type: DocumentType | None = None  # None until the file is classified
    status: Literal["complete", "incomplete", "skipped"]
    reason: str | None = None  # why it was skipped or is incomplete
    facts_proposed: list[str] = Field(default_factory=list)
    facts_unchanged: list[str] = Field(default_factory=list)  # existing facts given new evidence
    questions: list[str] = Field(default_factory=list)
    ignored: list[IgnoredItem] = Field(default_factory=list)
    contact: Literal["saved", "unchanged", "differs", "none"] = "none"
    contact_differs: list[str] = Field(default_factory=list)  # field names that differ
    memory_suggestions: list[str] = Field(default_factory=list)  # ids (V-002)
    # What the run cost, counted even when it ended incomplete (V-001b).
    model_calls: int = Field(default=0, ge=0)
    tool_calls: int = Field(default=0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


class SkippedFile(ContractModel):
    """A file the connector could not turn into a document."""

    uri: str
    reason: str


class IngestReport(ContractModel):
    """Everything one `vault ingest` call did, for the CLI and later the Orchestrator UI."""

    schema_version: SchemaVersion5 = 5
    user_id: str = "default"
    target: str
    started_at: AwareDatetime = Field(default_factory=utc_now)
    finished_at: AwareDatetime | None = None
    documents: list[DocumentResult] = Field(default_factory=list)
    skipped_files: list[SkippedFile] = Field(default_factory=list)
    tokens: dict[str, int] = Field(default_factory=dict)  # model name -> total tokens

    @model_validator(mode="before")
    @classmethod
    def _upgrade(cls, data: Any) -> Any:
        """Read a v3 or v4 report as v5: both later versions only added document types."""
        if isinstance(data, dict) and data.get("schema_version") in (3, 4):
            return {**data, "schema_version": 5}
        return data


class MemorySuggestion(ContractModel):
    """A how-to-work rule the vault agent suggests; it reaches memory only if the user accepts."""

    schema_version: SchemaVersion1 = 1
    id: str = Field(default_factory=partial(new_id, "mem"))
    note: str = Field(min_length=1, max_length=300)
    reason: str
    source_document_id: str | None = None
    status: Literal["pending", "accepted", "rejected"] = "pending"
    created_at: AwareDatetime = Field(default_factory=utc_now)
    decided_at: AwareDatetime | None = None
