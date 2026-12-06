"""The PRD section 7 table that `vault eval --all` prints, from hand-made reports."""

from datetime import UTC, datetime

from hirelight.components.vault.evals.summary import section7
from hirelight.evals import CaseScores, EvalReport, MetricResult, Threshold

GOOD_CV = {"recall": 1.0, "precision": 0.97, "case_passes": 1.0}


def _metric(name: str, score: float, passed: bool = True, hard: bool = True) -> MetricResult:
    threshold = Threshold(metric=name, op="==" if hard else ">=", value=0 if hard else 4, hard=hard)
    return MetricResult(metric=name, score=score, threshold=threshold, passed=passed)


def _report(
    component: str,
    metrics: list[MetricResult],
    cases: list[CaseScores] | None = None,
    tokens: int = 1000,
    repetitions: int = 1,
) -> EvalReport:
    return EvalReport(
        component=component,
        started_at=datetime(2026, 12, 6, tzinfo=UTC),
        pinned_model="m",
        examples=len(cases or []) or 1,
        repetitions=repetitions,
        metrics=metrics,
        failures=[],
        tokens={"m": tokens},
        passed=all(m.passed for m in metrics),
        cases=cases or [],
    )


def _vault(second_run2: dict[str, float] | None = None, tokens: int = 900_000) -> EvalReport:
    cases = []
    for run in (1, 2, 3):
        for example, case in enumerate(("tex", "pdf", "tex then pdf", "second cv pdf"), start=1):
            scores = GOOD_CV
            if case == "second cv pdf" and run == 2 and second_run2 is not None:
                scores = second_run2
            cases.append(CaseScores(example=example, run=run, case=case, scores=scores))
    gates = ["no_confirmed_facts", "conflicts_found", "no_overwrite", "questions_ok"]
    gates.append("unneeded_questions")
    return _report("vault", [_metric(g, 0) for g in gates], cases, tokens=tokens, repetitions=3)


def _reports(**overrides: EvalReport | None) -> dict[str, EvalReport | None]:
    files = _report(
        "vault-files", [_metric("no_confirmed_facts", 0), _metric("unneeded_questions", 0)]
    )
    github = _report("vault-github", [_metric("judge", 4.5, hard=False)])
    return {"default": _vault(), "files": files, "github": github} | overrides


def test_every_row_passes_on_good_reports() -> None:
    text, passed = section7(_reports())
    assert passed, text
    for row in (
        "No unconfirmed fact leaks",
        "CV extraction, bitbyte",
        "CV extraction, second CV",
        "Conflict detection",
        "GitHub summaries",
        "Question quality",
        "Tokens",
    ):
        assert row in text
    assert "test_reader_returns_only_confirmed_facts" in text
    assert "FAIL" not in text


def test_a_failing_second_cv_run_fails_only_its_row() -> None:
    weak = {"recall": 0.85, "precision": 0.97, "case_passes": 0.0}
    text, passed = section7(_reports(default=_vault(second_run2=weak)))
    assert not passed
    failing = [line for line in text.splitlines() if "FAIL" in line]
    assert len(failing) == 1
    assert "CV extraction, second CV" in failing[0]
    assert "worst 0.85" in failing[0]


def test_a_dataset_that_did_not_run_fails_its_rows() -> None:
    text, passed = section7(_reports(github=None))
    assert not passed
    github = next(line for line in text.splitlines() if "GitHub summaries" in line)
    assert "FAIL" in github and "did not run" in github


def test_tokens_over_budget_fail_the_tokens_row() -> None:
    text, passed = section7(_reports(default=_vault(tokens=1_200_000)))
    assert not passed
    tokens = next(line for line in text.splitlines() if line.startswith("Tokens"))
    assert "FAIL" in tokens and "1200000" in tokens.replace(",", "")
