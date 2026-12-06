"""Match proposed facts to a hand-checked gold list (D43, D52), deterministically.

A proposed fact matches a gold fact when the kinds are equal and the folded texts have a
rapidfuzz `token_set_ratio` of at least `THRESHOLD`. Matching is one-to-one, best score
first. Entries and skills are matched first; a bullet then matches only under the
proposed fact matched to its gold parent.

With `embed`, a second pass pairs bullets the first pass left unmatched, under the same
matched parent, when their embedding cosine is at least `EMBED_THRESHOLD`. Only bullets:
entries, skills and certificates have distinct near-twins above real paraphrases.
"""

import math
from collections.abc import Callable
from typing import TypedDict

from hirelight.components.vault.text import SIMILAR, similarity
from hirelight.contracts import Fact

THRESHOLD = SIMILAR
# Distinct bullets under one parent scored at most 0.773 and real rewordings 0.845 and
# 0.898 on nomic-embed-text (research/notes/2026-12-06_v008_eval_interview.md).
EMBED_THRESHOLD = 0.82

Embed = Callable[[list[str]], list[list[float]]]


class GoldFact(TypedDict):
    """One line of a gold list (`cv_gold.json`, `abdullah_gold.json`)."""

    key: str
    kind: str
    text: str
    parent: str | None
    proven_by: list[str]


def _assign(
    gold: list[GoldFact],
    proposed: list[Fact],
    matched: dict[str, str],
    taken: set[str],
    score: Callable[[GoldFact, Fact], float],
    threshold: float,
) -> dict[str, float]:
    """Add the best one-to-one pairs at or above `threshold` to `matched`; return their scores.

    Taking the highest pair first is repeated mutual-best pairing.
    """
    pairs = []
    for g in gold:
        for p in proposed:
            if p.kind == g["kind"] and p.id not in taken:
                value = score(g, p)
                if value >= threshold:
                    pairs.append((value, g["key"], p.id))
    added = {}
    for value, gold_key, fact_id in sorted(pairs, reverse=True):
        if gold_key not in matched and fact_id not in taken:
            matched[gold_key] = fact_id
            taken.add(fact_id)
            added[gold_key] = value
    return added


def _text_score(g: GoldFact, p: Fact) -> float:
    return similarity(g["text"], p.text)


def _cosine(a: list[float], b: list[float]) -> float:
    return math.fsum(x * y for x, y in zip(a, b, strict=True)) / math.sqrt(
        math.fsum(x * x for x in a) * math.fsum(y * y for y in b)
    )


def _embed_pass(
    gold: list[GoldFact],
    proposed: list[Fact],
    matched: dict[str, str],
    taken: set[str],
    embed: Embed,
) -> dict[str, float]:
    """Pair still-unmatched bullets under each matched parent by embedding cosine."""
    groups = []
    for parent_key, parent_id in list(matched.items()):
        bullets = [g for g in gold if g["parent"] == parent_key and g["key"] not in matched]
        candidates = [p for p in proposed if p.part_of == parent_id and p.id not in taken]
        if bullets and candidates:
            groups.append((bullets, candidates))
    if not groups:
        return {}
    texts = sorted(
        {g["text"] for b, _ in groups for g in b} | {p.text for _, c in groups for p in c}
    )
    vectors = dict(zip(texts, embed(texts), strict=True))
    added: dict[str, float] = {}
    for bullets, candidates in groups:
        added |= _assign(
            bullets,
            candidates,
            matched,
            taken,
            lambda g, p: _cosine(vectors[g["text"]], vectors[p.text]),
            EMBED_THRESHOLD,
        )
    return added


def match_details(
    gold: list[GoldFact], proposed: list[Fact], embed: Embed | None = None
) -> tuple[dict[str, str], dict[str, float]]:
    """Gold key -> matched proposed id, and gold key -> cosine for the embedding pairs."""
    matched: dict[str, str] = {}
    taken: set[str] = set()
    top = [p for p in proposed if p.part_of is None]
    _assign([g for g in gold if g["parent"] is None], top, matched, taken, _text_score, THRESHOLD)
    for g in gold:
        parent = matched.get(g["parent"] or "")
        if parent is not None:
            children = [p for p in proposed if p.part_of == parent]
            _assign([g], children, matched, taken, _text_score, THRESHOLD)
    embedded = _embed_pass(gold, proposed, matched, taken, embed) if embed else {}
    return matched, embedded


def match(gold: list[GoldFact], proposed: list[Fact], embed: Embed | None = None) -> dict[str, str]:
    """Gold key -> id of the proposed fact it matched."""
    return match_details(gold, proposed, embed)[0]


def scores(
    gold: list[GoldFact], proposed: list[Fact], embed: Embed | None = None
) -> dict[str, float]:
    """Recall and precision of the proposals, and the share of gold skill links found."""
    matched = match(gold, proposed, embed)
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
