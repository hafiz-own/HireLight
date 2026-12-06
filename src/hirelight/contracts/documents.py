"""Source documents: any file or connector item handed to the Profile vault."""

from functools import partial

from pydantic import AwareDatetime, Field

from hirelight.contracts.base import ContractModel, SchemaVersion1, new_id, utc_now


class SourceDocument(ContractModel):
    """One ingested item with its extracted text."""

    schema_version: SchemaVersion1 = 1
    id: str = Field(default_factory=partial(new_id, "doc"))
    connector: str  # e.g. "files", "github"
    name: str  # file name or repo name
    uri: str  # path or URL it came from
    media_type: str  # e.g. "application/pdf", "text/x-tex"
    text: str
    metadata: dict[str, str] = Field(default_factory=dict)
    fetched_at: AwareDatetime = Field(default_factory=utc_now)
