"""Job postings and the requirements parsed from them."""

from datetime import date
from functools import partial
from typing import Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from hirelight.contracts.base import ContractModel, SchemaVersion1, new_id, utc_now

PostingFlag = Literal["repost", "possibly_stale", "agency", "anonymous"]


class JobPosting(ContractModel):
    """A normalised job from any source. Every job keeps where it came from (CLAUDE.md rule 5)."""

    schema_version: SchemaVersion1 = 1
    id: str = Field(default_factory=partial(new_id, "job"))
    title: str = Field(min_length=1)
    company: str | None = None  # None for anonymous posts
    location: str | None = None
    work_mode: Literal["onsite", "hybrid", "remote", "unknown"] = "unknown"
    employment_type: str | None = None
    description: str
    source: str  # e.g. "pasted", "jobspy:linkedin", "mustakbil"
    source_url: str | None = None
    other_source_urls: list[str] = Field(default_factory=list)
    apply_url: str | None = None
    apply_email: str | None = None
    salary_text: str | None = None
    posted_at: AwareDatetime | None = None
    first_seen_at: AwareDatetime = Field(default_factory=utc_now)
    last_seen_at: AwareDatetime = Field(default_factory=utc_now)
    deadline: date | None = None
    repost_count: int = Field(default=0, ge=0)
    flags: list[PostingFlag] = Field(default_factory=list)

    @model_validator(mode="after")
    def _require_url_unless_pasted(self) -> Self:
        """Only jobs the user pasted as text may lack a source URL."""
        if self.source != "pasted" and not self.source_url:
            raise ValueError(f"source_url is required for jobs from '{self.source}'")
        return self


class Knockouts(ContractModel):
    """Eligibility conditions that can rule the user out regardless of skills."""

    cities: list[str] = Field(default_factory=list)
    degree: str | None = None
    min_years: int | None = Field(default=None, ge=0)
    deadline: date | None = None
    work_authorisation: str | None = None
    sponsorship_available: bool | None = None
    timezone_overlap: str | None = None


class JobRequirements(ContractModel):
    """What a job asks for, parsed from its description."""

    schema_version: SchemaVersion1 = 1
    job_id: str
    must_have: list[str] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)
    knockouts: Knockouts = Field(default_factory=Knockouts)
    apply_method: Literal["email", "ats_form", "job_board", "government", "unknown"] = "unknown"
