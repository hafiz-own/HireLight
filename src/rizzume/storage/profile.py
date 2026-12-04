"""The profile in the LangGraph store: write functions for the vault, `ProfileReader` for all.

Layout, all under the user id: `(user, "profile")` holds `contact`, `preferences` and `meta`,
`(user, "facts")` one item per fact, `(user, "questions")` one item per vault question.
"""

from pathlib import Path

from langchain_core.embeddings import Embeddings
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore

from rizzume.contracts import (
    Contact,
    Fact,
    FactKind,
    Preferences,
    Profile,
    VaultQuestion,
    utc_now,
)

PROFILE = "profile"
FACTS = "facts"
QUESTIONS = "questions"
# shortcut: reads one page of results; page with `offset` if a profile ever grows past this.
MAX_ITEMS = 10_000


class ProfileNotFoundError(LookupError):
    """Raised when no profile has been saved for a user."""


class SearchUnavailableError(RuntimeError):
    """Raised when semantic search is asked of a store opened without an embeddings model."""


def _ns(user_id: str, name: str) -> tuple[str, str]:
    return (user_id, name)


# --- Writes: only the Profile vault calls these (CLAUDE.md rule 3). ---


def save_profile(store: BaseStore, profile: Profile) -> None:
    """Store a whole profile: contact, preferences and every fact."""
    namespace = _ns(profile.user_id, PROFILE)
    store.put(namespace, "contact", profile.contact.model_dump(mode="json"))
    store.put(namespace, "meta", {"updated_at": profile.updated_at.isoformat()})
    put_preferences(store, profile.preferences, profile.user_id)
    for fact in profile.facts:
        put_fact(store, fact, profile.user_id)


def put_contact(store: BaseStore, contact: Contact, user_id: str = "default") -> None:
    """Replace the user's contact. The first contact also stores default preferences.

    Contact and preferences together make a profile that `load_profile` can read.
    """
    namespace = _ns(user_id, PROFILE)
    store.put(namespace, "contact", contact.model_dump(mode="json"))
    store.put(namespace, "meta", {"updated_at": utc_now().isoformat()})
    if store.get(namespace, "preferences") is None:
        put_preferences(store, Preferences(), user_id)


def put_fact(store: BaseStore, fact: Fact, user_id: str = "default") -> None:
    """Add or replace a fact. Only confirmed facts are embedded, so proposals never need Ollama."""
    index = ["text"] if fact.status == "confirmed" else False
    store.put(_ns(user_id, FACTS), fact.id, fact.model_dump(mode="json"), index=index)


def put_preferences(store: BaseStore, preferences: Preferences, user_id: str = "default") -> None:
    """Replace the user's preferences."""
    store.put(_ns(user_id, PROFILE), "preferences", preferences.model_dump(mode="json"))


def put_question(store: BaseStore, question: VaultQuestion, user_id: str = "default") -> None:
    """Add or replace a vault question."""
    store.put(_ns(user_id, QUESTIONS), question.id, question.model_dump(mode="json"))


# --- Reads ---


def _profile_item(store: BaseStore, user_id: str, key: str) -> dict:
    item = store.get(_ns(user_id, PROFILE), key)
    if item is None:
        raise ProfileNotFoundError(f"no profile saved for user '{user_id}'")
    return item.value


def load_facts(store: BaseStore, user_id: str = "default", status: str | None = None) -> list[Fact]:
    """Every fact of the user, optionally only one status, sorted by id.

    For the vault only: other components read confirmed facts through `ProfileReader`.
    """
    filter_ = {"status": status} if status else None
    items = store.search(_ns(user_id, FACTS), filter=filter_, limit=MAX_ITEMS)
    return sorted((Fact.model_validate(item.value) for item in items), key=lambda f: f.id)


def get_contact(store: BaseStore, user_id: str = "default") -> Contact | None:
    """The user's contact, or `None` if none is stored yet."""
    item = store.get(_ns(user_id, PROFILE), "contact")
    return None if item is None else Contact.model_validate(item.value)


def get_preferences(store: BaseStore, user_id: str = "default") -> Preferences | None:
    """The user's preferences, or `None` if none are stored yet."""
    item = store.get(_ns(user_id, PROFILE), "preferences")
    return None if item is None else Preferences.model_validate(item.value)


def load_profile(store: BaseStore, user_id: str = "default") -> Profile:
    """Read the whole profile, facts of every status included (for the vault's export)."""
    return Profile(
        user_id=user_id,
        contact=Contact.model_validate(_profile_item(store, user_id, "contact")),
        preferences=Preferences.model_validate(_profile_item(store, user_id, "preferences")),
        facts=load_facts(store, user_id),
        updated_at=_profile_item(store, user_id, "meta")["updated_at"],
    )


def load_questions(
    store: BaseStore, user_id: str = "default", status: str | None = None
) -> list[VaultQuestion]:
    """Read the user's vault questions, optionally only one status, sorted by creation time."""
    filter_ = {"status": status} if status else None
    items = store.search(_ns(user_id, QUESTIONS), filter=filter_, limit=MAX_ITEMS)
    questions = [VaultQuestion.model_validate(item.value) for item in items]
    return sorted(questions, key=lambda q: q.created_at)


class ProfileReader:
    """Read-only view of a profile for every component. Returns only confirmed facts."""

    def __init__(self, store: BaseStore, user_id: str = "default") -> None:
        self._store = store
        self._user_id = user_id

    @classmethod
    def from_file(
        cls, path: Path | str, embeddings: Embeddings | None = None, dims: int = 768
    ) -> ProfileReader:
        """Read a profile JSON file (e.g. `fixtures/contracts/profile.json`) through the same API.

        The file is loaded into an in-memory store, so file and live reads share one code path.
        """
        profile = Profile.model_validate_json(Path(path).read_text())
        index = {"embed": embeddings, "dims": dims, "fields": ["text"]} if embeddings else None
        store = InMemoryStore(index=index)
        save_profile(store, profile)
        return cls(store, profile.user_id)

    def contact(self) -> Contact:
        """How to reach the user."""
        return Contact.model_validate(_profile_item(self._store, self._user_id, "contact"))

    def preferences(self) -> Preferences:
        """The user's job preferences."""
        return Preferences.model_validate(_profile_item(self._store, self._user_id, "preferences"))

    def facts(self, kind: FactKind | None = None) -> list[Fact]:
        """Confirmed facts, optionally of one kind, sorted by id."""
        confirmed = self._confirmed()
        facts = (_visible(fact, confirmed) for fact in confirmed.values())
        return [fact for fact in facts if fact and (kind is None or fact.kind == kind)]

    def fact(self, fact_id: str) -> Fact | None:
        """One confirmed fact, or `None` if it is missing or not confirmed."""
        item = self._store.get(_ns(self._user_id, FACTS), fact_id)
        if item is None or item.value["status"] != "confirmed":
            return None
        return _visible(Fact.model_validate(item.value), self._confirmed())

    def search(self, query: str, limit: int = 5) -> list[Fact]:
        """Confirmed facts ranked by how well their text matches the meaning of `query`."""
        if self._store.index_config is None:
            raise SearchUnavailableError("the store was opened without an embeddings model")
        # Filtering on status too means a stale vector can never surface a rejected fact.
        items = self._store.search(
            _ns(self._user_id, FACTS), query=query, filter={"status": "confirmed"}, limit=limit
        )
        confirmed = self._confirmed()
        facts = (_visible(Fact.model_validate(item.value), confirmed) for item in items)
        return [fact for fact in facts if fact]

    def _confirmed(self) -> dict[str, Fact]:
        """Confirmed facts that may be shown: a bullet only when its parent is confirmed too."""
        facts = {f.id: f for f in load_facts(self._store, self._user_id, status="confirmed")}
        return {i: f for i, f in facts.items() if f.part_of is None or f.part_of in facts}


def _visible(fact: Fact, confirmed: dict[str, Fact]) -> Fact | None:
    """`fact` as other components may see it: never linked to an unconfirmed fact (D46).

    A bullet whose parent is not confirmed is hidden (`vault review` shows such orphans);
    `proven_by` keeps only confirmed ids, so a skill with none left reads as claimed.
    """
    if fact.status != "confirmed" or (fact.part_of and fact.part_of not in confirmed):
        return None
    proven_by = [fact_id for fact_id in fact.proven_by if fact_id in confirmed]
    return fact if proven_by == fact.proven_by else fact.model_copy(update={"proven_by": proven_by})
