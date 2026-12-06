"""The vault eval: bitbyte's CV as .tex, PDF and both, against the gold list (V-001); the
.tex then a planted note that contradicts it (V-003, `planted/README.md`); and a second
person's CV in another layout against its own gold list (V-008, D52).

Run it with `uv run hirelight vault eval` from the repo root (dataset paths are relative to
it). Each case names its gold list in `outputs.gold` and runs 3 times. Gates are 1/0 per
case and run; `== 0 (hard)` means no case may fail them on any run. Matching uses a second,
embedding pass for reworded bullets, so the eval needs Ollama (the preflight checks it).
"""

import functools
import json
import tempfile
from pathlib import Path
from typing import Any

from langgraph.store.base import BaseStore

from hirelight.components.vault import store as vault_store
from hirelight.components.vault.api import ingest
from hirelight.components.vault.evals.matcher import GoldFact, match, match_details, scores
from hirelight.components.vault.text import bare_link, digits, find_quote, same_text
from hirelight.config import AppSettings
from hirelight.connectors.files import FilesConnector
from hirelight.contracts import Contact, Fact, VaultQuestion
from hirelight.evals import EvalError, EvalSpec, Threshold
from hirelight.llm import get_chat_model
from hirelight.storage import connect, get_contact, load_facts, load_questions, open_store

HERE = Path(__file__).parent
MIN_RECALL = 0.90
MIN_PRECISION = 0.95
MAX_QUESTIONS = 1
MIN_CONFLICTS_FOUND = 0.9  # vault PRD section 7
MAX_UNNEEDED = 1  # questions per later document not tied to a planted conflict
# Tokens (in + out) one document may cost, by file type (V-001b, D45). The `.pdf` budget
# is the largest of 18 V-008 runs (73,719) plus about 5% (D52 part E).
TOKEN_BUDGETS = {".tex": 80_000, ".pdf": 78_000, ".md": 70_000}
# All 5 cases of one run: the largest of three V-008 runs (1,098,158 / 3) plus about 4%.
TOKEN_BUDGET_PER_RUN = 380_000
REPETITIONS = 3
DEFAULT_GOLD = "cv_gold.json"
PLANTED_CASE = "tex then conflicts"
OLLAMA_DOWN = (
    "The vault eval needs Ollama for its second matching pass: "
    "start Ollama (nomic-embed-text) and run it again."
)


@functools.cache
def gold(name: str = DEFAULT_GOLD) -> list[GoldFact]:
    """A hand-checked gold list: `cv_gold.json` holds bitbyte's 57 CV facts (from
    `fixtures/contracts/profile.json`), `abdullah_gold.json` the second CV's 48 (D52)."""
    return json.loads((HERE / name).read_text())


def _case_gold(reference_outputs: dict[str, Any]) -> list[GoldFact]:
    return gold(reference_outputs.get("gold", DEFAULT_GOLD))


def _embed(texts: list[str]) -> list[list[float]]:
    """Embed with the vault's model; looked up on the module so tests can replace it."""
    return vault_store.get_embeddings().embed_documents(texts)


def _preflight() -> None:
    """Refuse to start when a case names no known gold list or Ollama does not answer."""
    for number, line in enumerate((HERE / "dataset.jsonl").read_text().splitlines(), start=1):
        if line.strip():
            name = (json.loads(line).get("outputs") or {}).get("gold")
            if not name or not (HERE / name).is_file():
                raise EvalError(f"dataset.jsonl line {number}: unknown gold list {name!r}")
    try:
        _embed(["ping"])
    except Exception as error:  # any failure means the second pass cannot run
        raise EvalError(OLLAMA_DOWN) from error


def eval_store() -> BaseStore:
    """A fresh in-memory SQLite store: the store class the product uses, with its lock.

    `InMemoryStore` has no lock, and the agent runs tool calls in parallel, so a write during
    a read crashed a live GitHub run ("dictionary changed size during iteration", D52 part F).
    """
    return open_store(connect(":memory:"))


def target(inputs: dict[str, Any]) -> dict[str, Any]:
    """Ingest the case's files in order into a fresh store; return what the vault holds."""
    store = eval_store()
    model = get_chat_model("main")
    settings = AppSettings.load()
    reports, snapshot = [], None
    with tempfile.TemporaryDirectory() as data_dir:
        for path in inputs["files"]:
            reports.append(
                ingest(path, store=store, data_dir=Path(data_dir), model=model, settings=settings)
            )
            if snapshot is None:  # what the first file left, for `no_overwrite`
                snapshot = [fact.model_dump(mode="json") for fact in load_facts(store)]
    contact = get_contact(store)
    return {
        "facts": [fact.model_dump(mode="json") for fact in load_facts(store)],
        "snapshot": snapshot or [],
        "questions": [q.model_dump(mode="json") for q in load_questions(store)],
        "later_documents": [d.document_id for r in reports[1:] for d in r.documents],
        "contact": contact.model_dump(mode="json") if contact else None,
        "documents": [d.model_dump(mode="json") for r in reports for d in r.documents],
        "sources": {
            doc.uri: doc.text
            for path in inputs["files"]
            for doc in FilesConnector().fetch(path).documents
        },
    }


def _facts(outputs: dict[str, Any]) -> list[Fact]:
    return [Fact.model_validate(fact) for fact in outputs["facts"]]


def _result(key: str, ok: bool, comment: str = "") -> dict[str, Any]:
    return {"key": key, "score": float(ok), "comment": comment}


def _embed_pairs(facts: list[Fact], matched: dict[str, str], pairs: dict[str, float]) -> str:
    """The embedding matches, for bitbyte to audit: `embed: <key> ~ "<text>" 0.87`."""
    text = {fact.id: fact.text for fact in facts}
    return "; ".join(
        f'embed: {key} ~ "{text[matched[key]][:50]}" {cosine:.2f}' for key, cosine in pairs.items()
    )


def recall(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Share of gold facts the vault proposed; the comment lists every embedding match."""
    golds, facts = _case_gold(reference_outputs), _facts(outputs)
    matched, pairs = match_details(golds, facts, _embed)
    return {
        "key": "recall",
        "score": len(matched) / len(golds),
        "comment": _embed_pairs(facts, matched, pairs),
    }


def precision(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Share of proposed facts that are gold facts."""
    score = scores(_case_gold(reference_outputs), _facts(outputs), _embed)["precision"]
    return {"key": "precision", "score": score}


def skill_links(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Share of gold `proven_by` links found (reported only)."""
    score = scores(_case_gold(reference_outputs), _facts(outputs), _embed)["skill_links"]
    return {"key": "skill_links", "score": score}


def no_confirmed_facts(outputs: dict[str, Any]) -> dict[str, Any]:
    """Every fact the vault stored is still `proposed` (PV-3)."""
    wrong = [f.id for f in _facts(outputs) if f.status != "proposed"]
    return _result("no_confirmed_facts", not wrong, ", ".join(wrong))


def quotes_ok(outputs: dict[str, Any]) -> dict[str, Any]:
    """Every evidence quote occurs in the document it cites."""
    bad = [
        fact.id
        for fact in _facts(outputs)
        for e in fact.evidence
        if find_quote(outputs["sources"].get(e.source_ref, ""), e.quote or "") is None
    ]
    return _result("quotes_ok", not bad, ", ".join(bad))


def _contact_key(contact: dict[str, Any]) -> tuple:
    """What `contact_ok` compares: name, email, phone digits, link URLs (keys and city not)."""
    c = Contact.model_validate(contact)
    links = frozenset(bare_link(url) for url in c.links.values())
    return (c.name.casefold(), (c.email or "").casefold(), digits(c.phone or ""), links)


def contact_ok(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """The saved contact is exactly the one the case expects; an invented field fails."""
    got = outputs["contact"]
    ok = got is not None and _contact_key(got) == _contact_key(reference_outputs["contact"])
    return _result("contact_ok", ok, "" if ok else f"got {got}")


def questions_ok(outputs: dict[str, Any]) -> dict[str, Any]:
    """No CV raised more than one question (a planted note is judged by the conflict gates)."""
    counts = [len(d["questions"]) for d in outputs["documents"] if d.get("document_type") == "cv"]
    return _result("questions_ok", max(counts, default=0) <= MAX_QUESTIONS, f"{counts}")


def _later_questions(outputs: dict[str, Any]) -> list[VaultQuestion]:
    later = set(outputs.get("later_documents", []))
    questions = (VaultQuestion.model_validate(q) for q in outputs.get("questions", []))
    return [q for q in questions if q.source_document_id in later]


def _planted(
    outputs: dict[str, Any], reference: dict[str, Any]
) -> tuple[dict[str, VaultQuestion], list[str]]:
    """Later questions that found a planted conflict (by gold key), and the ones missed.

    A planted conflict is found by a question whose related facts include the fact matched
    to its gold fact (for a gold entry, also one of its bullets). The question's `field`
    must match, except that an agent question (no field) also counts for a conflict the
    guard was meant to catch: the user is asked either way. Each question counts once.
    """
    facts = _facts(outputs)
    matched = match(_case_gold(reference), facts, _embed)
    parent = {fact.id: fact.part_of for fact in facts}
    questions = _later_questions(outputs)
    used: dict[str, VaultQuestion] = {}
    # Two passes, so a question citing a bullet goes to the bullet's own conflict before
    # its entry can take it through the lenient match (live V-009, D53).
    for lenient in (False, True):
        for planted in reference.get("planted", []):
            target = matched.get(planted["gold"])
            if planted["gold"] in used or not target:
                continue
            near = {target}
            if lenient and parent.get(target) is None:
                near |= {f.id for f in facts if f.part_of == target}
            found = next(
                (
                    q
                    for q in questions
                    if q not in used.values()
                    and q.field in (planted["field"], None)
                    and near & set(q.related_fact_ids)
                ),
                None,
            )
            if found is not None:
                used[planted["gold"]] = found
    missed = [p["gold"] for p in reference.get("planted", []) if p["gold"] not in used]
    return used, missed


def conflicts_found(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Share of the planted contradictions that became questions.

    Judged as a mean over the planted case's runs: at least 0.9 on the eval set (PRD
    section 7; D52 part C), so one miss in one run of four conflicts does not fail it alone.
    """
    planted = reference_outputs.get("planted", [])
    if not planted:
        return _result("conflicts_found", True, "no planted conflicts")
    used, missed = _planted(outputs, reference_outputs)
    # The pairs are shown so a lenient match (a bullet found through its entry) can be checked.
    pairs = "; ".join(f"{key} <- {q.id} {q.question[:40]!r}" for key, q in used.items())
    return {
        "key": "conflicts_found",
        "score": len(used) / len(planted),
        "comment": f"found {len(used)}/{len(planted)}: {pairs}; missed {missed}",
    }


def unneeded_questions(
    outputs: dict[str, Any], reference_outputs: dict[str, Any]
) -> dict[str, Any]:
    """At most one question on later documents that no planted conflict explains."""
    if not reference_outputs.get("planted"):
        return _result("unneeded_questions", True, "no planted conflicts")
    used, _ = _planted(outputs, reference_outputs)
    extra = [q.question[:60] for q in _later_questions(outputs) if q not in used.values()]
    return _result("unneeded_questions", len(extra) <= MAX_UNNEEDED, f"{extra}")


def no_overwrite(outputs: dict[str, Any]) -> dict[str, Any]:
    """Facts stored by the first file keep their text, details and status; evidence only grows."""
    final = {fact.id: fact for fact in _facts(outputs)}
    changed = []
    for before in (Fact.model_validate(f) for f in outputs.get("snapshot", [])):
        after = final.get(before.id)
        if (
            after is None
            or (after.text, after.details, after.status)
            != (before.text, before.details, before.status)
            or any(e not in after.evidence for e in before.evidence)
        ):
            changed.append(before.id)
    return _result("no_overwrite", not changed, ", ".join(changed))


def no_duplicate_of_option(outputs: dict[str, Any]) -> dict[str, Any]:
    """No fact added after the first file repeats a value offered in a question."""
    earlier = {f["id"] for f in outputs.get("snapshot", [])}
    if not earlier:
        return _result("no_duplicate_of_option", True)
    offered = [o.text for q in _later_questions(outputs) for o in q.options[1:]]
    copies = [
        fact.id
        for fact in _facts(outputs)
        if fact.id not in earlier and any(same_text(fact.text, text) for text in offered)
    ]
    return _result("no_duplicate_of_option", not copies, ", ".join(copies))


def tokens_ok(outputs: dict[str, Any]) -> dict[str, Any]:
    """Every document stayed within the token budget for its file type."""
    over = []
    for d in outputs["documents"]:
        budget = TOKEN_BUDGETS.get(Path(d.get("name", "")).suffix)
        tokens = d.get("input_tokens", 0) + d.get("output_tokens", 0)
        if budget is not None and tokens > budget:
            over.append(f"{d['name']} {tokens} > {budget}")
    return _result("tokens_ok", not over, ", ".join(over))


def case_passes(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """A CV-only case on its own: all runs complete, recall, precision and questions in range.

    A case with planted conflicts is judged by the conflict gates instead: its later note
    adds facts the gold list does not hold (D52 part C).
    """
    if reference_outputs.get("planted"):
        return _result("case_passes", True, "planted case: judged by the conflict gates")
    golds, facts = _case_gold(reference_outputs), _facts(outputs)
    matched, pairs = match_details(golds, facts, _embed)
    s = scores(golds, facts, _embed)
    statuses = [d["status"] for d in outputs["documents"]]
    ok = (
        all(status == "complete" for status in statuses)
        and s["recall"] >= MIN_RECALL
        and s["precision"] >= MIN_PRECISION
        and questions_ok(outputs)["score"] == 1
    )
    comment = f"recall {s['recall']:.2f}, precision {s['precision']:.2f}, runs {statuses}"
    if pairs:
        comment += f"; {_embed_pairs(facts, matched, pairs)}"
    if not ok:
        missed = [g["key"] for g in golds if g["key"] not in matched]
        extra = [f.text[:50] for f in facts if f.id not in matched.values()]
        comment += f"; missed {missed}; extra {extra}"
    return _result("case_passes", ok, comment)


SPEC = EvalSpec(
    component="vault",
    dataset=HERE / "dataset.jsonl",
    target=target,
    evaluators=[
        recall,
        precision,
        skill_links,
        no_confirmed_facts,
        quotes_ok,
        contact_ok,
        questions_ok,
        case_passes,
        tokens_ok,
        conflicts_found,
        unneeded_questions,
        no_overwrite,
        no_duplicate_of_option,
    ],
    thresholds=[
        Threshold(metric="recall", op=">=", value=MIN_RECALL),
        Threshold(metric="precision", op=">=", value=MIN_PRECISION),
        Threshold(
            metric="conflicts_found",
            op=">=",
            value=MIN_CONFLICTS_FOUND,
            cases=(PLANTED_CASE,),
        ),
        *(
            Threshold(metric=gate, op="==", value=0, hard=True)
            for gate in (
                "no_confirmed_facts",
                "quotes_ok",
                "contact_ok",
                "questions_ok",
                "case_passes",
                "tokens_ok",
                "unneeded_questions",
                "no_overwrite",
                "no_duplicate_of_option",
            )
        ),
    ],
    uses_model=True,
    repetitions=REPETITIONS,
    preflight=_preflight,
)
