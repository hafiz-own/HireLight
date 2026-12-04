"""The vault agent's tools: the only way it can change anything (D42, CLAUDE.md rule 3).

Each tool is a thin wrapper over a `VaultRun` method, so the checks can be tested without
an agent. Every check runs in code; a refused call returns a short `Error: ...` string the
model can act on, and stores nothing. No tool can confirm or reject a fact.
"""

import re
from dataclasses import dataclass
from typing import Any, Literal, get_args

from langchain.tools import ToolRuntime, tool
from langgraph.store.base import BaseStore

from rizzume.components.vault.text import bare_link, digits, find_quote, location, normalise
from rizzume.contracts import (
    Contact,
    DocumentResult,
    Evidence,
    Fact,
    FactKind,
    IgnoredItem,
    SourceDocument,
    VaultQuestion,
    utc_now,
)
from rizzume.storage import get_contact, load_facts, put_contact, put_fact, put_question

DocumentType = Literal["cv", "other"]
FACT_KINDS: tuple[str, ...] = get_args(FactKind)


# Spacing and punctuation that layout changes between formats; `+`, `#` and `/` are kept,
# so "C", "C++", "C#" and "C/C++" stay different skills.
_LOOSE = re.compile(r"[\s.,;:!?()\[\]'\"-]+")


def _same_text(a: str, b: str) -> bool:
    """Same statement, ignoring case, spacing and punctuation (still exact, not fuzzy)."""
    return _LOOSE.sub("", normalise(a).casefold()) == _LOOSE.sub("", normalise(b).casefold())


@dataclass
class VaultRun:
    """One agent run over one document: what it reads, where it writes, what it did."""

    document: SourceDocument
    store: BaseStore
    result: DocumentResult
    user_id: str = "default"
    document_type: DocumentType | None = None

    @classmethod
    def start(
        cls,
        document: SourceDocument,
        *,
        store: BaseStore,
        user_id: str = "default",
        document_type: DocumentType | None = None,
    ) -> VaultRun:
        """A fresh run over `document` with an empty result."""
        result = DocumentResult(
            document_id=document.id,
            name=document.name,
            document_type=document_type,
            status="incomplete",  # set to complete by the pipeline when the run finishes
        )
        return cls(document, store, result, user_id, document_type)

    def _all_facts(self) -> dict[str, Fact]:
        return {fact.id: fact for fact in load_facts(self.store, self.user_id)}

    def _evidence(self, quote: str) -> Evidence | None:
        """Evidence for `quote` with the location found by code, or `None` if not in the text."""
        offset = find_quote(self.document.text, quote)
        if offset is None:
            return None
        return Evidence(
            source_type="cv" if self.document_type == "cv" else "file",
            source_ref=self.document.uri,
            location=location(self.document, offset),
            quote=quote.strip(),
        )

    def classify(self, document_type: str, reason: str) -> str:
        """Record what kind of document this is."""
        if document_type not in get_args(DocumentType):
            return "Error: document_type must be 'cv' or 'other'."
        self.document_type = document_type  # type: ignore[assignment]
        self.result.document_type = document_type  # type: ignore[assignment]
        return f"Classified as {document_type}."

    def propose_fact(
        self,
        kind: str,
        text: str,
        quote: str,
        details: dict[str, Any] | None = None,
        part_of: str | None = None,
        proven_by: list[str] | None = None,
        existing_fact_id: str | None = None,
    ) -> str:
        """Store a proposed fact, or add evidence to an existing one; reply with its id."""
        if self.document_type is None:
            return "Error: classify the document first with classify_document."
        if kind not in FACT_KINDS:
            return f"Error: kind must be one of {', '.join(FACT_KINDS)}."
        if not text.strip():
            return "Error: text is empty."
        evidence = self._evidence(quote)
        if evidence is None:
            return "Error: quote not found in the document; copy the exact words."
        facts = self._all_facts()
        if existing_fact_id is not None:
            return self._add_evidence(facts, existing_fact_id, evidence)
        unknown = [i for i in [part_of, *(proven_by or [])] if i is not None and i not in facts]
        if unknown:
            return f"Error: unknown fact id(s) {', '.join(unknown)}; use ids returned to you."
        for fact in facts.values():
            if fact.kind == kind and _same_text(fact.text, text):
                return (
                    f"Error: this fact already exists as {fact.id}; "
                    f"call again with existing_fact_id='{fact.id}' to add this evidence."
                )
        fact = Fact(
            kind=kind,  # type: ignore[arg-type]
            text=text.strip(),
            details={key: str(value) for key, value in (details or {}).items()},
            part_of=part_of,
            proven_by=proven_by or [],
            evidence=[evidence],
        )
        put_fact(self.store, fact, self.user_id)
        self.result.facts_proposed.append(fact.id)
        return _proposed(fact)

    def _add_evidence(self, facts: dict[str, Fact], fact_id: str, evidence: Evidence) -> str:
        fact = facts.get(fact_id)
        if fact is None:
            return f"Error: unknown fact id {fact_id}."
        if evidence not in fact.evidence:
            fact = fact.model_copy(
                update={"evidence": [*fact.evidence, evidence], "updated_at": utc_now()}
            )
            put_fact(self.store, fact, self.user_id)
        if fact_id not in self.result.facts_unchanged:
            self.result.facts_unchanged.append(fact_id)
        return f"{fact_id} (evidence added)"

    def find_facts(self, kind: str | None = None, query: str | None = None) -> str:
        """Existing facts of any status as `id | kind | status | text` lines."""
        needle = normalise(query or "").casefold()
        lines = [
            f"{fact.id} | {fact.kind} | {fact.status} | {fact.text}"
            for fact in self._all_facts().values()
            if (kind is None or fact.kind == kind) and needle in normalise(fact.text).casefold()
        ]
        return "\n".join(lines) or "No facts found."

    def ask_question(self, question: str, context: str, related_fact_ids: list[str]) -> str:
        """Store an open question for the user; return its id."""
        if not question.strip():
            return "Error: question is empty."
        stored = VaultQuestion(
            question=question.strip(),
            context=context,
            related_fact_ids=related_fact_ids,
            source_document_id=self.document.id,
        )
        put_question(self.store, stored, self.user_id)
        self.result.questions.append(stored.id)
        return stored.id

    def ignore(self, item: str, reason: str) -> str:
        """Record something the run chose not to remember."""
        self.result.ignored.append(IgnoredItem(item=item, reason=reason))
        return "Noted."

    def propose_contact(
        self,
        name: str,
        quote: str,
        email: str | None = None,
        phone: str | None = None,
        city: str | None = None,
        links: dict[str, str] | None = None,
    ) -> str:
        """Save the contact if none is stored; never overwrite one (D43)."""
        contact = Contact(
            name=name.strip(),
            email=email,
            phone=phone,
            city=city,
            links={key.strip().lower(): value for key, value in (links or {}).items()},
        )
        missing = self._contact_fields_not_in_text(contact, quote)
        if missing:
            return (
                f"Error: not found in the document: {', '.join(missing)}. "
                "Copy the quote exactly and leave out values that are not written there."
            )
        stored = get_contact(self.store, self.user_id)
        if stored is None:
            put_contact(self.store, contact, self.user_id)
            self.result.contact = "saved"
            return "Contact saved."
        differs = _differing_fields(stored, contact)
        if differs:
            self.result.contact = "differs"
            self.result.contact_differs = differs
            return f"A different contact is already stored; nothing changed ({', '.join(differs)})."
        self.result.contact = "unchanged"
        return "Contact unchanged."

    def _contact_fields_not_in_text(self, contact: Contact, quote: str) -> list[str]:
        """Names of contact values that do not occur in the document text."""
        text = normalise(self.document.text).casefold()
        missing = [] if find_quote(self.document.text, quote) is not None else ["quote"]
        for name, value in [
            ("name", contact.name),
            ("email", contact.email),
            ("city", contact.city),
        ]:
            if value and normalise(value).casefold() not in text:
                missing.append(name)
        if contact.phone and (
            not digits(contact.phone) or digits(contact.phone) not in digits(text)
        ):
            missing.append("phone")
        missing += [
            f"links.{key}" for key, url in contact.links.items() if bare_link(url) not in text
        ]
        return missing


def _proposed(fact: Fact) -> str:
    """The reply to a stored proposal: the id, then the start of the text it belongs to."""
    return f"{fact.id}: {fact.text[:60]}"


def _differing_fields(stored: Contact, new: Contact) -> list[str]:
    """Fields given in `new` whose values differ from `stored`, compared loosely."""
    pairs = {
        "name": (stored.name.casefold(), new.name.casefold()),
        "email": ((stored.email or "").casefold(), (new.email or "").casefold()),
        "phone": (digits(stored.phone or ""), digits(new.phone or "")),
        "city": ((stored.city or "").casefold(), (new.city or "").casefold()),
    }
    differs = [name for name, (old, value) in pairs.items() if value and old != value]
    for key, url in new.links.items():
        if bare_link(stored.links.get(key, "")) != bare_link(url):
            differs.append(f"links.{key}")
    return differs


# --- Tools: what the model sees. The docstrings are its instructions. ---


@tool
def classify_document(
    document_type: DocumentType, reason: str, runtime: ToolRuntime[VaultRun]
) -> str:
    """Say what the document is. Call this first, before any other vault tool.

    Args:
        document_type: "cv" for a CV or resume, "other" for anything else.
        reason: One short sentence on why.
    """
    return runtime.context.classify(document_type, reason)


@tool
def propose_fact(
    kind: FactKind,
    text: str,
    quote: str,
    runtime: ToolRuntime[VaultRun],
    details: dict[str, str] | None = None,
    part_of: str | None = None,
    proven_by: list[str] | None = None,
    existing_fact_id: str | None = None,
) -> str:
    """Propose one atomic, true fact about the user, backed by an exact quote.

    The user confirms facts later; you only propose. Returns `<fact id>: <start of text>`,
    so you can tell which id belongs to which entry, or an error that says what to fix.

    Args:
        kind: education, experience, project, skill, certificate, achievement,
            publication or other.
        text: The fact in one sentence, keeping the document's wording. For a bullet,
            the bullet text itself.
        quote: Exact words copied from the document that support the fact.
        details: Structured fields such as org, role, degree, location, dates, cgpa,
            tech, issuer, year, link.
        part_of: Id of the parent fact (the role or project a bullet belongs to).
        proven_by: For a skill, ids of role or project facts that use it.
        existing_fact_id: Id from find_facts when this fact is already stored; the quote
            is then added as new evidence instead of creating a duplicate.
    """
    return runtime.context.propose_fact(
        kind, text, quote, details, part_of, proven_by, existing_fact_id
    )


@tool
def find_facts(
    runtime: ToolRuntime[VaultRun], kind: FactKind | None = None, query: str | None = None
) -> str:
    """List facts already stored, to spot duplicates and conflicts before proposing.

    Args:
        kind: Only facts of this kind.
        query: Only facts whose text contains this (case-insensitive).
    """
    return runtime.context.find_facts(kind, query)


@tool
def ask_question(
    question: str,
    context: str,
    runtime: ToolRuntime[VaultRun],
    related_fact_ids: list[str] | None = None,
) -> str:
    """Ask the user something the document leaves genuinely unclear, or about a conflict.

    Use it rarely: a role with no dates, a team project with no stated part, or a
    statement that contradicts a stored fact. Never change a stored fact to resolve a
    conflict yourself.

    Args:
        question: The question, short and specific.
        context: What in the document raised it.
        related_fact_ids: Ids of the facts it concerns.
    """
    return runtime.context.ask_question(question, context, related_fact_ids or [])


@tool
def ignore_item(item: str, reason: str, runtime: ToolRuntime[VaultRun]) -> str:
    """Record a part of the document you chose not to remember, with the reason.

    Args:
        item: What was skipped, e.g. "LaTeX preamble".
        reason: Why, in a few words.
    """
    return runtime.context.ignore(item, reason)


@tool
def propose_contact(
    name: str,
    quote: str,
    runtime: ToolRuntime[VaultRun],
    email: str | None = None,
    phone: str | None = None,
    city: str | None = None,
    links: dict[str, str] | None = None,
) -> str:
    """Record the user's contact details from the document header (not as facts).

    Give only values written in the document. Every value is checked against the text.

    Args:
        name: The user's full name.
        quote: Exact words from the header.
        email: Email address.
        phone: Phone number as written.
        city: City, if stated in the header.
        links: Profile URLs by lowercase name: linkedin, github, portfolio, or another
            short name. Only URLs that appear in the document.
    """
    return runtime.context.propose_contact(name, quote, email, phone, city, links)


TOOLS = [classify_document, propose_fact, find_facts, ask_question, ignore_item, propose_contact]
