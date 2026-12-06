"""Export the vault to a `Profile` JSON file and import one back (PV-11, V-009, D53).

Plain Python, no model. An import never trusts the file's statuses: every fact comes in as
`proposed` for the user to confirm in `vault review` (CLAUDE.md rule 3), through the same
duplicate and conflict rules as a filed proposal (D45, D47).
"""

from pathlib import Path
from typing import NamedTuple

from langgraph.store.base import BaseStore
from pydantic import ValidationError

from hirelight.components.vault.filing import add_evidence, conflict_question
from hirelight.components.vault.lock import vault_lock
from hirelight.components.vault.store import open_vault_store
from hirelight.components.vault.tools import ENTRY_KINDS, same_fact
from hirelight.config import StorageSettings
from hirelight.contracts import Contact, Fact, Preferences, Profile, new_id, utc_now
from hirelight.storage import (
    ProfileReader,
    get_contact,
    get_preferences,
    load_facts,
    load_profile,
    put_contact,
    put_fact,
    put_preferences,
)
from hirelight.storage.profile import ProfileNotFoundError


class ExportError(RuntimeError):
    """The vault holds nothing that can be exported yet."""


class BackupError(ValueError):
    """An import file that cannot be read as a profile. Nothing was stored."""


class ImportCounts(NamedTuple):
    """What an import did, for its one-line summary."""

    proposed: int
    evidence_added: int
    questions: int
    rejected_skipped: int
    contact: str  # "saved", "kept" or "differs: <fields>"
    preferences: str  # "set" or "kept"


def export_profile(
    store: BaseStore, *, confirmed_only: bool = False, user_id: str = "default"
) -> Profile:
    """The whole vault as a `Profile`: every fact of every status, or only what components see.

    Raises `ExportError` when no contact is stored, because a `Profile` needs one.
    """
    try:
        profile = load_profile(store, user_id)
    except ProfileNotFoundError as error:
        raise ExportError(
            'Nothing to export: no contact is stored yet (ingest your CV or run "vault contact")'
        ) from error
    if confirmed_only:
        return profile.model_copy(update={"facts": ProfileReader(store, user_id).facts()})
    return profile


def import_profile(
    path: Path,
    *,
    store: BaseStore | None = None,
    data_dir: Path | None = None,
    user_id: str = "default",
) -> ImportCounts:
    """Load a `Profile` file as proposals: never a confirmed fact, never an overwrite.

    Rejected facts are skipped. Each other fact gets a new id with its links remapped; the
    same text as a stored fact adds evidence; an entry that clashes with a stored one opens
    a question and its bullets go under the stored entry. The contact is saved only when
    none is stored, the preferences only when they are the defaults. Raises `BackupError`
    for a bad file and `VaultBusy` while a vault run holds the lock.
    """
    profile = _read(path)
    data_dir = data_dir or StorageSettings().hirelight_data_dir
    store = store or open_vault_store(data_dir / "hirelight.db")
    with vault_lock(data_dir):
        preferences = _import_preferences(store, user_id, profile.preferences)
        contact = _import_contact(store, user_id, profile.contact)
        return _import_facts(store, user_id, profile.facts, path.name, contact, preferences)


def _read(path: Path) -> Profile:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise BackupError(f"{path}: cannot read ({error.strerror})") from error
    try:
        return Profile.model_validate_json(text)
    except ValidationError as error:
        raise BackupError(
            f"{path}: not a profile export ({error.error_count()} problems)"
        ) from error


def _import_preferences(store: BaseStore, user_id: str, preferences: Preferences) -> str:
    stored = get_preferences(store, user_id)
    if stored is not None and stored != Preferences():
        return "kept"
    put_preferences(store, preferences, user_id)
    return "set"


def _import_contact(store: BaseStore, user_id: str, contact: Contact) -> str:
    stored = get_contact(store, user_id)
    if stored is None:
        put_contact(store, contact, user_id)
        return "saved"
    old, new = stored.model_dump(), contact.model_dump()
    differs = [name for name in new if new[name] and new[name] != old[name]]
    return f"differs: {', '.join(differs)}" if differs else "kept"


def _import_facts(
    store: BaseStore,
    user_id: str,
    facts: list[Fact],
    source: str,
    contact: str,
    preferences: str,
) -> ImportCounts:
    stored = {f.id: f for f in load_facts(store, user_id)}
    ids: dict[str, str] = {}  # file id -> stored id
    proposed = evidence_added = questions = 0
    kept = [f for f in facts if f.status != "rejected"]
    # Entries first, then skills with proof, then bullets: each link finds its new id.
    for fact in sorted(kept, key=lambda f: (f.part_of is not None, bool(f.proven_by))):
        part_of = ids.get(fact.part_of) if fact.part_of else None
        live = {i: f for i, f in stored.items() if f.status != "rejected"}
        if fact.kind in ENTRY_KINDS and part_of is None:
            question = conflict_question(
                store, user_id, fact.kind, fact.text, fact.details, fact.evidence[0], live, source
            )
            if question is not None:
                ids[fact.id] = question.related_fact_ids[0]
                questions += 1
                continue
        same = same_fact(stored.values(), fact.kind, fact.text, part_of)
        if same is not None:
            updated = same
            for evidence in fact.evidence:
                updated = add_evidence(store, user_id, updated, evidence)
            evidence_added += updated is not same
            stored[same.id], ids[fact.id] = updated, same.id
            continue
        new = fact.model_copy(
            update={
                "id": new_id("fact"),
                "status": "proposed",
                "original_text": None,
                "part_of": part_of,
                "proven_by": [ids[i] for i in fact.proven_by if i in ids],
                "created_at": utc_now(),
                "updated_at": utc_now(),
            }
        )
        put_fact(store, new, user_id)
        stored[new.id], ids[fact.id] = new, new.id
        proposed += 1
    return ImportCounts(
        proposed, evidence_added, questions, len(facts) - len(kept), contact, preferences
    )
