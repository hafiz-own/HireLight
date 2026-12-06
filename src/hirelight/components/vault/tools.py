"""The vault agent's tools: the only way it can change anything (D42, CLAUDE.md rule 3).

Each tool is a thin wrapper over a `VaultRun` method, so the checks can be tested without
an agent. Every check runs in code; a refused call returns a short `Error: ...` string the
model can act on, and stores nothing. No tool can confirm or reject a fact.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Literal, get_args

from langchain.tools import ToolRuntime, tool
from langgraph.store.base import BaseStore
from pydantic import BaseModel, Field

from hirelight.components.vault import conflicts
from hirelight.components.vault.memory import (
    check_note,
    list_rules,
    pending_suggestions,
    put_suggestion,
)
from hirelight.components.vault.text import (
    SIMILAR,
    bare_link,
    digits,
    find_quote,
    location,
    normalise,
    repo_at,
    same_text,
    similarity,
)
from hirelight.contracts import (
    Contact,
    DocumentResult,
    DocumentType,
    Evidence,
    Fact,
    FactKind,
    FileDocumentType,
    IgnoredItem,
    MemorySuggestion,
    QuestionOption,
    SourceDocument,
    VaultQuestion,
    utc_now,
)
from hirelight.storage import (
    delete_fact,
    get_contact,
    load_facts,
    load_questions,
    put_contact,
    put_fact,
    put_question,
)

QuestionKind = Literal["conflict", "ambiguity"]
EntryKind = Literal["education", "experience", "project"]
FACT_KINDS: tuple[str, ...] = get_args(FactKind)
# Documents issued to a named person: whose they are is checked in code (V-004, D48).
ISSUED_TYPES = ("certificate", "transcript")
HolderMatch = Literal["user", "partial", "other", "unknown"]
NOT_USERS = "Error: this document is not the user's; nothing is recorded from it. Finish now."
_INTERESTS = re.compile(r"\binterests?\b|\bhobb(y|ies)\b", re.IGNORECASE)
# The details an entry needs so the conflict guard and pointers can match it (D53).
REQUIRED = {"experience": "role", "education": "degree"}
_WORD = re.compile(r"[a-z0-9+#]+")
_NAME_SPLIT = re.compile(r"[\s.,-]+")
_TITLES = frozenset({"mr", "ms", "mrs", "dr"})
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


class NewValue(BaseModel):
    """What the document says instead of a stored fact: one option of a conflict."""

    # No field descriptions: the names and the tool docstring say it, and every schema
    # token is resent on each turn (D45).
    fact_id: str
    text: str
    quote: str
    details: dict[str, str] | None = None


@dataclass
class Conflict:
    """A new entry that repeats a stored one with a different detail: a question, not a fact."""

    stored: Fact  # the stored entry; the new entry's bullets go under it
    reply: str


Recorded = tuple[Fact, bool] | Conflict | str


@dataclass
class VaultRun:
    """One agent run over one document: what it reads, where it writes, what it did."""

    document: SourceDocument
    store: BaseStore
    result: DocumentResult
    user_id: str = "default"
    document_type: DocumentType | None = None
    # New values offered in this run's open questions, text -> question id (V-003): the
    # agent may not also propose them, so review never shows two versions.
    option_texts: dict[str, str] = field(default_factory=dict)
    # Pointers already given (D52 part G, D53): the same call again goes through.
    pointers: set[tuple[str, frozenset[str]]] = field(default_factory=set)
    # Set when the holder's name shares no word with the user's (V-004): nothing is recorded.
    not_users: bool = False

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
        source_type, source_ref = "file", self.document.uri
        if self.document_type == "cv":
            source_type = "cv"
        elif self.document_type == "github":
            # The repo's own URL, so the user can open what the quote came from (V-005).
            source_type = "github"
            source_ref = f"https://github.com/{repo_at(self.document.text, offset)}"
        return Evidence(
            source_type=source_type,
            source_ref=source_ref,
            location=location(self.document, offset),
            quote=quote.strip(),
        )

    def classify(self, document_type: str, reason: str, holder_name: str | None = None) -> str:
        """Record what kind of document this is and, if issued to someone, whether to the user."""
        if self.document_type == "github":  # set by code; the agent never changes it
            return "Error: this is a GitHub batch; it needs no classifying."
        types = get_args(FileDocumentType)
        holder = (holder_name or "").strip()
        if document_type not in types:
            return f"Error: document_type must be one of {', '.join(types)}."
        if document_type in ISSUED_TYPES and not holder:
            return f"Error: a {document_type} needs holder_name, the name it is issued to."
        self.document_type = document_type  # type: ignore[assignment]
        self.result.document_type = document_type  # type: ignore[assignment]
        done = f"Classified as {document_type}"
        if document_type not in ISSUED_TYPES:
            return f"{done}."
        contact = get_contact(self.store, self.user_id)
        stored = contact.name if contact else ""
        match = holder_match(holder, stored)
        if match == "user":
            return f"{done}; issued to the user."
        if match == "partial":
            return (
                f"{done}; the name only partly matches the user's ({stored}). Unless a user "
                "rule says this name is theirs, ask one ambiguity question whether it is the "
                "user. Then record the document as usual."
            )
        if match == "unknown":
            return (
                f"{done}; no name is stored to compare with. Ask one ambiguity question "
                "whether this is the user's, then record the document as usual."
            )
        self.not_users = True
        reason_line = f"issued to {holder}, not the user ({stored})"
        self.result.ignored.append(IgnoredItem(item="whole document", reason=reason_line))
        return f"{done}; {reason_line}. Nothing is recorded from it. Finish now."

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
        return _line(self._record(kind, text, quote, details, part_of, proven_by, existing_fact_id))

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
        header = self._record(
            kind, text, quote, details, existing_fact_id=existing_fact_id, entry=True
        )
        if isinstance(header, str):
            return header
        # A conflicting header is not stored; its bullets go under the stored entry (D46).
        entry = header.stored if isinstance(header, Conflict) else header[0]
        lines = [_line(header)]
        for number, bullet in enumerate(bullets or [], start=1):
            recorded = self._record(kind, bullet.text, bullet.quote, part_of=entry.id)
            prefix = f"bullet {number} refused: " if isinstance(recorded, str) else ""
            lines.append(prefix + _line(recorded))
        return "\n".join(lines)

    def propose_skills(self, category: str, quote: str, items: list[SkillItem]) -> str:
        """Store every item of one skills line as a skill fact, each checked against the line."""
        if self.not_users:
            return NOT_USERS
        if self.document_type is None:
            return "Error: classify the document first with classify_document."
        if self._evidence(quote) is None:
            return "Error: quote not found in the document; copy the exact line."
        line = normalise(quote).casefold()
        # The model made skills of the interests line in 6 of 12 live runs (D52).
        if _INTERESTS.search(f"{category} {line}"):
            return (
                "Error: an interests or hobbies line is not a skills line. Propose it as one "
                "`other` fact with propose_fact."
            )
        lines = []
        for item in items:
            if normalise(item.text).casefold() not in line:
                lines.append(f'"{item.text}" refused: not in the quoted line.')
                continue
            recorded = self._record(
                "skill", item.text, quote, {"category": category}, proven_by=item.proven_by
            )
            prefix = f'"{item.text}" refused: ' if isinstance(recorded, str) else ""
            lines.append(prefix + _line(recorded))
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
        entry: bool = False,
    ) -> Recorded:
        """The one write path: check, then add evidence to the same fact or store a new one.

        `entry` marks a `propose_entry` header, which must name its organisation and role.

        Returns `(fact, evidence_added)`; a `Conflict` when a new entry repeats a stored one
        with a different detail (a question is filed instead); or an `Error: ...` string
        when nothing was stored.
        """
        if self.not_users:
            return NOT_USERS
        if self.document_type is None:
            return "Error: classify the document first with classify_document."
        if kind not in FACT_KINDS:
            return f"Error: kind must be one of {', '.join(FACT_KINDS)}."
        if not text.strip():
            return "Error: text is empty."
        evidence = self._evidence(quote)
        if evidence is None:
            return "Error: quote not found in the document; copy the exact words."
        if entry and kind in REQUIRED and existing_fact_id is None:
            need = ("org", REQUIRED[kind])
            if not all(str((details or {}).get(key, "")).strip() for key in need):
                # Without them no guard can tell a repeat from a new entry (live V-009, D53).
                # shortcut: propose_fact can still store a bare top-level entry; the skills
                # send entries through propose_entry, so check there if a live run shows one.
                return f"Error: an {kind} entry needs details.org and details.{need[1]}."
        facts = self._all_facts()
        if kind in ENTRY_KINDS and part_of is None:
            conflict = self._guard(kind, text, details or {}, evidence, facts, existing_fact_id)
            if conflict is not None:
                return conflict
        if kind == "project" and part_of is None and existing_fact_id is None:
            variant = self._variant_of(text, details or {}, facts)
            if variant is not None:
                return (
                    f'Error: this looks like {variant.id} ("{variant.text[:60]}"), a stored '
                    f"project whose name this one contains. If it is a copy or port of it, pass "
                    f"existing_fact_id={variant.id} to add evidence, or call ignore_item. If it "
                    "is a different project, call propose_entry again unchanged."
                )
        if kind in ("experience", "education") and part_of is None and existing_fact_id is None:
            like = self._same_org_entry(kind, text, details or {}, facts)
            if like is not None:
                what = "role" if kind == "experience" else "degree"
                return (
                    f'Error: this looks like {like.id} ("{like.text[:60]}"), a stored {kind} at '
                    f"the same organisation. If it is the same {what} worded differently, pass "
                    f"existing_fact_id={like.id} to add evidence, or call ask_question if a "
                    f"detail differs. If it is a different {what}, call propose_entry again "
                    "unchanged."
                )
        asked = next((q for t, q in self.option_texts.items() if same_text(t, text)), None)
        if asked is not None:
            return f"Error: already in question {asked}; the user will choose."
        if existing_fact_id is not None:
            return self._add_evidence(facts, existing_fact_id, evidence)
        unknown = [i for i in [part_of, *(proven_by or [])] if i is not None and i not in facts]
        if unknown:
            return f"Error: unknown fact id(s) {', '.join(unknown)}; use ids returned to you."
        same = same_fact(facts.values(), kind, text, part_of)
        if same is not None:
            # The same statement from another format or a rerun: one fact, more evidence (D45).
            return self._add_evidence(facts, same.id, evidence, proven_by)
        like = _similar_bullet(facts.values(), kind, text, part_of)
        if like is not None:
            # Code never merges on a fuzzy match (D46): it points, and the agent decides.
            return (
                f'Error: this looks like {like.id} ("{like.text[:60]}"). If it is the same '
                f"fact, pass existing_fact_id={like.id}; if it states a different value, "
                "call ask_question instead."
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
        return fact, False

    def _variant_of(
        self, text: str, details: dict[str, Any], facts: dict[str, Fact]
    ) -> Fact | None:
        """A stored project whose 2+ word name this new entry's name contains, once per run.

        Live V-008: the repo "Dots_and_boxes_CLI" became a second entry next to the CV's
        "Dots and Boxes" (D52 part G). Code only points, like the similar-bullet rule; the
        same call again goes through, so a different project can still be stored.
        """
        words = _words(str(details.get("name") or text))
        for fact in facts.values():
            if fact.kind != "project" or fact.part_of is not None or fact.status == "rejected":
                continue
            name = _words(str(fact.details.get("name") or fact.text.split(" project")[0]))
            key = (fact.id, frozenset(words))
            if len(name) >= 2 and name < words and key not in self.pointers:
                self.pointers.add(key)
                return fact
        return None

    def _same_org_entry(
        self, kind: str, text: str, details: dict[str, Any], facts: dict[str, Fact]
    ) -> Fact | None:
        """The one stored entry of `kind` at this organisation, once per run (D53).

        A live V-008 note stored "Programming Fundamentals Teacher at Al-Hadi" next to the
        CV's "Computer Science Instructor at Al-Hadi": `same_entry` matches org and role, so a
        reworded role got through. Two entries at the org give no pointer (never guess), nor
        does an entry this run stored.
        """
        org = str(details.get("org") or "")
        if not org or conflicts.same_entry(kind, text, details, facts.values()) is not None:
            return None  # an exact repeat is the guard's and the duplicate check's case
        matches = [
            fact
            for fact in facts.values()
            if fact.kind == kind
            and fact.part_of is None
            and fact.status != "rejected"
            and fact.details.get("org")
            and conflicts.same_org(org, fact.details["org"])
        ]
        # One document listing two roles at one org (the PUCIT TA roles) is not a repeat.
        if any(fact.id in self.result.facts_proposed for fact in matches):
            return None
        if len(matches) != 1:
            return None
        key = (matches[0].id, _words(text))
        if key in self.pointers:
            return None
        self.pointers.add(key)
        return matches[0]

    def _add_evidence(
        self,
        facts: dict[str, Fact],
        fact_id: str,
        evidence: Evidence,
        proven_by: list[str] | None = None,
    ) -> tuple[Fact, bool] | str:
        """Add `evidence` to a stored fact; count it as unchanged.

        `proven_by` links only grow, and only to facts not rejected (V-005): a skill on the
        CV can then be proven by a project found later.
        """
        fact = facts.get(fact_id)
        if fact is None:
            return f"Error: unknown fact id {fact_id}."
        links = [
            i
            for i in proven_by or []
            if i not in fact.proven_by and i != fact_id and facts[i].status != "rejected"
        ]
        if evidence not in fact.evidence or links:
            evidence_list = fact.evidence + ([] if evidence in fact.evidence else [evidence])
            fact = fact.model_copy(
                update={
                    "evidence": evidence_list,
                    "proven_by": [*fact.proven_by, *links],
                    "updated_at": utc_now(),
                }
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

    def _guard(
        self,
        kind: str,
        text: str,
        details: dict[str, Any],
        evidence: Evidence,
        facts: dict[str, Fact],
        existing_fact_id: str | None,
    ) -> Conflict | None:
        """File a question per differing detail when this entry repeats a stored one (D47)."""
        details = {key: str(value) for key, value in details.items()}
        if existing_fact_id is not None:
            stored = facts.get(existing_fact_id)
            if (
                stored is None
                or stored.kind != kind
                or stored.part_of
                or stored.status == "rejected"
            ):
                return None  # the evidence path reports a bad id as before
        else:
            stored = conflicts.same_entry(kind, text, details, facts.values())
        if stored is None:
            return None
        lines = []
        for name, old, new in conflicts.differing(kind, stored.details, details):
            question = VaultQuestion(
                kind="conflict",
                question=f'The {name} differ: stored "{old}", {self.document.name} says "{new}". '
                "Which is right?",
                context=f"{self.document.name}, {evidence.location or 'text'}: {evidence.quote}",
                related_fact_ids=[stored.id],
                field=name,
                options=[
                    conflicts.keep_option(stored),
                    self._option(text, {**stored.details, name: new}, stored.id, evidence),
                ],
                source_document_id=self.document.id,
            )
            filed, new_question = self._file_question(question)
            lines.append(
                f'Conflict: {stored.id} has {name} "{old}", the document says "{new}". '
                f"Question {filed.id} filed for the user; bullets go under {stored.id}."
                if new_question
                else _already(filed)
            )
        return Conflict(stored, "\n".join(lines)) if lines else None

    def _option(
        self, text: str, details: dict[str, str], fact_id: str, evidence: Evidence
    ) -> QuestionOption:
        """An option with what this document says, labelled with where it says it."""
        where = f", {evidence.location}" if evidence.location else ""
        return QuestionOption(
            label=f"{text.strip()} ({self.document.name}{where})",
            fact_id=fact_id,
            text=text.strip(),
            details=details,
            evidence=evidence,
        )

    def _file_question(self, question: VaultQuestion) -> tuple[VaultQuestion, bool]:
        """Store `question` unless it repeats a stored one; `(question, stored now)`."""
        known = conflicts.repeat_of(question, load_questions(self.store, self.user_id))
        filed = known or question
        if known is None:
            put_question(self.store, question, self.user_id)
            self.result.questions.append(question.id)
        if filed.status == "open":
            for option in filed.options[1:]:
                self.option_texts[option.text] = filed.id
        return filed, known is None

    def _withdraw_repeats(self, question: VaultQuestion) -> str:
        """Remove facts this run proposed whose text a question now offers as an option.

        The agent sometimes proposes a value and then asks about it (D52 part D); the value
        must wait in the question only. Facts from earlier documents are never touched, nor
        an entry with bullets under it.
        """
        offered = [option.text for option in question.options[1:]]
        facts = self._all_facts()
        withdrawn = [
            fact_id
            for fact_id in self.result.facts_proposed
            if (fact := facts.get(fact_id)) is not None
            and fact.status == "proposed"
            and any(same_text(fact.text, text) for text in offered)
            and not any(other.part_of == fact_id for other in facts.values())
        ]
        for fact_id in withdrawn:
            delete_fact(self.store, fact_id, self.user_id)
            self.result.facts_proposed.remove(fact_id)
        if not withdrawn:
            return ""
        return f" (withdrew {', '.join(withdrawn)}: its value now waits in this question)"

    def ask_question(
        self,
        question: str,
        context: str,
        related_fact_ids: list[str],
        kind: str = "ambiguity",
        options: list[NewValue] | None = None,
    ) -> str:
        """Store an open question for the user; return its id. A conflict needs options."""
        if not question.strip():
            return "Error: question is empty."
        if kind not in get_args(QuestionKind):
            return "Error: kind must be 'conflict' or 'ambiguity'."
        if kind == "ambiguity" and options:
            return "Error: only a conflict has options."
        built: list[QuestionOption] = []
        related = list(related_fact_ids)
        if kind == "conflict":
            built_or_error = self._conflict_options(options or [])
            if isinstance(built_or_error, str):
                return built_or_error
            built = built_or_error
            related += [built[0].fact_id] if built[0].fact_id not in related else []
        filed, new_question = self._file_question(
            VaultQuestion(
                kind=kind,  # type: ignore[arg-type]
                question=question.strip(),
                context=context,
                related_fact_ids=related,
                options=built,
                source_document_id=self.document.id,
            )
        )
        if not new_question:
            return _already(filed)
        return filed.id + self._withdraw_repeats(filed)

    def _conflict_options(self, options: list[NewValue]) -> list[QuestionOption] | str:
        """Option 0 keeps the stored fact; one option per new value, each quote checked."""
        if not options:
            return "Error: a conflict needs options: what the document says instead."
        if len({option.fact_id for option in options}) != 1:
            return "Error: every option must name the same stored fact."
        stored = self._all_facts().get(options[0].fact_id)
        if stored is None or stored.status == "rejected":
            return f"Error: unknown or rejected fact id {options[0].fact_id}."
        built = [conflicts.keep_option(stored)]
        for option in options:
            if not option.text.strip():
                return "Error: an option's text is empty."
            evidence = self._evidence(option.quote)
            if evidence is None:
                return "Error: an option's quote is not in the document; copy the exact words."
            details = stored.details if option.details is None else option.details
            built.append(self._option(option.text, dict(details), stored.id, evidence))
        return built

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
        if self.not_users:
            return NOT_USERS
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
        # A bare handle ("LinkedIn: jsmith") occurs in the text but is not a link (D52).
        missing += [
            f"links.{key} (not a URL)"
            for key, url in contact.links.items()
            if "." not in bare_link(url).split("/")[0]
        ]
        return missing


def _words(name: str) -> frozenset[str]:
    """Lowercase word tokens of a name; underscores and dashes split words."""
    return frozenset(_WORD.findall(name.casefold().replace("_", " ")))


def _name_words(name: str) -> set[str]:
    words = (word for word in _NAME_SPLIT.split(name.casefold()) if len(word) > 1)
    return {word for word in words if word not in _TITLES}


def holder_match(holder: str, stored: str) -> HolderMatch:
    """Whether a document issued to `holder` is the user's, whose stored name is `stored`.

    By words, so "HAFIZ MUHAMMAD OWN MUSTAFVI" is "Hafiz Own" (one name holds the other),
    "Hafiz Muhammad Mustafvi" only partly matches, and "Ayesha Khan" is someone else.
    """
    holder_words, stored_words = _name_words(holder), _name_words(stored)
    if not stored_words:
        return "unknown"
    if holder_words and (holder_words <= stored_words or stored_words <= holder_words):
        return "user"
    return "partial" if holder_words & stored_words else "other"


def _line(recorded: Recorded) -> str:
    """The reply for one `_record` outcome."""
    if isinstance(recorded, str):
        return recorded
    if isinstance(recorded, Conflict):
        return recorded.reply
    return _reply(*recorded)


def _already(question: VaultQuestion) -> str:
    return f"Already asked ({question.id}, {question.status}); nothing stored."


def _reply(fact: Fact, evidence_added: bool) -> str:
    """One reply line: the id, then the start of the text, so ids are easy to tell apart."""
    return f"{fact.id}: {fact.text[:60]}" + (" (evidence added)" if evidence_added else "")


def same_fact(facts: Iterable[Fact], kind: str, text: str, part_of: str | None) -> Fact | None:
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


def _similar_bullet(
    facts: Iterable[Fact], kind: str, text: str, part_of: str | None
) -> Fact | None:
    """The most similar live bullet under the same entry, if it scores >= `SIMILAR` (V-003).

    Distinct bullets of bitbyte's CV score at most 54 against each other, while the same
    bullet restated in other words scores 85 or more (notes/2026-12-04_v003_live_eval).
    """
    if part_of is None:
        return None
    siblings = [
        fact
        for fact in facts
        if fact.part_of == part_of and fact.kind == kind and fact.status != "rejected"
    ]
    best = max(siblings, key=lambda fact: similarity(text, fact.text), default=None)
    return best if best is not None and similarity(text, best.text) >= SIMILAR else None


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
    document_type: FileDocumentType,
    reason: str,
    runtime: ToolRuntime[VaultRun],
    holder_name: str | None = None,
) -> str:
    """Say what the document is. Call this first, before any other vault tool.

    Args:
        document_type: "cv" a CV or resume; "certificate" a certificate or award issued to
            a named person; "transcript" a result card or grade sheet; "project_doc" a
            write-up of a project; "notes" the user's own notes about themselves; "other"
            anything else, including notes not about the user.
        reason: One short sentence on why.
        holder_name: For a certificate or transcript, the name it is issued to, as printed.
    """
    return runtime.context.classify(document_type, reason, holder_name)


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
        details: org and role (experience) or org and degree (education) are required;
            also location, dates, cgpa, tech, link.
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
    kind: QuestionKind = "ambiguity",
    related_fact_ids: list[str] | None = None,
    options: list[NewValue] | None = None,
) -> str:
    """Ask the user about a conflict with a stored fact, or something genuinely unclear.

    Use it rarely. For a conflict, give what the document says as options and do not
    also propose it; the user picks. Never change a stored fact yourself.

    Args:
        question: The question, short and specific.
        context: What in the document raised it.
        kind: "conflict" (contradicts a stored fact) or "ambiguity" (unclear, no options).
        related_fact_ids: Ids of the facts it concerns.
        options: For a conflict: the stored fact's id, the document's version as text,
            its exact quote, and its details.
    """
    return runtime.context.ask_question(
        question, context, related_fact_ids or [], kind, options or []
    )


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
