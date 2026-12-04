"""The vault agent's tools: the only way it can change anything (D42, CLAUDE.md rule 3).

Each tool is a thin wrapper over a `VaultRun` method, so the checks can be tested without
an agent. Every check runs in code; a refused call returns a short `Error: ...` string the
model can act on, and stores nothing. No tool can confirm or reject a fact.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal, get_args

from langchain.tools import ToolRuntime, tool
from langgraph.store.base import BaseStore
from pydantic import BaseModel, Field

from rizzume.components.vault.memory import (
    check_note,
    list_rules,
    pending_suggestions,
    put_suggestion,
)
from rizzume.components.vault.text import (
    bare_link,
    digits,
    find_quote,
    location,
    normalise,
    same_text,
)
from rizzume.contracts import (
    Contact,
    DocumentResult,
    Evidence,
    Fact,
    FactKind,
    IgnoredItem,
    MemorySuggestion,
    SourceDocument,
    VaultQuestion,
    utc_now,
)
from rizzume.storage import get_contact, load_facts, put_contact, put_fact, put_question

DocumentType = Literal["cv", "other"]
EntryKind = Literal["education", "experience", "project"]
FACT_KINDS: tuple[str, ...] = get_args(FactKind)
ENTRY_KINDS: tuple[str, ...] = get_args(EntryKind)


class Bullet(BaseModel):
    """One bullet of an entry, as `propose_entry` takes it."""

    text: str = Field(description="The bullet in the document's wording, as plain text.")
    quote: str = Field(description="Exact words of the bullet copied from the document.")


class SkillItem(BaseModel):
    """One item of a skills line, as `propose_skills` takes it."""

    text: str = Field(description="One item of the line, exactly as listed.")
    proven_by: list[str] = Field(
        default=[], description="Ids of entries whose tech or bullets name it."
    )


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
        """Store a proposed fact, or add evidence to the same stored one; reply with its id."""
        recorded = self._record(kind, text, quote, details, part_of, proven_by, existing_fact_id)
        return recorded if isinstance(recorded, str) else _reply(*recorded)

    def propose_entry(
        self,
        kind: str,
        text: str,
        quote: str,
        bullets: list[Bullet] | None = None,
        details: dict[str, Any] | None = None,
        existing_fact_id: str | None = None,
    ) -> str:
        """Store an entry and its bullets; code links each bullet to the entry (D45)."""
        if kind not in ENTRY_KINDS:
            return f"Error: kind must be one of {', '.join(ENTRY_KINDS)}."
        header = self._record(kind, text, quote, details, existing_fact_id=existing_fact_id)
        if isinstance(header, str):
            return header
        entry = header[0]
        lines = [_reply(*header)]
        for number, bullet in enumerate(bullets or [], start=1):
            recorded = self._record(kind, bullet.text, bullet.quote, part_of=entry.id)
            if isinstance(recorded, str):
                lines.append(f"bullet {number} refused: {recorded}")
            else:
                lines.append(_reply(*recorded))
        return "\n".join(lines)

    def propose_skills(self, category: str, quote: str, items: list[SkillItem]) -> str:
        """Store every item of one skills line as a skill fact, each checked against the line."""
        if self.document_type is None:
            return "Error: classify the document first with classify_document."
        if self._evidence(quote) is None:
            return "Error: quote not found in the document; copy the exact line."
        line = normalise(quote).casefold()
        lines = []
        for item in items:
            if normalise(item.text).casefold() not in line:
                lines.append(f'"{item.text}" refused: not in the quoted line.')
                continue
            recorded = self._record(
                "skill", item.text, quote, {"category": category}, proven_by=item.proven_by
            )
            lines.append(
                f'"{item.text}" refused: {recorded}'
                if isinstance(recorded, str)
                else _reply(*recorded)
            )
        return "\n".join(lines) or "Error: no items given."

    def _record(
        self,
        kind: str,
        text: str,
        quote: str,
        details: dict[str, Any] | None = None,
        part_of: str | None = None,
        proven_by: list[str] | None = None,
        existing_fact_id: str | None = None,
    ) -> tuple[Fact, bool] | str:
        """The one write path: check, then add evidence to the same fact or store a new one.

        Returns `(fact, evidence_added)`, or an `Error: ...` string when nothing was stored.
        """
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
        same = _same_fact(facts.values(), kind, text, part_of)
        if same is not None:
            # The same statement from another format or a rerun: one fact, more evidence (D45).
            return self._add_evidence(facts, same.id, evidence)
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
        return fact, False

    def _add_evidence(
        self, facts: dict[str, Fact], fact_id: str, evidence: Evidence
    ) -> tuple[Fact, bool] | str:
        """Add `evidence` to a stored fact (links unchanged); count it as unchanged."""
        fact = facts.get(fact_id)
        if fact is None:
            return f"Error: unknown fact id {fact_id}."
        if evidence not in fact.evidence:
            fact = fact.model_copy(
                update={"evidence": [*fact.evidence, evidence], "updated_at": utc_now()}
            )
            put_fact(self.store, fact, self.user_id)
        if fact_id not in self.result.facts_unchanged and fact_id not in self.result.facts_proposed:
            self.result.facts_unchanged.append(fact_id)
        return fact, True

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

    def suggest_memory(self, note: str, reason: str) -> str:
        """Store a pending rule suggestion for the user; never writes the rules itself."""
        note = " ".join(note.split())
        pending = pending_suggestions(user_id=self.user_id, store=self.store)
        if any(same_text(note, suggestion.note) for suggestion in pending):
            return "Already suggested; the user will decide."
        problem = check_note(note, list_rules(user_id=self.user_id, store=self.store))
        if problem:
            return f"Error: {problem}."
        suggestion = MemorySuggestion(note=note, reason=reason, source_document_id=self.document.id)
        put_suggestion(self.store, suggestion, self.user_id)
        self.result.memory_suggestions.append(suggestion.id)
        return f"{suggestion.id}: suggestion saved for the user"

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


def _reply(fact: Fact, evidence_added: bool) -> str:
    """One reply line: the id, then the start of the text, so ids are easy to tell apart."""
    return f"{fact.id}: {fact.text[:60]}" + (" (evidence added)" if evidence_added else "")


def _same_fact(facts: Iterable[Fact], kind: str, text: str, part_of: str | None) -> Fact | None:
    """A stored fact of the same kind and parent whose text (or pre-edit text) is the same."""
    return next(
        (
            fact
            for fact in facts
            if fact.kind == kind
            and fact.part_of == part_of
            and any(same_text(known, text) for known in (fact.text, fact.original_text) if known)
        ),
        None,
    )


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
        existing_fact_id: Id from find_facts when this fact is already stored under
            other wording; the quote is then added as new evidence.
    """
    return runtime.context.propose_fact(
        kind, text, quote, details, part_of, proven_by, existing_fact_id
    )


@tool
def propose_entry(
    kind: EntryKind,
    text: str,
    quote: str,
    runtime: ToolRuntime[VaultRun],
    bullets: list[Bullet] | None = None,
    details: dict[str, str] | None = None,
    existing_fact_id: str | None = None,
) -> str:
    """Propose one education, experience or project entry and all its bullets in one call.

    Code links each bullet to the entry. A fact already stored with the same text gets
    this quote as new evidence instead of a duplicate. Returns one line per stored fact,
    `<id>: <start of text>`, and names any bullet that was refused and why.

    Args:
        kind: education, experience or project.
        text: The entry in one line: role or degree, organisation, place, dates as written.
        quote: Exact words of the entry's heading copied from the document.
        bullets: The entry's bullets, in order.
        details: org, role or degree, location, dates, cgpa, tech, link.
        existing_fact_id: Id from find_facts when this entry is already stored.
    """
    return runtime.context.propose_entry(kind, text, quote, bullets, details, existing_fact_id)


@tool
def propose_skills(
    category: str, quote: str, items: list[SkillItem], runtime: ToolRuntime[VaultRun]
) -> str:
    """Propose every item of one skills line as a skill fact, in one call.

    Each item must occur in the quote. A skill already stored with the same text gets this
    quote as new evidence. Returns `<id>: <skill>` per item, or the items refused and why.

    Args:
        category: The line's heading, e.g. "Languages".
        quote: The whole skills line copied exactly from the document.
        items: Every item of the line.
    """
    return runtime.context.propose_skills(category, quote, items)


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


@tool
def suggest_memory(note: str, reason: str, runtime: ToolRuntime[VaultRun]) -> str:
    """Suggest a standing rule for how to read future documents; the user decides.

    Only for how to work (what not to propose, how to word facts), never a fact about
    the user. Suggest one only when the document or the user's rules clearly call for it.

    Args:
        note: The rule, one short sentence.
        reason: Why it would help.
    """
    return runtime.context.suggest_memory(note, reason)


TOOLS = [
    classify_document,
    propose_entry,
    propose_skills,
    propose_fact,
    find_facts,
    ask_question,
    ignore_item,
    propose_contact,
    suggest_memory,
]
