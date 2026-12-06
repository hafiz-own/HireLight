"""The user's verified memory: facts with evidence, contact, preferences and vault questions."""

from functools import partial
from typing import Any, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from hirelight.contracts.base import (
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


class FactHit(ContractModel):
    """One search result: a confirmed fact and how well it matched the query (V-007)."""

    schema_version: SchemaVersion1 = 1
    fact: Fact
    score: float  # vector similarity plus the skill boost; higher is better


class Contact(ContractModel):
    """How to reach the user. Typed or confirmed by the user, so it is not a fact."""

    name: str
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    links: dict[str, str] = Field(default_factory=dict)  # e.g. linkedin, github, portfolio


class Preferences(ContractModel):
    """What jobs the user wants and how much HireLight may send for them."""

    schema_version: SchemaVersion1 = 1
    target_roles: list[str] = Field(default_factory=list)
    experience_levels: list[ExperienceLevel] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list)
    remote_ok: bool = True
    salary_floor_pkr_monthly: int | None = Field(default=None, ge=0)
    daily_send_cap: int = Field(default=10, ge=0)


class Profile(ContractModel):
    """Everything HireLight knows about one user."""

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


class QuestionOption(ContractModel):
    """One possible answer to a conflict: the related fact as it would read after it."""

    label: str  # what the user reads, e.g. "Jan 2026 - Present (stored, line 140)"
    fact_id: str  # the fact this option sets
    text: str = Field(min_length=1)  # the fact's whole text after choosing this option
    details: dict[str, str] = Field(default_factory=dict)  # the fact's whole details after it
    evidence: Evidence | None = None  # where this value comes from; None for "keep stored"


class VaultQuestion(ContractModel):
    """A question the vault needs the user to answer before it can propose or change a fact.

    A conflict lists options; option 0 keeps the stored fact as it was when the question
    was asked (V-003, D47).
    """

    schema_version: SchemaVersion2 = 2
    id: str = Field(default_factory=partial(new_id, "q"))
    kind: Literal["conflict", "ambiguity"] = "ambiguity"
    question: str = Field(min_length=1)
    context: str
    related_fact_ids: list[str] = Field(default_factory=list)
    field: str | None = None  # for a conflict found by code, the detail that differs
    options: list[QuestionOption] = Field(default_factory=list)
    source_document_id: str | None = None
    status: Literal["open", "answered", "dismissed"] = "open"
    answer: str | None = None  # the typed answer, or the chosen option's label
    chosen_option: int | None = None  # index into options when the user picked one
    dismiss_reason: str | None = None
    created_at: AwareDatetime = Field(default_factory=utc_now)
    answered_at: AwareDatetime | None = None  # when it was answered or dismissed

    @model_validator(mode="before")
    @classmethod
    def _upgrade_v1(cls, data: Any) -> Any:
        """Read a stored v1 question as v2: an ambiguity question with no options."""
        if isinstance(data, dict) and data.get("schema_version") == 1:
            return {**data, "schema_version": 2}
        return data

    @model_validator(mode="after")
    def _check_status(self) -> Self:
        """The fields that go with each status, and the shape of a conflict's options."""
        if self.kind == "conflict" and len(self.options) < 2:
            raise ValueError("a conflict question needs at least two options")
        if self.chosen_option is not None and not 0 <= self.chosen_option < len(self.options):
            raise ValueError("chosen_option is not one of the options")
        decided = (self.answer, self.chosen_option, self.answered_at, self.dismiss_reason)
        if self.status == "open" and any(value is not None for value in decided):
            raise ValueError("an open question cannot have an answer yet")
        if self.status == "answered" and (self.answer is None or self.answered_at is None):
            raise ValueError("an answered question needs answer and answered_at")
        if self.status == "dismissed" and (self.answered_at is None or self.answer is not None):
            raise ValueError("a dismissed question needs answered_at and has no answer")
        return self
