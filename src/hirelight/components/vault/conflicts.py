"""When a document disagrees with a stored fact: the rules code can check (V-003, D47).

Pure functions over facts and questions, no store. The vault tools use them to turn a
same-entry clash (different dates on the same job) into a question instead of a second
entry, and to never ask the same question twice. Clashes only meaning can tell (a team
project vs a solo one) are left to the agent and its conflict-check skill.
"""

import re
from collections.abc import Callable, Iterable

from hirelight.components.vault.text import SIMILAR, bare_link, same_text, similarity
from hirelight.contracts import Fact, QuestionOption, VaultQuestion

# The details compared on the same entry, by kind. Tech lists and locations are left out:
# they legitimately differ between documents.
COMPARED: dict[str, tuple[str, ...]] = {
    "experience": ("dates",),
    "education": ("dates", "cgpa"),
    "project": ("dates", "link"),
}

_MONTH = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b")
_ONGOING = re.compile(r"\b(present|current|now|ongoing)\b")


def same_date(a: str, b: str) -> bool:
    """True for the same dates written differently: "March 2025" and "Mar, 2025" agree."""

    def fold(date: str) -> str:
        return _ONGOING.sub("present", _MONTH.sub(r"\1", date.casefold()))

    return same_text(fold(a), fold(b))


def _same_link(a: str, b: str) -> bool:
    return bare_link(a) == bare_link(b)


_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def same_cgpa(a: str, b: str) -> bool:
    """True for the same grade written differently: a transcript's "3.71" and "3.71/4.00".

    The first numbers must be equal; the scales are compared only when both give one.
    """
    numbers_a, numbers_b = _NUMBER.findall(a), _NUMBER.findall(b)
    if not numbers_a or not numbers_b:
        return same_text(a, b)
    if float(numbers_a[0]) != float(numbers_b[0]):
        return False
    if len(numbers_a) > 1 and len(numbers_b) > 1:
        return float(numbers_a[1]) == float(numbers_b[1])
    return True


_EQUAL: dict[str, Callable[[str, str], bool]] = {
    "dates": same_date,
    "link": _same_link,
    "cgpa": same_cgpa,
}


_PUNCTUATION = re.compile(r"[^\w+#/]+")


def same_org(a: str, b: str) -> bool:
    """Whether two organisation names name the same place (fuzzy on bare words, >= 85)."""
    # Fuzzy on bare words, because documents shorten organisations: "PUCIT" for
    # "... Technology (PUCIT)", where the brackets would otherwise make another word.
    words_a, words_b = _PUNCTUATION.sub(" ", a), _PUNCTUATION.sub(" ", b)
    return same_text(a, b) or similarity(words_a, words_b) >= SIMILAR


def project_name(text: str, details: dict[str, str]) -> str | None:
    """A project's name: `details["name"]`, else the text before " project", else `None`."""
    if details.get("name"):
        return details["name"]
    head, found, _ = text.partition(" project")
    return head if found and head.strip() else None


def _is_same(kind: str, text: str, details: dict[str, str], entry: Fact) -> bool:
    """Whether `entry` is the entry that `text` and `details` describe."""
    stored = entry.details
    if kind == "project":
        name, known = project_name(text, details), project_name(entry.text, stored)
        return bool(name and known and same_text(name, known))
    # Role and degree are loose-exact, not fuzzy: two TA roles at one org score 92 (D47).
    key = "role" if kind == "experience" else "degree"
    return all(details.get(k) and stored.get(k) for k in ("org", key)) and (
        same_org(details["org"], stored["org"]) and same_text(details[key], stored[key])
    )


def same_entry(
    kind: str, text: str, details: dict[str, str], entries: Iterable[Fact]
) -> Fact | None:
    """The one stored entry, not rejected, that this new entry repeats; `None` if none or many.

    Code never guesses between two candidates; the agent may still ask.
    """
    if kind not in COMPARED:
        return None
    matches = [
        entry
        for entry in entries
        if entry.kind == kind
        and entry.part_of is None
        and entry.status != "rejected"
        and _is_same(kind, text, details, entry)
    ]
    return matches[0] if len(matches) == 1 else None


def differing(kind: str, stored: dict[str, str], new: dict[str, str]) -> list[tuple[str, str, str]]:
    """`(field, stored value, new value)` for each compared detail both give differently."""
    clashes = []
    for name in COMPARED.get(kind, ()):
        old, value = stored.get(name), new.get(name)
        if old and value and not _EQUAL.get(name, same_text)(old, value):
            clashes.append((name, old, value))
    return clashes


def keep_option(fact: Fact) -> QuestionOption:
    """Option 0 of a conflict: the stored fact as it is now. Choosing it changes nothing."""
    evidence = fact.evidence[0]
    return QuestionOption(
        label=f"{fact.text} (stored, {evidence.location or evidence.source_ref})",
        fact_id=fact.id,
        text=fact.text,
        details=dict(fact.details),
    )


def _new_texts(question: VaultQuestion) -> list[str]:
    return [option.text for option in question.options[1:]]


def _same_texts(a: list[str], b: list[str]) -> bool:
    return len(a) == len(b) and all(any(same_text(x, y) for y in b) for x in a)


def repeat_of(question: VaultQuestion, stored: Iterable[VaultQuestion]) -> VaultQuestion | None:
    """A stored question (any status) that `question` repeats, or `None`.

    Same related facts, and the same text or, for a conflict, the same field and new
    values. A conflict with a different new value (a third document) is not a repeat.
    """
    related = set(question.related_fact_ids)
    for known in stored:
        if set(known.related_fact_ids) != related:
            continue
        if same_text(question.question, known.question):
            return known
        if (
            question.kind == known.kind == "conflict"
            and question.field == known.field
            and _same_texts(_new_texts(question), _new_texts(known))
        ):
            return known
    return None


def is_stale(question: VaultQuestion, facts: dict[str, Fact]) -> bool:
    """True when a related fact is gone or rejected, or changed since a conflict was asked."""
    for fact_id in question.related_fact_ids:
        fact = facts.get(fact_id)
        if fact is None or fact.status == "rejected":
            return True
    if question.kind == "conflict" and question.options:
        keep = question.options[0]
        fact = facts.get(keep.fact_id)
        return fact is None or (fact.text, fact.details) != (keep.text, keep.details)
    return False
