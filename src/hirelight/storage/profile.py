"""The profile in the LangGraph store: write functions for the vault, `ProfileReader` for all.

Layout, all under the user id: `(user, "profile")` holds `contact`, `preferences` and `meta`,
`(user, "facts")` one item per fact, `(user, "questions")` one item per vault question.

A confirmed fact's item also holds two store-only keys (V-007, D51): `search_text`, the
text that is embedded (the fact, its parent entry, the tech and, for a GitHub repo, its name,
V-011), and `embedded`, true once its vector is stored. Reads drop both, so they never
leave this module.
"""

import logging
import re
from pathlib import Path
from typing import NamedTuple

from langchain.messages import HumanMessage, SystemMessage
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langgraph.store.base import BaseStore, Item
from langgraph.store.memory import InMemoryStore
from pydantic import BaseModel, Field
from rapidfuzz.distance import OSA

from hirelight.contracts import (
    Contact,
    Fact,
    FactHit,
    FactKind,
    Preferences,
    Profile,
    VaultQuestion,
    utc_now,
)
from hirelight.llm import get_chat_model, track_usage

logger = logging.getLogger(__name__)

PROFILE = "profile"
FACTS = "facts"
QUESTIONS = "questions"
# shortcut: reads one page of results; page with `offset` if a profile ever grows past this.
MAX_ITEMS = 10_000
STORE_ONLY = ("search_text", "embedded")
ENTRY_KINDS = ("education", "experience", "project")
# Each query term naming a fact's skill or tech adds this, capped (D51 part B).
SKILL_BOOST = 0.05
MAX_BOOST = 0.15
# Each query word found in a fact's search text adds this, capped (V-011, D57: measured on
# bitbyte's 162 facts, where 0.10 left "dotfiles" ahead by only 0.03).
WORD_BOOST = 0.15
MAX_WORD_BOOST = 0.30
# A top hit holding no query word and less similar than this is "no close match" (D57: the
# most similar absent topic measured was "photoshop", 0.683).
WEAK_SIMILARITY = 0.70
# Words a query may hold that say nothing about the subject.
STOP_WORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "job",
        "role",
        "roles",
        "work",
        "developer",
        "engineer",
        "experience",
        "project",
        "projects",
    }
)
# A typo is matched only in words this long, so "react" never turns into "reach" (D57).
TYPO_MIN_LETTERS = 6
GITHUB_REPO = re.compile(r"https?://github\.com/[^/\s]+/([^/\s#?]+)")
RERANK_PROMPT = (
    "You rank facts about a job seeker for a search. Order the facts by how relevant each "
    "is to the query, most relevant first, and return their ids. Use only the ids given."
)


class ProfileNotFoundError(LookupError):
    """Raised when no profile has been saved for a user."""


class SearchUnavailableError(RuntimeError):
    """Raised when semantic search cannot run: no embeddings model, or it is unreachable."""


class ReindexCounts(NamedTuple):
    """What `reindex_facts` did."""

    embedded: int
    up_to_date: int
    failed: int


class RerankOrder(BaseModel):
    """The given fact ids, most relevant to the query first."""

    ids: list[str] = Field(description="Fact ids, most relevant first; only ids given.")


def _ns(user_id: str, name: str) -> tuple[str, str]:
    return (user_id, name)


# --- Writes: only the Profile vault calls these (CLAUDE.md rule 3). ---


def save_profile(store: BaseStore, profile: Profile) -> None:
    """Store a whole profile: contact, preferences and every fact."""
    namespace = _ns(profile.user_id, PROFILE)
    store.put(namespace, "contact", profile.contact.model_dump(mode="json"))
    store.put(namespace, "meta", {"updated_at": profile.updated_at.isoformat()})
    put_preferences(store, profile.preferences, profile.user_id)
    # Entries first, so each bullet finds its parent for its search text.
    for fact in sorted(profile.facts, key=lambda f: f.part_of is not None):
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
    """Add or replace a fact. Only confirmed facts are embedded, so proposals never need Ollama.

    A confirmed fact is stored even when embedding fails; it is then marked not embedded
    for `reindex_facts`. When an entry's search text changes, its confirmed bullets are
    embedded again, because their search text holds the entry's.
    """
    namespace = _ns(user_id, FACTS)
    if fact.status != "confirmed":
        store.put(namespace, fact.id, fact.model_dump(mode="json"), index=False)
        return
    old = store.get(namespace, fact.id)
    text = search_text(fact, _stored_fact(store, user_id, fact.part_of))
    _put_searchable(store, namespace, fact, text)
    if fact.part_of is None and (old is None or old.value.get("search_text") != text):
        for bullet in load_facts(store, user_id, status="confirmed"):
            if bullet.part_of == fact.id:
                _put_searchable(store, namespace, bullet, search_text(bullet, fact))


def delete_fact(store: BaseStore, fact_id: str, user_id: str = "default") -> None:
    """Remove a fact. Only for a proposal its own run withdraws (D52); review never deletes."""
    store.delete(_ns(user_id, FACTS), fact_id)


def search_text(fact: Fact, parent: Fact | None) -> str:
    """What is embedded for a fact: its text, its parent entry's text, the tech (D51) and the
    GitHub repo's name (V-011), so a repo can be found by name."""
    tech = fact.details.get("tech") or (parent.details.get("tech") if parent else None)
    repo = _repo_name(fact, parent)
    parts = [
        fact.text,
        parent.text if parent else None,
        f"tech: {tech}" if tech else None,
        f"repo: {repo}" if repo else None,
    ]
    return " | ".join(part for part in parts if part)


def _repo_name(fact: Fact, parent: Fact | None) -> str | None:
    """The GitHub repo the fact or its entry links to, `_` and `-` as spaces ("dsa portal")."""
    for linked in (fact, parent):
        if linked and (found := GITHUB_REPO.match(linked.details.get("link") or "")):
            return re.sub(r"[_-]+", " ", found.group(1).removesuffix(".git"))
    return None


def _put_searchable(store: BaseStore, namespace: tuple[str, str], fact: Fact, text: str) -> bool:
    """Store a confirmed fact with its search text and, if possible, its vector."""
    value = {**fact.model_dump(mode="json"), "search_text": text}
    if store.index_config is None:  # the store would skip the vector silently
        store.put(namespace, fact.id, {**value, "embedded": False}, index=False)
        return False
    try:
        store.put(namespace, fact.id, {**value, "embedded": True}, index=["search_text"])
    except Exception as error:  # any provider's failure: the confirm must still land (D51)
        logger.warning("fact %s stored without a vector (%s)", fact.id, error)
        store.put(namespace, fact.id, {**value, "embedded": False}, index=False)
        return False
    return True


def count_unsearchable(store: BaseStore, user_id: str = "default") -> int:
    """How many confirmed facts have no vector, or one built from an outdated search text
    (V-011): `reindex_facts` fixes both."""
    items = store.search(_ns(user_id, FACTS), filter={"status": "confirmed"}, limit=MAX_ITEMS)
    facts = {item.key: _fact(item.value) for item in items}

    def current(item: Item) -> bool:
        fact = facts[item.key]
        text = search_text(fact, facts.get(fact.part_of) if fact.part_of else None)
        return item.value.get("embedded") is True and item.value.get("search_text") == text

    return sum(1 for item in items if not current(item))


def reindex_facts(
    store: BaseStore, user_id: str = "default", everything: bool = False
) -> ReindexCounts:
    """Embed confirmed facts with no vector or a stale search text; `everything` redoes all.

    Running it twice embeds nothing new.
    """
    namespace = _ns(user_id, FACTS)
    facts = {fact.id: fact for fact in load_facts(store, user_id)}
    items = store.search(namespace, filter={"status": "confirmed"}, limit=MAX_ITEMS)
    embedded = up_to_date = failed = 0
    for item in sorted(items, key=lambda i: i.key):
        fact = facts[item.key]
        text = search_text(fact, facts.get(fact.part_of) if fact.part_of else None)
        if not everything and item.value.get("embedded") is True:
            if item.value.get("search_text") == text:
                up_to_date += 1
                continue
        if _put_searchable(store, namespace, fact, text):
            embedded += 1
        else:
            failed += 1
    return ReindexCounts(embedded, up_to_date, failed)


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
    return sorted((_fact(item.value) for item in items), key=lambda f: f.id)


def _fact(value: dict) -> Fact:
    """A stored item's value as a `Fact`, without the store-only keys."""
    return Fact.model_validate({k: v for k, v in value.items() if k not in STORE_ONLY})


def _stored_fact(store: BaseStore, user_id: str, fact_id: str | None) -> Fact | None:
    item = store.get(_ns(user_id, FACTS), fact_id) if fact_id else None
    return None if item is None else _fact(item.value)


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

    def __init__(
        self, store: BaseStore, user_id: str = "default", model: BaseChatModel | None = None
    ) -> None:
        """`model` reranks when `search(rerank=True)`; by default the `cheap` role, built then."""
        self._store = store
        self._user_id = user_id
        self._model = model

    @classmethod
    def from_file(
        cls, path: Path | str, embeddings: Embeddings | None = None, dims: int = 768
    ) -> ProfileReader:
        """Read a profile JSON file (e.g. `fixtures/contracts/profile.json`) through the same API.

        The file is loaded into an in-memory store, so file and live reads share one code path.
        """
        profile = Profile.model_validate_json(Path(path).read_text())
        index = (
            {"embed": embeddings, "dims": dims, "fields": ["search_text"]} if embeddings else None
        )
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
        return _visible(_fact(item.value), self._confirmed())

    def search(
        self,
        query: str,
        limit: int = 5,
        *,
        kind: FactKind | list[FactKind] | None = None,
        min_score: float | None = None,
        rerank: bool = False,
    ) -> list[FactHit]:
        """Confirmed facts ranked by how well they match the meaning of `query`, with scores.

        The score is the vector similarity, plus a small boost for each query term that names
        the fact's skill or tech, plus a word boost for each query word its search text holds
        (V-011: a repo name, an exact word, or a typo of a word found nowhere else). `kind`
        keeps only those kinds, `min_score` drops weak hits, and `rerank` lets the `cheap`
        model reorder the hits (scores stay). `no_close_match` tells whether the top hit is
        weak.
        """
        if not query.strip():
            raise ValueError("query is empty")
        if limit < 1:
            raise ValueError("limit must be at least 1")
        if min_score is not None and not -1 <= min_score <= 2:
            raise ValueError("min_score must be between -1 and 2")
        confirmed = self._confirmed()
        words = _WordMatcher(query, confirmed)
        hits = []
        # Every confirmed fact is scored, so a word match far down the vector order still counts
        # (V-011). shortcut: scores the whole profile; add a word index if one reaches thousands.
        for item in self._candidates(query, kind, max(len(confirmed), 1)):
            fact = _visible(_fact(item.value), confirmed)
            if fact is not None:
                parent = confirmed.get(fact.part_of) if fact.part_of else None
                boosts = _boost(query, fact, parent) + words.boost(fact, parent)
                hits.append(FactHit(fact=fact, score=(item.score or 0.0) + boosts))
        hits.sort(key=lambda hit: (-hit.score, hit.fact.id))
        if min_score is not None:
            hits = [hit for hit in hits if hit.score >= min_score]
        hits = hits[:limit]
        return self._rerank(query, hits, confirmed) if rerank and hits else hits

    def no_close_match(self, query: str, hits: list[FactHit]) -> bool:
        """True when the top hit holds none of the query words and its similarity (the score
        without boosts) is under `WEAK_SIMILARITY`: the profile says nothing on the subject.

        One minimum score cannot tell this apart (D57): boosted absent topics outscore weak
        real hits.
        """
        if not hits:
            return True
        confirmed = self._confirmed()
        top = hits[0].fact
        parent = confirmed.get(top.part_of) if top.part_of else None
        words = _WordMatcher(query, confirmed)
        if words.count(top, parent):
            return False
        similarity = hits[0].score - _boost(query, top, parent)
        return similarity < WEAK_SIMILARITY

    def facts_for_skill(self, name: str) -> list[Fact]:
        """The confirmed facts behind a skill: the skill, the facts proving it, and entries
        whose tech names it, in that order. Needs no embeddings."""
        facts = {fact.id: fact for fact in self.facts()}
        skills = [f for f in facts.values() if f.kind == "skill" and skills_match(name, f.text)]
        proving = sorted({i for skill in skills for i in skill.proven_by})
        entries = [
            f
            for f in facts.values()
            if f.part_of is None
            and f.kind in ENTRY_KINDS
            and any(skills_match(name, item) for item in _tech_items(f, None))
        ]
        found = {f.id: f for f in [*skills, *(facts[i] for i in proving), *entries]}
        return list(found.values())

    def _candidates(self, query: str, kind: FactKind | list[FactKind] | None, pool: int) -> list:
        """The store's vector matches among confirmed facts, one search per kind."""
        if self._store.index_config is None:
            raise SearchUnavailableError("the store was opened without an embeddings model")
        kinds = [kind] if isinstance(kind, str) else (kind or [None])
        # The store embeds queries like documents, so the query's task prefix is added here.
        prefix = getattr(getattr(self._store, "embeddings", None), "query_prefix", "")
        items = []
        try:
            for one in kinds:
                # Filtering on status too means a stale vector can never surface a rejected fact.
                filter_ = {"status": "confirmed"} | ({"kind": one} if one else {})
                items += self._store.search(
                    _ns(self._user_id, FACTS), query=prefix + query, filter=filter_, limit=pool
                )
        except Exception as error:  # any provider's failure, e.g. Ollama not running
            raise SearchUnavailableError(f"embeddings model unreachable: {error}") from error
        return items

    def _rerank(self, query: str, hits: list[FactHit], confirmed: dict[str, Fact]) -> list[FactHit]:
        """Let the `cheap` model reorder `hits`; on any failure keep the order as it is."""
        lines = "\n".join(
            f"{hit.fact.id}: {search_text(hit.fact, confirmed.get(hit.fact.part_of or ''))}"
            for hit in hits
        )
        messages = [
            SystemMessage(RERANK_PROMPT),
            HumanMessage(f"Query: {query}\n\nFacts:\n{lines}"),
        ]
        try:
            model = self._model or get_chat_model("cheap")
            ranker = model.with_structured_output(RerankOrder, method="function_calling")
            with track_usage("reader"):
                order = ranker.invoke(messages)
        except Exception as error:  # rerank is optional: the search order still stands
            logger.warning("rerank failed, keeping the search order (%s)", error)
            return hits
        by_id = {hit.fact.id: hit for hit in hits}
        ranked = list(dict.fromkeys(i for i in order.ids if i in by_id))
        return [by_id[i] for i in ranked] + [hit for hit in hits if hit.fact.id not in ranked]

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


def skill_tokens(name: str) -> frozenset[str]:
    """A skill name as lowercase tokens, split on spaces, `.`, `/`, `-` and `,`."""
    return frozenset(token for token in re.split(r"[\s./,-]+", name.lower()) if token)


def skills_match(asked: str, name: str) -> bool:
    """Whether `name` matches the skill `asked`: all of `asked`'s tokens occur in `name`.

    One way only (D51): "Node" ~ "Node.js" and "C++" ~ "C/C++" match, but "Node.js" does
    not match a bare "JS", and "Java" never matches "JavaScript".
    shortcut: a single word matches any longer name holding it ("design" ~ "Relational
    Database Design"); add an alias list if that misleads a component.
    """
    wanted = skill_tokens(asked)
    return bool(wanted) and wanted <= skill_tokens(name)


def _tech_items(fact: Fact, parent: Fact | None) -> list[str]:
    """The fact's tech, else its parent's, as items: "Python, FastAPI" -> two items."""
    tech = fact.details.get("tech") or (parent.details.get("tech") if parent else "") or ""
    return [item.strip() for item in tech.split(",") if item.strip()]


def _boost(query: str, fact: Fact, parent: Fact | None) -> float:
    """`SKILL_BOOST` per query term naming the fact's tech or (for a skill) itself, capped."""
    names = _tech_items(fact, parent) + ([fact.text] if fact.kind == "skill" else [])
    terms = [term for term in re.split(r"[\s,]+", query.lower()) if term]
    matched = sum(1 for term in terms if any(skills_match(term, name) for name in names))
    return min(matched * SKILL_BOOST, MAX_BOOST)


def query_words(query: str) -> list[str]:
    """The query's words that count for the word boost: lower-cased, 3+ letters, no stop words."""
    return [word for word in _words(query) if len(word) >= 3 and word not in STOP_WORDS]


def text_words(text: str) -> frozenset[str]:
    """A search text as lower-cased words (letters, digits, `+`, `#`), so "C++" is one word."""
    return frozenset(_words(text))


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9+#]+", text.lower())


def _near(word: str, other: str) -> bool:
    """A likely typo: 6+ letters and at most 1 edit (2 from 9 letters), a swap counting as one."""
    if len(word) < TYPO_MIN_LETTERS:
        return False
    return OSA.distance(word, other) <= (1 if len(word) < 9 else 2)


def word_matches(words: list[str], fact_words: frozenset[str], vocabulary: frozenset[str]) -> int:
    """How many query words a fact holds. A query word matches exactly; one found in no
    confirmed fact at all (a typo) may match a near word instead.

    Matching typos only for absent words keeps "matrix" from drifting to "matric" (D57).
    """
    return sum(
        1
        for word in words
        if word in fact_words
        or (word not in vocabulary and any(_near(word, other) for other in fact_words))
    )


class _WordMatcher:
    """The word boost of one query over one set of confirmed facts (V-011)."""

    def __init__(self, query: str, confirmed: dict[str, Fact]) -> None:
        self.words = query_words(query)
        self.vocabulary = frozenset().union(
            *(
                text_words(search_text(f, confirmed.get(f.part_of or "")))
                for f in confirmed.values()
            )
        )

    def count(self, fact: Fact, parent: Fact | None) -> int:
        """How many query words the fact's search text, built now, holds."""
        return word_matches(self.words, text_words(search_text(fact, parent)), self.vocabulary)

    def boost(self, fact: Fact, parent: Fact | None) -> float:
        """`WORD_BOOST` per matching word, capped at `MAX_WORD_BOOST`."""
        return min(self.count(fact, parent) * WORD_BOOST, MAX_WORD_BOOST)
