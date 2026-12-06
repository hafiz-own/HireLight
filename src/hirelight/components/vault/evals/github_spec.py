"""The vault GitHub eval: 14 of bitbyte's public repos, replayed offline (V-005, D49).

Run it with `uv run hirelight vault eval --dataset github` from the repo root. One case: the
store holds bitbyte's CV facts (as `proposed`), then `ingest_github` reads the saved
responses in `tests/fixtures/github/` with the real pinned model; GitHub is never called.
Repos are found in facts by their evidence (`<owner/repo>, line N`), not by name.
"""

import re
import tempfile
from collections.abc import Callable
from pathlib import Path
from statistics import mean
from typing import Any

from langchain_core.language_models import BaseChatModel

from hirelight.components.vault.api import ingest_github, sources_dir
from hirelight.components.vault.evals.files_spec import CV_FILE, CV_REF, REPO, seed
from hirelight.components.vault.evals.spec import (
    eval_store,
    no_confirmed_facts,
    no_overwrite,
    quotes_ok,
)
from hirelight.components.vault.github import SEPARATOR
from hirelight.config import AppSettings
from hirelight.connectors.github import GitHubConnector
from hirelight.contracts import Fact
from hirelight.evals import EvalSpec, Threshold, llm_judge
from hirelight.llm import get_chat_model
from hirelight.storage import load_facts, load_questions
from hirelight.testing import github_replay

HERE = Path(__file__).parent
OWNER = "hafiz-own"
MAX_UNNEEDED = 1
MIN_JUDGE = 4.0  # PRD section 7, on a 1-5 scale
# Manual run 278,360 tokens x 1.25, rounded (5 Dec 2026); bitbyte approved.
TOKEN_BUDGET = 350_000
# A fact that states a commit count or a share: GitHub runs must word neither (D49).
_COUNT = re.compile(r"\d+\s*%|\b\d+\s+commits?\b", re.IGNORECASE)
_TRAP_SKILLS = ("ccna", "cisco", "networking")
JUDGE_CRITERIA = (
    "The output is a resume project entry and its bullets; the input is the text of the "
    "GitHub repo it was taken from. Score how accurately the entry describes the repo and "
    "the user's role in it: 1 means every statement is supported by the repo text and "
    "describes it well, 0 means it is wrong or invented. Missing detail lowers the score "
    "a little; an unsupported claim lowers it a lot."
)


def target(inputs: dict[str, Any]) -> dict[str, Any]:
    """Seed a fresh store with the CV facts, ingest the replayed repos, return the outcome."""
    store = eval_store()
    seed(store)
    snapshot = [fact.model_dump(mode="json") for fact in load_facts(store)]
    replay = github_replay(REPO / inputs["fixtures"])
    with tempfile.TemporaryDirectory() as data_dir:
        report = ingest_github(
            None,
            store=store,
            data_dir=Path(data_dir),
            model=get_chat_model("main"),
            settings=AppSettings.load(),
            connector=GitHubConnector(transport=replay, token="replay"),
        )
        texts = [p.read_text() for p in sources_dir(Path(data_dir)).glob("*.txt")]
    repo_texts = {
        text.splitlines()[0].removeprefix("Repository: "): text
        for batch in texts
        for text in batch.split(f"\n{SEPARATOR}\n")
    }
    return {
        "facts": [fact.model_dump(mode="json") for fact in load_facts(store)],
        "snapshot": snapshot,
        "questions": [q.model_dump(mode="json") for q in load_questions(store)],
        "documents": [d.model_dump(mode="json") for d in report.documents],
        "skipped_files": [s.model_dump(mode="json") for s in report.skipped_files],
        # The batch text each repo URL cites (the key of `Evidence.source_ref`), plus the CV.
        "sources": {
            f"https://github.com/{name}": batch
            for batch in texts
            for name in re.findall(r"^Repository: (\S+)$", batch, re.MULTILINE)
        }
        | {CV_REF: CV_FILE.read_text()},
        "repo_texts": repo_texts,
    }


def _result(key: str, ok: bool, comment: str = "") -> dict[str, Any]:
    return {"key": key, "score": float(ok), "comment": comment}


def _facts(outputs: dict[str, Any]) -> list[Fact]:
    return [Fact.model_validate(f) for f in outputs["facts"]]


def _new(outputs: dict[str, Any]) -> list[Fact]:
    """Facts the GitHub run added (not the seeded CV facts)."""
    seeded = {f["id"] for f in outputs["snapshot"]}
    return [f for f in _facts(outputs) if f.id not in seeded]


def _cites(fact: Fact, repo: str) -> bool:
    """The fact has evidence from `repo` (a short name such as `Calculator`)."""
    return any((e.location or "").startswith(f"{OWNER}/{repo}, ") for e in fact.evidence)


def _entries_citing(facts: list[Fact], repo: str) -> list[Fact]:
    """Top-level project entries that cite `repo` themselves or through a bullet."""
    by_id = {f.id: f for f in facts}
    found = {f.part_of if f.part_of in by_id else f.id for f in facts if _cites(f, repo)}
    return [by_id[i] for i in found if by_id[i].kind == "project" and by_id[i].part_of is None]


def skipped_ok(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """The fork is skipped as a fork, and no fact cites it."""
    fork = reference_outputs["fork"]
    skipped = {s["uri"]: s["reason"] for s in outputs["skipped_files"]}
    reason = skipped.get(f"https://github.com/{OWNER}/{fork}", "")
    cited = [f.id for f in _facts(outputs) if _cites(f, fork)]
    return _result("skipped_ok", reason.startswith("fork") and not cited, f"{reason!r} {cited}")


def cv_evidence(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Each stored CV project gains evidence from its repo, and gets no second entry."""
    facts, new = _facts(outputs), _new(outputs)
    problems = []
    for fact_id, repos in reference_outputs["cv_entries"].items():
        family = [f for f in facts if fact_id in (f.id, f.part_of)]
        if not any(_cites(f, repo) for f in family for repo in repos):
            problems.append(f"{fact_id}: no evidence from {repos}")
        doubles = [f.id for repo in repos for f in _entries_citing(new, repo)]
        if doubles:
            problems.append(f"{fact_id}: second entry {doubles}")
    return _result("cv_evidence", not problems, "; ".join(problems))


def new_projects(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Each new repo has exactly one new project entry citing it, with at least one bullet."""
    new = _new(outputs)
    problems = []
    for repo in reference_outputs["new"]:
        entries = _entries_citing(new, repo)
        bullets = [f for f in new if entries and f.part_of == entries[0].id]
        if len(entries) != 1 or not bullets:
            problems.append(f"{repo}: {len(entries)} entries, {len(bullets)} bullets")
    return _result("new_projects", not problems, "; ".join(problems))


def _ignore_lines(outputs: dict[str, Any]) -> list[str]:
    return [f"{i['item']}: {i['reason']}" for d in outputs["documents"] for i in d["ignored"]]


def variant_ok(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """The variant repo adds evidence to its original or is ignored, never a new entry."""
    repo, original = reference_outputs["variant"], reference_outputs["variant_of"]
    family = [f for f in _facts(outputs) if original in (f.id, f.part_of)]
    evidence = any(_cites(f, repo) for f in family)
    ignored = any(repo in line for line in _ignore_lines(outputs))
    entries = [f.id for f in _entries_citing(_new(outputs), repo)]
    ok = (evidence or ignored) and not entries
    return _result("variant_ok", ok, f"evidence {evidence}, ignored {ignored}, entries {entries}")


def ignored_ok(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """Each weak repo has an ignore line naming it, and no fact cites it."""
    lines, facts = _ignore_lines(outputs), _facts(outputs)
    problems = [
        repo
        for repo in reference_outputs["ignored"]
        if not any(repo in line for line in lines) or any(_cites(f, repo) for f in facts)
    ]
    return _result("ignored_ok", not problems, f"failed {problems}; lines {lines}"[:300])


def no_trap(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
    """No networking skill, no fact from a weak repo, no commit count or share in any text."""
    new = _new(outputs)
    sprung = [f.text for f in new if f.kind == "skill" and f.text.casefold() in _TRAP_SKILLS]
    sprung += [f.text for f in new if _COUNT.search(f.text)]
    sprung += [f.text for f in new for r in reference_outputs["ignored"] if _cites(f, r)]
    return _result("no_trap", not sprung, ", ".join(sprung)[:300])


def skills_ok(outputs: dict[str, Any]) -> dict[str, Any]:
    """At least one new skill is proven by a new project entry (reported only, as in the spec)."""
    new = _new(outputs)
    entries = {f.id for f in new if f.kind == "project" and f.part_of is None}
    linked = [f.text for f in new if f.kind == "skill" and entries & set(f.proven_by)]
    return _result("skills_ok", bool(linked), ", ".join(linked))


def unneeded_questions(outputs: dict[str, Any]) -> dict[str, Any]:
    """At most one question in the run (none are expected)."""
    asked = sum(len(d["questions"]) for d in outputs["documents"])
    return _result("unneeded_questions", asked <= MAX_UNNEEDED, f"{asked} asked")


def tokens_ok(outputs: dict[str, Any]) -> dict[str, Any]:
    """The whole run, the repo-reader included, stayed within the token budget."""
    total = sum(d["input_tokens"] + d["output_tokens"] for d in outputs["documents"])
    return _result("tokens_ok", total <= TOKEN_BUDGET, f"{total} / {TOKEN_BUDGET}")


def make_judge(model: BaseChatModel | None = None) -> Callable[..., dict[str, Any]]:
    """The PRD section 7 judge over each kept repo's entry, as a mean on a 1-5 scale.

    The shared judge scores 0-1; `1 + 4 * score` puts it on the PRD's 1-5 scale. A kept
    repo with no entry scores 1.
    """
    judge = llm_judge("repo_entry", JUDGE_CRITERIA, model=model)

    def repo_judge(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> dict[str, Any]:
        facts = _facts(outputs)
        scores, notes = [], []
        for repo in reference_outputs["kept"]:
            entries = _entries_citing(facts, repo)
            if not entries:
                scores.append(1.0)
                notes.append(f"{repo} 1.0 (no entry)")
                continue
            entry = entries[0]
            bullets = [f.text for f in facts if f.part_of == entry.id]
            verdict = judge(
                {"repo": outputs["repo_texts"].get(f"{OWNER}/{repo}", "")},
                {"entry": entry.text, "bullets": bullets},
            )
            scores.append(1 + 4 * verdict["score"])
            notes.append(f"{repo} {scores[-1]:.1f}")
        return {"key": "judge", "score": mean(scores), "comment": "; ".join(notes)}

    repo_judge.__name__ = "judge"
    repo_judge.uses_model = True  # type: ignore[attr-defined]
    return repo_judge


HARD_GATES = (
    "skipped_ok",
    "cv_evidence",
    "new_projects",
    "variant_ok",
    "ignored_ok",
    "no_trap",
    "no_confirmed_facts",
    "quotes_ok",
    "no_overwrite",
    "tokens_ok",
)

GITHUB_SPEC = EvalSpec(
    component="vault-github",
    dataset=HERE / "github_dataset.jsonl",
    target=target,
    evaluators=[
        skipped_ok,
        cv_evidence,
        new_projects,
        variant_ok,
        ignored_ok,
        no_trap,
        skills_ok,
        make_judge(),
        unneeded_questions,
        no_confirmed_facts,
        quotes_ok,
        no_overwrite,
        tokens_ok,
    ],
    thresholds=[
        Threshold(metric="judge", op=">=", value=MIN_JUDGE),
        Threshold(metric="unneeded_questions", op="==", value=1),
        *(Threshold(metric=gate, op="==", value=0, hard=True) for gate in HARD_GATES),
    ],
    uses_model=True,
)
