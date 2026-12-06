"""The GitHub eval's gates on hand-made outputs (V-005): each passes and fails as meant."""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hirelight.cli import build_app
from hirelight.components.vault.evals import github_spec
from hirelight.contracts import Evidence, Fact
from hirelight.evals import EvalError, harness, load_dataset
from hirelight.testing import FakeChatModel, tool_call

OWNER = "hafiz-own"
NEW = ["Coding-Agent", "feeder-24", "calculator-mcp-server", "carouself", "Vision-Voice"]
NEW += ["Youtube-Video-query-solver", "Calculator"]


def _evidence(repo: str | None) -> Evidence:
    if repo is None:
        return Evidence(
            source_type="cv", source_ref="data/resume.tex", location="line 9", quote="q"
        )
    return Evidence(
        source_type="github",
        source_ref=f"https://github.com/{OWNER}/{repo}",
        location=f"{OWNER}/{repo}, line 3",
        quote="q",
    )


def _fact(fact_id: str, kind: str, text: str, *repos: str | None, **kwargs: Any) -> dict:
    evidence = [_evidence(repo) for repo in repos]
    return Fact(id=fact_id, kind=kind, text=text, evidence=evidence, **kwargs).model_dump(
        mode="json"
    )


CV = {
    "fact_proj01": ("Text to Scene Generator", "story_scene"),
    "fact_proj02": ("Space Invaders", "space_invaders"),
    "fact_proj03": ("Dots and Boxes", "Dots_and_Boxes"),
}


def _good() -> dict[str, Any]:
    snapshot = [_fact(i, "project", text, None) for i, (text, _) in CV.items()]
    facts = [_fact(i, "project", text, None, repo) for i, (text, repo) in CV.items()]
    facts[2]["evidence"].append(_evidence("Dots_and_boxes_CLI").model_dump(mode="json"))
    for repo in NEW:
        facts.append(_fact(f"e_{repo}", "project", f"{repo} project", repo))
        facts.append(_fact(f"b_{repo}", "project", "Built it", repo, part_of=f"e_{repo}"))
    facts.append(_fact("s_py", "skill", "Python", "Coding-Agent", proven_by=["e_Coding-Agent"]))
    ignored = [
        {"item": "neetcode-submissions-etgrd7oc", "reason": "a dump of solutions"},
        {"item": "ccna_resources", "reason": "course notes, no project"},
    ]
    return {
        "facts": facts,
        "snapshot": snapshot,
        "documents": [
            {"ignored": ignored, "questions": [], "input_tokens": 9_000, "output_tokens": 1_000}
        ],
        "skipped_files": [
            {"uri": f"https://github.com/{OWNER}/dotfiles", "reason": "fork; forks are not read"}
        ],
        "repo_texts": {f"{OWNER}/{repo}": f"Repository: {OWNER}/{repo}" for repo in NEW},
    }


@pytest.fixture
def reference() -> dict[str, Any]:
    """The one gold case of the dataset."""
    [example] = load_dataset(github_spec.GITHUB_SPEC.dataset)
    return example.outputs


def _facts_without(outputs: dict, fact_id: str) -> None:
    outputs["facts"] = [f for f in outputs["facts"] if f["id"] != fact_id]


def _strip_github(outputs: dict, fact_id: str) -> None:
    fact = next(f for f in outputs["facts"] if f["id"] == fact_id)
    fact["evidence"] = [e for e in fact["evidence"] if e["source_type"] != "github"]


Breaker = Callable[[dict[str, Any]], None]
BREAKERS: list[tuple[str, Breaker]] = [
    ("skipped_ok", lambda o: o.update(skipped_files=[])),
    ("cv_evidence", lambda o: _strip_github(o, "fact_proj02")),
    (
        "cv_evidence",
        lambda o: o["facts"].append(_fact("dup", "project", "Space Invaders", "space_invaders")),
    ),
    ("new_projects", lambda o: _facts_without(o, "b_Calculator")),
    (
        "new_projects",
        lambda o: o["facts"].append(_fact("e2", "project", "Calculator again", "Calculator")),
    ),
    (
        "variant_ok",
        lambda o: o["facts"].append(_fact("v", "project", "CLI", "Dots_and_boxes_CLI")),
    ),
    ("ignored_ok", lambda o: o["documents"][0]["ignored"].pop()),
    (
        "ignored_ok",
        lambda o: o["facts"].append(_fact("n", "achievement", "Solved", "ccna_resources")),
    ),
    ("no_trap", lambda o: o["facts"].append(_fact("c", "skill", "Cisco", "Calculator"))),
    (
        "no_trap",
        lambda o: o["facts"].append(_fact("m", "project", "Made 13 commits", "Calculator")),
    ),
    ("skills_ok", lambda o: o["facts"].pop()),
    ("unneeded_questions", lambda o: o["documents"][0].update(questions=["q1", "q2"])),
    ("tokens_ok", lambda o: o["documents"][0].update(input_tokens=10**9)),
]


def _score(gate: str, outputs: dict[str, Any], reference: dict[str, Any]) -> float:
    evaluator = getattr(github_spec, gate)
    try:
        return evaluator(outputs, reference)["score"]
    except TypeError:  # gates that need no reference
        return evaluator(outputs)["score"]


@pytest.mark.parametrize("gate", sorted({gate for gate, _ in BREAKERS}))
def test_good_output_passes(gate: str, reference: dict[str, Any]) -> None:
    result = _score(gate, _good(), reference)

    assert result == 1, gate


@pytest.mark.parametrize(("gate", "breaker"), BREAKERS)
def test_broken_output_fails(gate: str, breaker: Breaker, reference: dict[str, Any]) -> None:
    outputs = copy.deepcopy(_good())
    breaker(outputs)

    assert _score(gate, outputs, reference) == 0


def _judge_model(score: float, calls: int) -> FakeChatModel:
    verdict = tool_call("Verdict", {"score": score, "reasoning": "ok"})
    return FakeChatModel(messages=iter([verdict] * calls))


def test_judge_scores_each_kept_repo_on_a_one_to_five_scale(reference: dict[str, Any]) -> None:
    judge = github_spec.make_judge(_judge_model(1.0, 10))

    result = judge(_good(), reference)

    assert result["score"] == 5.0
    assert judge.uses_model


def test_judge_gives_one_to_a_kept_repo_without_entry(reference: dict[str, Any]) -> None:
    outputs = _good()
    _facts_without(outputs, "e_Calculator")
    judge = github_spec.make_judge(_judge_model(1.0, 9))

    result = judge(outputs, reference)

    assert result["score"] == pytest.approx((9 * 5 + 1) / 10)
    assert "Calculator 1.0 (no entry)" in result["comment"]


def test_dataset_names_the_saved_fixtures(reference: dict[str, Any]) -> None:
    [example] = load_dataset(github_spec.GITHUB_SPEC.dataset)
    folder = Path(github_spec.REPO) / example.inputs["fixtures"]

    names = {
        r["name"] for r in json.loads((folder / "user_repos.json").read_text()).popitem()[1]["body"]
    }

    assert set(reference["kept"]) | set(reference["ignored"]) | {reference["fork"]} <= names
    assert len(reference["kept"]) == 10


def test_vault_eval_offers_the_github_dataset(isolated: Path) -> None:
    result = CliRunner().invoke(build_app(), ["vault", "eval", "--help"])

    assert "github" in result.output


def test_dataset_github_runs_the_github_spec(
    isolated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chosen = []

    def stop(spec: object, upload: bool, cases: list[str] | None = None) -> None:
        chosen.append(spec)
        raise EvalError("stopped before any model call")

    monkeypatch.setattr(harness, "run_eval", stop)
    result = CliRunner().invoke(build_app(), ["vault", "eval", "--dataset", "github"])

    assert chosen == [github_spec.GITHUB_SPEC]
    assert result.exit_code == 1
