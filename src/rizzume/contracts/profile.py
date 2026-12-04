"""The user's verified memory: facts with evidence, contact, preferences and vault questions."""

from functools import partial
from typing import Any, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from rizzume.contracts.base import (
    ContractModel,
    SchemaVersion1,
    SchemaVersion2,
    new_id,
    utc_now,
)

FactKind = Literal[
    "education",
    "experience",
    "project",
    "skill",
    "certificate",
    "achievement",
    "publication",
    "other",
]
ExperienceLevel = Literal["intern", "junior", "mid", "senior"]


class Evidence(ContractModel):
    """Where a fact came from, precise enough for the user to check it."""

    source_type: Literal["cv", "github", "file", "user", "component"]
    source_ref: str  # file path, repo owner/name, URL, or component name
    location: str | None = None  # e.g. "line 140", "page 1", a commit SHA
    quote: str | None = None  # the exact text that supports the fact


class Fact(ContractModel):
    """One atomic, true statement about the user. Only confirmed facts may be used in outputs."""

    schema_version: SchemaVersion2 = 2
    id: str = Field(default_factory=partial(new_id, "fact"))
    kind: FactKind
    text: str = Field(min_length=1)
    original_text: str | None = None  # the document's wording, kept on the user's first edit
    details: dict[str, str] = Field(default_factory=dict)
    part_of: str | None = None  # parent fact, e.g. a bullet's job or project
    proven_by: list[str] = Field(default_factory=list)  # for skills; empty means "claimed"
    evidence: list[Evidence] = Field(min_length=1)
    status: Literal["proposed", "confirmed", "rejected"] = "proposed"
    proposed_by: str = "vault"
    created_at: AwareDatetime = Field(default_factory=utc_now)
    updated_at: AwareDatetime = Field(default_factory=utc_now)

    @model_validator(mode="before")
    @classmethod
    def _upgrade_v1(cls, data: Any) -> Any:
        """Read a stored v1 fact as v2: v2 only added `original_text`, which starts empty."""
        if isinstance(data, dict) and data.get("schema_version") == 1:
            return {**data, "schema_version": 2}
        return data


class Contact(ContractModel):
    """How to reach the user. Typed or confirmed by the user, so it is not a fact."""

    name: str
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    links: dict[str, str] = Field(default_factory=dict)  # e.g. linkedin, github, portfolio


class Preferences(ContractModel):
    """What jobs the user wants and how much Rizzume may send for them."""

    schema_version: SchemaVersion1 = 1
    target_roles: list[str] = Field(default_factory=list)
    experience_levels: list[ExperienceLevel] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list)
    remote_ok: bool = True
    salary_floor_pkr_monthly: int | None = Field(default=None, ge=0)
    daily_send_cap: int = Field(default=10, ge=0)


class Profile(ContractModel):
    """Everything Rizzume knows about one user."""

    schema_version: SchemaVersion1 = 1
    user_id: str = "default"
    contact: Contact
    facts: list[Fact] = Field(default_factory=list)
    preferences: Preferences = Field(default_factory=Preferences)
    updated_at: AwareDatetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _check_fact_links(self) -> Self:
        """Fact ids must be unique, and `part_of` / `proven_by` must point at existing facts."""
        ids: set[str] = set()
        for fact in self.facts:
            if fact.id in ids:
                raise ValueError(f"duplicate fact id {fact.id}")
            ids.add(fact.id)
        for fact in self.facts:
            for linked in [fact.part_of, *fact.proven_by]:
                if linked is not None and linked not in ids:
                    raise ValueError(f"fact {fact.id} links to unknown fact {linked}")
        return self


class VaultQuestion(ContractModel):
    """A question the vault needs the user to answer before it can propose or change a fact."""

    schema_version: SchemaVersion1 = 1
    id: str = Field(default_factory=partial(new_id, "q"))
    question: str = Field(min_length=1)
    context: str
    related_fact_ids: list[str] = Field(default_factory=list)
    source_document_id: str | None = None
    status: Literal["open", "answered", "dismissed"] = "open"
    answer: str | None = None
    created_at: AwareDatetime = Field(default_factory=utc_now)
    answered_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _check_answer_matches_status(self) -> Self:
        """An answered question has an answer and a time; an open one has neither."""
        has_answer = self.answer is not None and self.answered_at is not None
        if self.status == "answered" and not has_answer:
            raise ValueError("an answered question needs answer and answered_at")
        if self.status == "open" and (self.answer is not None or self.answered_at is not None):
            raise ValueError("an open question cannot have an answer yet")
        return self
