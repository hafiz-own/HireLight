"""Match proposed facts to the hand-checked gold list (D43), deterministically.

A proposed fact matches a gold fact when the kinds are equal and the folded texts have a
rapidfuzz `token_set_ratio` of at least `THRESHOLD`. Matching is one-to-one, best score
first. Entries and skills are matched first; a bullet then matches only under the
proposed fact matched to its gold parent.
"""

from typing import TypedDict

from rapidfuzz import fuzz

from rizzume.components.vault.text import normalise
from rizzume.contracts import Fact

THRESHOLD = 85


class GoldFact(TypedDict):
    """One line of `cv_gold.json`."""

    key: str
    kind: str
    text: str
    parent: str | None
    proven_by: list[str]


def _fold(text: str) -> str:
    return normalise(text).casefold()


def _assign(
    gold: list[GoldFact], proposed: list[Fact], matched: dict[str, str], taken: set[str]
) -> None:
    """Add the best one-to-one pairs between `gold` and `proposed` to `matched`."""
    pairs = []
    for g in gold:
        for p in proposed:
            if p.kind == g["kind"] and p.id not in taken:
                score = fuzz.token_set_ratio(_fold(g["text"]), _fold(p.text))
                if score >= THRESHOLD:
                    pairs.append((score, g["key"], p.id))
    for _, gold_key, fact_id in sorted(pairs, reverse=True):
        if gold_key not in matched and fact_id not in taken:
            matched[gold_key] = fact_id
            taken.add(fact_id)


def match(gold: list[GoldFact], proposed: list[Fact]) -> dict[str, str]:
    """Gold key -> id of the proposed fact it matched."""
    matched: dict[str, str] = {}
    taken: set[str] = set()
    top = [p for p in proposed if p.part_of is None]
    _assign([g for g in gold if g["parent"] is None], top, matched, taken)
    for g in gold:
        parent = matched.get(g["parent"] or "")
        if parent is not None:
            _assign([g], [p for p in proposed if p.part_of == parent], matched, taken)
    return matched


def scores(gold: list[GoldFact], proposed: list[Fact]) -> dict[str, float]:
    """Recall and precision of the proposals, and the share of gold skill links found."""
    matched = match(gold, proposed)
    by_id = {fact.id: fact for fact in proposed}
    links = [(g["key"], target) for g in gold for target in g["proven_by"]]
    found = sum(
        1
        for skill, target in links
        if skill in matched
        and target in matched
        and matched[target] in by_id[matched[skill]].proven_by
    )
    return {
        "recall": len(matched) / len(gold),
        "precision": len(matched) / len(proposed) if proposed else 0.0,
        "skill_links": found / len(links) if links else 1.0,
    }
