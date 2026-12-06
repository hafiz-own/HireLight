"""Tests for the eval harness: dataset loading, thresholds, reports and pinning."""

import json
from collections.abc import Callable
from pathlib import Path

import langsmith.client
import pytest
from langsmith import run_trees

from hirelight.evals import (
    EvalError,
    EvalReport,
    EvalSpec,
    MetricResult,
    Threshold,
    format_report,
    harness,
    load_dataset,
    run_eval,
)
from hirelight.llm import ModelNotPinnedError
from hirelight.log import masking_client


def _metric(report: EvalReport, name: str) -> MetricResult:
    return next(m for m in report.metrics if m.metric == name)


def test_toy_eval_passes(toy_spec: Callable[..., EvalSpec], pinned: Path) -> None:
    report = run_eval(toy_spec())

    assert report.examples == 3
    assert report.pinned_model == "fake-pinned"
    exact = _metric(report, "exact_match")
    assert exact.score == pytest.approx(2 / 3)
    assert exact.passed
    assert _metric(report, "no_empty_answer").score == 0
    assert _metric(report, "helpful").score == 1.0  # shown without a threshold
    assert report.passed
    assert [(f.example, f.metric) for f in report.failures] == [(3, "exact_match")]
    assert "expected '7', got '6'" in report.failures[0].comment
    saved = Path(report.saved_to)
    assert saved.parent == pinned / "data" / "evals" / "toy"
    assert json.loads(saved.read_text())["passed"] is True


def test_threshold_too_high_fails(toy_spec: Callable[..., EvalSpec], pinned: Path) -> None:
    spec = toy_spec(thresholds=[Threshold(metric="exact_match", op=">=", value=0.9)])
    report = run_eval(spec)
    assert not _metric(report, "exact_match").passed
    assert not report.passed


def test_hard_gate_fails_on_one_failure(toy_spec: Callable[..., EvalSpec], pinned: Path) -> None:
    report = run_eval(toy_spec(answers=("4", "", "7")))
    gate = _metric(report, "no_empty_answer")
    assert gate.score == 1
    assert not gate.passed
    assert not report.passed


def test_metric_without_scores_fails(toy_spec: Callable[..., EvalSpec], pinned: Path) -> None:
    spec = toy_spec(thresholds=[Threshold(metric="missing", op=">=", value=0.5)])
    report = run_eval(spec)
    missing = _metric(report, "missing")
    assert missing.score is None
    assert not missing.passed
    assert any(f.comment == "no scores" for f in report.failures)


def test_target_error_counts_as_failure(toy_spec: Callable[..., EvalSpec], pinned: Path) -> None:
    report = run_eval(toy_spec(answers=("4", None, "7")))
    exact = _metric(report, "exact_match")
    assert exact.score == pytest.approx(2 / 3)
    failures = [f for f in report.failures if f.example == 2]
    assert {f.metric for f in failures} == {"exact_match", "no_empty_answer"}
    assert all("model unavailable" in f.comment for f in failures)
    assert not report.passed  # the hard gate counts the crashed example


def test_evaluator_error_counts_as_failure(toy_spec: Callable[..., EvalSpec], pinned: Path) -> None:
    def flaky(inputs: dict) -> dict:
        if inputs["question"] == "3+3":
            raise ValueError("evaluator broke")
        return {"key": "flaky", "score": 1}

    spec = toy_spec(
        evaluators=[flaky], thresholds=[Threshold(metric="flaky", op="==", value=0, hard=True)]
    )
    report = run_eval(spec)
    assert _metric(report, "flaky").score == 1
    assert [(f.example, f.comment) for f in report.failures] == [(2, "no score")]


@pytest.mark.parametrize("implied_by_judge", [False, True])
def test_pinning_required(
    toy_spec: Callable[..., EvalSpec], model_env: Path, implied_by_judge: bool
) -> None:
    calls: list[dict] = []

    def target(inputs: dict) -> dict:
        calls.append(inputs)
        return {"answer": "4"}

    spec = toy_spec(target=target)  # the toy evaluators include an llm_judge
    if not implied_by_judge:
        spec.evaluators = spec.evaluators[:1]
        spec.uses_model = True
    with pytest.raises(ModelNotPinnedError):
        run_eval(spec)
    assert calls == []


def test_upload_needs_key_in_dotenv(
    toy_spec: Callable[..., EvalSpec], pinned: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A key in the shell does not count: uploads use only the `.env` key (D41)."""
    monkeypatch.setenv("LANGSMITH_API_KEY", "shell-key")
    (pinned / ".env").write_text("LANGSMITH_API_KEY=changeme\n")
    with pytest.raises(EvalError, match=r"LANGSMITH_API_KEY in \.env"):
        run_eval(toy_spec(), upload=True)


def test_dataset_stable_ids(toy_spec: Callable[..., EvalSpec]) -> None:
    dataset = toy_spec().dataset
    first, second = load_dataset(dataset), load_dataset(dataset)
    assert [e.id for e in first] == [e.id for e in second]
    assert len({e.id for e in first}) == 3
    assert first[0].inputs == {"question": "2+2"}
    assert first[0].outputs == {"answer": "4"}


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('{"inputs": {"q": 1}}\n{not json\n', ":2: not valid JSON"),
        ('{"inputs": {"q": 1}}\n\n{"outputs": {}}\n', ":3: needs an 'inputs' object"),
        ("\n\n", "dataset is empty"),
    ],
)
def test_dataset_errors(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text(content)
    with pytest.raises(EvalError, match=message):
        load_dataset(path)


def test_dataset_missing_file(tmp_path: Path) -> None:
    with pytest.raises(EvalError, match="not found"):
        load_dataset(tmp_path / "nope.jsonl")


def test_format_report(toy_spec: Callable[..., EvalSpec], pinned: Path) -> None:
    text = format_report(run_eval(toy_spec()))
    assert "Eval: toy  (3 examples, model: fake-pinned)" in text
    assert "exact_match" in text
    assert ">= 0.60" in text
    assert "== 0 (hard)" in text
    assert "PASS" in text
    assert "example 3  exact_match: expected '7', got '6'" in text
    assert "Saved: " in text


def test_offline_eval_sends_nothing(
    toy_spec: Callable[..., EvalSpec], pinned: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even with tracing on, an offline eval posts no runs (LangChain calls included)."""
    (pinned / ".env").write_text("LANGSMITH_TRACING=true\nLANGSMITH_API_KEY=test\n")
    sent: list[str] = []
    for method in ("create_run", "update_run", "create_feedback", "multipart_ingest"):
        monkeypatch.setattr(
            langsmith.client.Client, method, lambda self, *a, _m=method, **k: sent.append(_m)
        )
    assert run_eval(toy_spec()).passed
    assert sent == []


class _CapturingClient:
    """Stands in for the LangSmith client during `_sync_dataset`."""

    def __init__(self) -> None:
        self.created: list[dict] = []

    def has_dataset(self, dataset_name: str) -> bool:
        return True

    def list_examples(self, dataset_name: str) -> list:
        return []

    def create_examples(self, dataset_name: str, examples: list[dict]) -> None:
        self.created.extend(examples)


def test_upload_masks_examples_and_uses_masking_client(
    toy_spec: Callable[..., EvalSpec],
    pinned: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`--upload` masks dataset examples and hands `evaluate` the masking client."""
    dataset = tmp_path / "contact.jsonl"
    dataset.write_text(
        json.dumps({"inputs": {"question": "x@y.com"}, "outputs": {"answer": "0300-1234567"}})
    )
    (pinned / ".env").write_text("LANGSMITH_API_KEY=test\n")
    capturing = _CapturingClient()
    seen: dict = {}
    monkeypatch.setattr(harness, "masking_client", lambda: capturing)

    def fake_evaluate(target: Callable, **kwargs: object) -> list:
        seen.update(kwargs)
        return []

    monkeypatch.setattr(harness, "evaluate", fake_evaluate)
    run_eval(toy_spec(dataset=dataset, thresholds=[]), upload=True)

    assert capturing.created[0]["inputs"] == {"question": "<email>"}
    assert capturing.created[0]["outputs"] == {"answer": "<phone>"}
    assert seen["client"] is capturing
    assert seen["data"] == "hirelight-toy"
    assert seen["upload_runs"] is True


def test_masking_client_masks_and_becomes_global(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGSMITH_API_KEY", "test")
    client = masking_client()
    assert run_trees.get_cached_client() is client
    assert client._anonymizer({"a": ["x@y.com"]}) == {"a": ["<email>"]}


@pytest.mark.parametrize(
    ("op", "score", "passes"),
    [
        (">=", sum([0.95, 0.95, 0.95]) / 3, True),  # 0.9499999999999998, float noise only
        (">=", 0.949, False),
        ("<=", 0.95 + 1e-12, True),
        ("==", 0.1 + 0.2, True),
    ],
)
def test_threshold_ignores_float_noise(op: str, score: float, passes: bool) -> None:
    assert Threshold(metric="m", op=op, value=0.3 if op == "==" else 0.95).passes(score) is passes


def test_repetitions_run_each_example_n_times(
    toy_spec: Callable[..., EvalSpec], pinned: Path
) -> None:
    calls: list[str] = []
    spec = toy_spec(repetitions=3, evaluators=[exact_match_counting(calls)])
    report = run_eval(spec)
    assert sorted(calls) == sorted(["2+2", "3+3", "3+4"] * 3)
    assert report.repetitions == 3
    assert len(report.cases) == 9
    assert {(c.example, c.run) for c in report.cases} == {
        (e, r) for e in (1, 2, 3) for r in (1, 2, 3)
    }


def exact_match_counting(calls: list[str]) -> Callable[..., dict]:
    def exact(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
        calls.append(inputs["question"])
        return {"key": "exact_match", "score": outputs["answer"] == reference_outputs["answer"]}

    return exact


def test_one_failing_run_fails_a_hard_gate_and_names_the_run(
    toy_spec: Callable[..., EvalSpec], pinned: Path
) -> None:
    seen: dict[str, int] = {}

    def target(inputs: dict) -> dict:
        seen[inputs["question"]] = seen.get(inputs["question"], 0) + 1
        empty = inputs["question"] == "3+3" and seen["3+3"] == 2
        return {"answer": "" if empty else "x"}

    report = run_eval(
        toy_spec(
            target=target,
            repetitions=3,
            evaluators=[no_empty],
            thresholds=[Threshold(metric="no_empty_answer", op="==", value=0, hard=True)],
        )
    )
    gate = _metric(report, "no_empty_answer")
    assert gate.score == 1
    assert not gate.passed
    assert [(f.example, f.run) for f in report.failures] == [(2, 2)]
    assert "example 2 run 2" in format_report(report)


def no_empty(outputs: dict) -> dict:
    return {"key": "no_empty_answer", "score": bool(outputs["answer"])}


def test_worst_is_the_lowest_run_mean(toy_spec: Callable[..., EvalSpec], pinned: Path) -> None:
    runs: dict[str, int] = {}

    def target(inputs: dict) -> dict:
        runs[inputs["question"]] = runs.get(inputs["question"], 0) + 1
        right = {"2+2": "4", "3+3": "6", "3+4": "7"}[inputs["question"]]
        wrong_once = inputs["question"] == "2+2" and runs["2+2"] == 3
        return {"answer": "0" if wrong_once else right}

    spec = toy_spec(target=target, repetitions=3, evaluators=[exact_match_counting([])])
    exact = _metric(run_eval(spec), "exact_match")
    assert exact.score == pytest.approx(8 / 9)
    assert exact.worst == pytest.approx(2 / 3)
    assert "worst" in format_report(run_eval(spec))


def test_outputs_saved_per_example_and_run(toy_spec: Callable[..., EvalSpec], pinned: Path) -> None:
    report = run_eval(toy_spec(answers=("4", None, "7"), repetitions=2))
    folder = Path(report.outputs_dir)
    assert folder.parent == Path(report.saved_to).parent
    assert sorted(p.name for p in folder.iterdir()) == [
        "1-1.json",
        "1-2.json",
        "3-1.json",
        "3-2.json",
    ]
    assert json.loads((folder / "3-2.json").read_text()) == {"answer": "7"}
    assert str(folder) in format_report(report)


def test_preflight_runs_first_and_can_stop_the_run(
    toy_spec: Callable[..., EvalSpec], pinned: Path
) -> None:
    order: list[str] = []

    def target(inputs: dict) -> dict:
        order.append("target")
        return {"answer": "4"}

    run_eval(toy_spec(target=target, preflight=lambda: order.append("preflight")))
    assert order[0] == "preflight"

    def refuse() -> None:
        raise EvalError("start Ollama")

    order.clear()
    with pytest.raises(EvalError, match="start Ollama"):
        run_eval(toy_spec(target=target, preflight=refuse))
    assert order == []


def test_cases_carry_the_case_name(
    toy_spec: Callable[..., EvalSpec], pinned: Path, tmp_path: Path
) -> None:
    dataset = tmp_path / "cases.jsonl"
    dataset.write_text(
        '{"inputs": {"question": "2+2"}, "outputs": {"answer": "4"}, "metadata": {"case": "a"}}\n'
        '{"inputs": {"question": "3+3"}, "outputs": {"answer": "6"}}\n'
    )
    report = run_eval(toy_spec(answers=("4", "6", "7"), dataset=dataset))
    assert [(c.example, c.case) for c in report.cases] == [(1, "a"), (2, "")]
    assert report.cases[0].scores["exact_match"] == 1.0


def test_threshold_can_judge_only_named_cases(
    toy_spec: Callable[..., EvalSpec], pinned: Path, tmp_path: Path
) -> None:
    dataset = tmp_path / "cases.jsonl"
    dataset.write_text(
        '{"inputs": {"question": "2+2"}, "outputs": {"answer": "4"}, "metadata": {"case": "a"}}\n'
        '{"inputs": {"question": "3+3"}, "outputs": {"answer": "0"}, "metadata": {"case": "b"}}\n'
    )
    only_a = Threshold(metric="exact_match", op=">=", value=1.0, cases=("a",))
    report = run_eval(toy_spec(answers=("4", "6", "7"), dataset=dataset, thresholds=[only_a]))
    assert _metric(report, "exact_match").score == 1.0
    assert report.passed


def test_cases_filter_runs_only_the_named_lines(
    toy_spec: Callable[..., EvalSpec], pinned: Path, tmp_path: Path
) -> None:
    dataset = tmp_path / "cases.jsonl"
    dataset.write_text(
        '{"inputs": {"question": "2+2"}, "outputs": {"answer": "4"}, "metadata": {"case": "a"}}\n'
        '{"inputs": {"question": "3+3"}, "outputs": {"answer": "6"}, "metadata": {"case": "b"}}\n'
    )
    report = run_eval(toy_spec(answers=("4", "6", "7"), dataset=dataset), cases=["b"])
    assert [c.case for c in report.cases] == ["b"]


def test_unknown_case_lists_the_cases(
    toy_spec: Callable[..., EvalSpec], pinned: Path, tmp_path: Path
) -> None:
    dataset = tmp_path / "cases.jsonl"
    dataset.write_text(
        '{"inputs": {"question": "2+2"}, "outputs": {"answer": "4"}, "metadata": {"case": "a"}}\n'
    )
    with pytest.raises(EvalError, match=r"unknown case 'z'\. Cases: a"):
        run_eval(toy_spec(dataset=dataset), cases=["z"])
