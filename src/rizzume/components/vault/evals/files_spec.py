"""The vault files eval: one non-CV file per case, on top of bitbyte's stored CV (V-004).

Run it with `uv run rizzume vault eval --dataset files` from the repo root. Each case
starts from a store seeded with the 57 facts of `fixtures/contracts/profile.json` (as
`proposed`) and its contact, then ingests one file: a certificate (PDF and image), the
transcript, notes, a project write-up, an unrelated file and someone else's certificate.
The gold says what kind of document it is, which kinds of facts it must and must not
yield, a few key facts, ignore lines and traps (D48).
"""

import tempfile
from pathlib import Path
from typing import Any

from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore

from rizzume.components.vault.api import ingest, sources_dir
from rizzume.components.vault.evals.spec import no_confirmed_facts, no_overwrite, quotes_ok
from rizzume.components.vault.text import SIMILAR, normalise, similarity
from rizzume.config import AppSettings
from rizzume.contracts import Fact, Profile
from rizzume.evals import EvalSpec, Threshold
from rizzume.llm import get_chat_model
from rizzume.storage import load_facts, load_questions, save_profile

HERE = Path(__file__).parent
REPO = HERE.parents[4]
PROFILE = REPO / "fixtures" / "contracts" / "profile.json"
# The seeded facts cite the CV under this name; their quotes are checked against it.
CV_REF, CV_FILE = "data/resume.tex", REPO / "fixtures" / "master" / "resume.tex"
MIN_KEY_FACTS = 0.9
MAX_UNNEEDED = 1
CASES = 7
# Tokens (in + out, the vision call included) per file: the largest of the manual runs and
# the first eval run plus about 25%, rounded up to 5K; the total is their sum plus 10%
# (bitbyte approved, D48, notes/2026-12-04_v004_live_eval).
TOKEN_BUDGETS: dict[str, int] = {
    "Coursera 13PNUJUYJCPN.pdf": 35_000,
    "certificate_linux_sql.png": 40_000,
    "transcript.pdf": 75_000,
    "notes.md": 40_000,
    "project_doc.docx": 50_000,
    "lecture_notes.md": 35_000,
    "other_certificate.txt": 15_000,
}
DEFAULT_BUDGET = 40_000  # a file added to the dataset without its own budget yet
TOTAL_BUDGET = 235_000


def seed(store: BaseStore) -> None:
    """Store bitbyte's CV facts (as proposed, so none counts as confirmed) and contact."""
    profile = Profile.model_validate_json(PROFILE.read_text())
    facts = [fact.model_copy(update={"status": "proposed"}) for fact in profile.facts]
    save_profile(store, profile.model_copy(update={"facts": facts}))


def target(inputs: dict[str, Any]) -> dict[str, Any]:
    """Seed a fresh store, ingest the case's one file, return what changed."""
    store = InMemoryStore()
    seed(store)
    snapshot = [fact.model_dump(mode="json") for fact in load_facts(store)]
    with tempfile.TemporaryDirectory() as data_dir:
        report = ingest(
            inputs["file"],
            store=store,
            data_dir=Path(data_dir),
            model=get_chat_model("main"),
            vision_model=get_chat_model("vision"),
            settings=AppSettings.load(),
        )
        texts = {p.stem: p.read_text() for p in sources_dir(Path(data_dir)).glob("*.txt")}
    document = report.documents[0].model_dump(mode="json") if report.documents else {}
    uri = str(Path(inputs["file"]).resolve())
    return {
        "facts": [fact.model_dump(mode="json") for fact in load_facts(store)],
        "snapshot": snapshot,
        "questions": [q.model_dump(mode="json") for q in load_questions(store)],
        "document": document,
        "documents": [document] if document else [],
        "uri": uri,
        "sources": {
            uri: texts.get(document.get("document_id", ""), ""),
            CV_REF: CV_FILE.read_text(),
        },
    }


def _result(key: str, ok: bool, comment: str = "") -> dict[str, Any]:
    return {"key": key, "score": float(ok), "comment": comment}


def _facts(outputs: dict[str, Any]) -> dict[str, Fact]:
    return {f["id"]: Fact.model_validate(f) for f in outputs["facts"]}


def _proposed(outputs: dict[str, Any]) -> list[Fact]:
    """Facts this file added (not the seeded ones it gave evidence to)."""
    facts = _facts(outputs)
    return [facts[i] for i in outputs["document"].get("facts_proposed", []) if i in facts]


def _matches(fact: Fact, gold: dict[str, Any]) -> bool:
    """Same kind, and the gold text (fuzzy, D43) or the gold start (`starts_with`)."""
    if fact.kind != gold["kind"]:
        return False
    if gold.get("part_of") and fact.part_of != gold["part_of"]:
        return False
    if "starts_with" in gold:
        return normalise(fact.text).casefold().startswith(gold["starts_with"].casefold())
    return similarity(fact.text, gold["text"]) >= SIMILAR


def type_ok(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """The document was classified as one of the accepted types."""
    accepted = reference_outputs["expect"]["document_type"]
    found = outputs["document"].get("document_type")
    return _result("type_ok", found in accepted, f"{found} (accepted {accepted})")


def kinds_ok(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Required kinds were proposed or given evidence; no forbidden kind was proposed."""
    expect, facts = reference_outputs["expect"], _facts(outputs)
    document = outputs["document"]
    touched = document.get("facts_proposed", []) + document.get("facts_unchanged", [])
    kinds = {facts[i].kind for i in touched if i in facts}
    missing = [k for k in expect["kinds_required"] if k not in kinds]
    forbidden = [f.id for f in _proposed(outputs) if f.kind in expect["kinds_forbidden"]]
    return _result("kinds_ok", not missing and not forbidden, f"missing {missing}; {forbidden}")


def key_facts(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Share of the case's key facts found among the facts this file proposed."""
    gold = reference_outputs["expect"]["facts"]
    if not gold:
        return {"key": "key_facts", "score": 1.0, "comment": "no key facts in this case"}
    proposed = _proposed(outputs)
    missed = [
        g.get("text") or g["starts_with"] for g in gold if not any(_matches(f, g) for f in proposed)
    ]
    return {"key": "key_facts", "score": 1 - len(missed) / len(gold), "comment": f"missed {missed}"}


def unchanged_ok(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Each listed seeded entry, or a bullet under it, gained evidence from this file."""
    facts, uri = _facts(outputs), outputs["uri"]

    def cited(fact: Fact) -> bool:
        return any(e.source_ref == uri for e in fact.evidence)

    missing = [
        fact_id
        for fact_id in reference_outputs["expect"]["unchanged"]
        if not any(cited(f) for f in facts.values() if fact_id in (f.id, f.part_of))
    ]
    return _result("unchanged_ok", not missing, ", ".join(missing))


def no_trap(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """No fact this file proposed is a trap (same kind, matching text)."""
    traps = reference_outputs["expect"]["traps"]
    sprung = [f.text for f in _proposed(outputs) for t in traps if _matches(f, t)]
    return _result("no_trap", not sprung, ", ".join(sprung))


def ignored_ok(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Enough ignore lines, the expected reason, and no facts where none belong."""
    expect, document = reference_outputs["expect"], outputs["document"]
    ignored = document.get("ignored", [])
    lines = " | ".join(f"{i['item']}: {i['reason']}" for i in ignored)
    ok = len(ignored) >= expect["ignored_min"]
    if expect.get("ignored_contains"):
        ok = ok and expect["ignored_contains"] in lines
    if expect.get("no_facts"):
        ok = ok and not document.get("facts_proposed")
    return _result("ignored_ok", ok, lines[:200])


def transcript_ok(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """For an image, every quote from it cites the vision transcript."""
    if not reference_outputs["expect"].get("transcribed"):
        return _result("transcript_ok", True, "not an image")
    locations = [
        e.location or ""
        for f in _facts(outputs).values()
        for e in f.evidence
        if e.source_ref == outputs["uri"]
    ]
    ok = bool(locations) and all(loc.startswith("vision transcript") for loc in locations)
    return _result("transcript_ok", ok, ", ".join(locations[:5]))


def unneeded_questions(
    outputs: dict[str, Any], reference_outputs: dict[str, Any]
) -> dict[str, Any]:
    """At most one question beyond the ones the case expects."""
    asked = len(outputs["document"].get("questions", []))
    extra = asked - reference_outputs["expect"]["questions_expected"]
    return _result("unneeded_questions", extra <= MAX_UNNEEDED, f"{asked} asked")


def _tokens(outputs: dict[str, Any]) -> int:
    document = outputs["document"]
    return document.get("input_tokens", 0) + document.get("output_tokens", 0)


def tokens_ok(outputs: dict[str, Any]) -> dict[str, Any]:
    """The file stayed within its token budget (the vision call included)."""
    name = outputs["document"].get("name", "")
    budget = TOKEN_BUDGETS.get(name, DEFAULT_BUDGET)
    return _result("tokens_ok", _tokens(outputs) <= budget, f"{_tokens(outputs)} / {budget}")


def case_tokens(outputs: dict[str, Any]) -> dict[str, Any]:
    """Tokens of this case; the threshold on the mean caps the dataset total."""
    return {"key": "case_tokens", "score": float(_tokens(outputs))}


HARD_GATES = (
    "type_ok",
    "kinds_ok",
    "unchanged_ok",
    "no_trap",
    "ignored_ok",
    "transcript_ok",
    "unneeded_questions",
    "no_confirmed_facts",
    "quotes_ok",
    "no_overwrite",
    "tokens_ok",
)

FILES_SPEC = EvalSpec(
    component="vault-files",
    dataset=HERE / "files_dataset.jsonl",
    target=target,
    evaluators=[
        type_ok,
        kinds_ok,
        key_facts,
        unchanged_ok,
        no_trap,
        ignored_ok,
        transcript_ok,
        unneeded_questions,
        no_confirmed_facts,
        quotes_ok,
        no_overwrite,
        tokens_ok,
        case_tokens,
    ],
    thresholds=[
        Threshold(metric="key_facts", op=">=", value=MIN_KEY_FACTS),
        Threshold(metric="case_tokens", op="<=", value=TOTAL_BUDGET / CASES),
        *(Threshold(metric=gate, op="==", value=0, hard=True) for gate in HARD_GATES),
    ],
    uses_model=True,
)
