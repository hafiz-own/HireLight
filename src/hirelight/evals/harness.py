"""Run a component's eval dataset through LangSmith `evaluate()` and judge it by thresholds.

Datasets are committed JSONL files (D39). Runs are offline unless `upload=True`, which syncs
the dataset to LangSmith and records the experiment there. Every threshold metric must be
scored on every example: a missing score (the target or evaluator crashed) is a failure.
"""

import functools
import json
import operator
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import NAMESPACE_URL, uuid5

import typer
from langsmith import Client, evaluate, tracing_context
from langsmith.schemas import Example
from pydantic import AwareDatetime, BaseModel, Field

from hirelight.config import ConfigError, LangSmithSettings, LLMSettings, StorageSettings
from hirelight.contracts import utc_now
from hirelight.llm import ModelNotPinnedError, pinned_model, track_usage
from hirelight.log import apply_langsmith_settings, mask_payload, mask_pii, masking_client

_OPS = {">=": operator.ge, "<=": operator.le, "==": operator.eq}


class EvalError(Exception):
    """An eval cannot run as asked (bad dataset, upload without a key, ...)."""


class Threshold(BaseModel):
    """A pass condition for one metric.

    A normal threshold compares the metric's mean score over all examples; a hard one
    compares the number of failing examples, e.g. `no_fabrication == 0 (hard)`.
    """

    metric: str
    op: Literal[">=", "<=", "=="]
    value: float
    hard: bool = False
    cases: tuple[str, ...] | None = Field(
        default=None, description="Judge only examples whose `metadata.case` is listed"
    )

    def passes(self, score: float) -> bool:
        """Whether `score` (a mean, or a failure count when hard) meets the threshold."""
        # A mean of floats drifts (three cases at 0.95 average to 0.9499999999999998), so
        # compare at 9 decimals: far finer than any threshold, coarser than float noise.
        return _OPS[self.op](round(score, 9), self.value)

    def describe(self) -> str:
        """The threshold as shown in the report, e.g. `>= 0.60` or `== 0 (hard)`."""
        if self.hard:
            return f"{self.op} {self.value:g} (hard)"
        return f"{self.op} {self.value:.2f}"


@dataclass
class EvalSpec:
    """Everything one component's eval needs.

    `target` maps an example's inputs to outputs. Evaluators use LangSmith's signature: any
    of `inputs`, `outputs`, `reference_outputs` in, `{"key", "score", "comment"?}` out.
    Each example runs `repetitions` times. `preflight` runs before anything else and raises
    `EvalError` when the eval cannot run (for example a local service is down).
    """

    component: str
    dataset: Path
    target: Callable[[dict], dict]
    evaluators: list[Callable[..., dict]]
    thresholds: list[Threshold] = field(default_factory=list)
    uses_model: bool = False
    repetitions: int = 1
    preflight: Callable[[], None] | None = None

    @property
    def needs_pinning(self) -> bool:
        """True if the eval calls a model, so one model must be pinned (PRD section 11)."""
        return self.uses_model or any(getattr(e, "uses_model", False) for e in self.evaluators)


class MetricResult(BaseModel):
    """One row of the report."""

    metric: str
    score: float | None
    threshold: Threshold | None = None
    passed: bool
    worst: float | None = Field(
        default=None, description="Lowest per-run mean (highest for `<=`), when runs repeat"
    )


class ExampleFailure(BaseModel):
    """One example that failed one threshold metric."""

    example: int = Field(description="1-based position in the dataset")
    run: int = 1
    metric: str
    comment: str


class CaseScores(BaseModel):
    """The scores of one run of one example."""

    example: int = Field(description="1-based position in the dataset")
    run: int = Field(description="1-based repetition")
    case: str = Field(default="", description="The example's `metadata.case`")
    scores: dict[str, float] = Field(default_factory=dict)
    comments: dict[str, str] = Field(default_factory=dict)
    error: str = ""


class EvalReport(BaseModel):
    """The outcome of one eval run, saved as JSON under the data folder."""

    component: str
    started_at: AwareDatetime
    pinned_model: str | None
    examples: int
    repetitions: int = 1
    metrics: list[MetricResult]
    failures: list[ExampleFailure]
    tokens: dict[str, int]
    passed: bool
    cases: list[CaseScores] = Field(default_factory=list)
    outputs_dir: str | None = None
    saved_to: str | None = None


def load_dataset(path: Path) -> list[Example]:
    """Read a JSONL dataset of `{"inputs": {...}, "outputs": {...}, "metadata": {...}}` lines.

    `outputs` and `metadata` are optional; blank lines are skipped. Ids are derived from
    the dataset name and line content, so they are the same every run.
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError as error:
        raise EvalError(f"{path}: dataset not found") from error
    dataset_id = uuid5(NAMESPACE_URL, f"hirelight-dataset:{path.stem}")
    examples = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise EvalError(f"{path}:{number}: not valid JSON ({error.msg})") from error
        if not isinstance(row, dict) or not isinstance(row.get("inputs"), dict):
            raise EvalError(f"{path}:{number}: needs an 'inputs' object")
        examples.append(
            Example(
                id=uuid5(NAMESPACE_URL, f"{path.stem}:{line.strip()}"),
                dataset_id=dataset_id,
                inputs=row["inputs"],
                outputs=row.get("outputs"),
                metadata=row.get("metadata"),
            )
        )
    if not examples:
        raise EvalError(f"{path}: dataset is empty")
    return examples


def _untraced[F: Callable[..., Any]](fn: F) -> F:
    """Run `fn` with LangSmith tracing off.

    `evaluate(upload_runs=False)` runs targets and evaluators with tracing "local", which
    LangChain's tracer still uploads (langsmith 0.16.6); only `enabled=False` stops it.
    `wraps` keeps the signature, which `evaluate` reads to pass the right arguments.
    """

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        with tracing_context(enabled=False):
            return fn(*args, **kwargs)

    return wrapper  # type: ignore[return-value]


def _sync_dataset(client: Client, component: str, examples: list[Example]) -> str:
    """Create or extend the LangSmith dataset `hirelight-<component>`; return its name.

    Example inputs and outputs are masked first: datasets are built on the real profile.
    """
    name = f"hirelight-{component}"
    if not client.has_dataset(dataset_name=name):
        client.create_dataset(name, description=f"HireLight {component} eval (from JSONL)")
    existing = {e.id for e in client.list_examples(dataset_name=name)}
    new = [
        {
            "id": e.id,
            "inputs": mask_payload(e.inputs),
            "outputs": mask_payload(e.outputs),
            "metadata": e.metadata,
        }
        for e in examples
        if e.id not in existing
    ]
    if new:
        client.create_examples(dataset_name=name, examples=new)
    return name


def _collect(rows: list[dict[str, Any]], examples: list[Example], runs: int) -> list[CaseScores]:
    """One `CaseScores` per example and run, in dataset order; a missing run is an error.

    Rows of one example arrive once per repetition; their arrival order numbers the runs.
    """
    by_id: dict[Any, list[dict[str, Any]]] = {}
    for row in rows:
        by_id.setdefault(row["example"].id, []).append(row)
    cases = []
    for number, example in enumerate(examples, start=1):
        found = by_id.get(example.id, [])
        case = (example.metadata or {}).get("case", "")
        for run in range(1, runs + 1):
            if run > len(found):
                cases.append(CaseScores(example=number, run=run, case=case, error="no result"))
                continue
            results = [
                r for r in found[run - 1]["evaluation_results"]["results"] if r.score is not None
            ]
            cases.append(
                CaseScores(
                    example=number,
                    run=run,
                    case=case,
                    scores={r.key: float(r.score) for r in results},
                    comments={r.key: mask_pii(r.comment or "") for r in results},
                    error=mask_pii(str(found[run - 1]["run"].error or "").strip()),
                )
            )
    return cases


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _mean_only(metric: str, cases: list[CaseScores]) -> MetricResult:
    """A metric no threshold names: shown as its mean over the runs that scored it."""
    values = [c.scores[metric] for c in cases if metric in c.scores]
    return MetricResult(metric=metric, score=_mean(values), passed=True)


def _judge(
    threshold: Threshold, cases: list[CaseScores]
) -> tuple[MetricResult, list[ExampleFailure]]:
    """Score one threshold metric; a missing or zero score is a failure on that run."""
    metric = threshold.metric
    if threshold.cases is not None:
        cases = [c for c in cases if c.case in threshold.cases]
    if not any(metric in c.scores for c in cases):
        failure = ExampleFailure(example=0, metric=metric, comment="no scores")
        return MetricResult(metric=metric, score=None, threshold=threshold, passed=False), [failure]
    failures = []
    per_run: dict[int, list[float]] = {}
    for c in cases:
        value = c.scores.get(metric, 0.0)
        per_run.setdefault(c.run, []).append(value)
        if value == 0:
            comment = c.comments.get(metric, "") if metric in c.scores else c.error or "no score"
            failures.append(
                ExampleFailure(example=c.example, run=c.run, metric=metric, comment=comment)
            )
    if threshold.hard:
        score, worst = float(len(failures)), None
    else:
        score = _mean([v for values in per_run.values() for v in values])
        run_means = [_mean(values) for values in per_run.values()]
        worst = max(run_means) if threshold.op == "<=" else min(run_means)
        worst = worst if len(per_run) > 1 else None
    result = MetricResult(
        metric=metric,
        score=score,
        threshold=threshold,
        passed=threshold.passes(score),
        worst=worst,
    )
    return result, failures


def _save_outputs(folder: Path, rows: list[dict[str, Any]], examples: list[Example]) -> None:
    """Write each successful run's raw outputs to `<folder>/<example>-<run>.json`."""
    folder.mkdir(parents=True, exist_ok=True)
    number = {example.id: n for n, example in enumerate(examples, start=1)}
    runs: dict[Any, int] = {}
    for row in rows:
        example_id = row["example"].id
        runs[example_id] = runs.get(example_id, 0) + 1
        run = row["run"]
        if run.error or run.outputs is None:
            continue
        path = folder / f"{number[example_id]}-{runs[example_id]}.json"
        path.write_text(json.dumps(run.outputs, indent=2, default=str))


def _report_folder(component: str) -> Path:
    return StorageSettings().hirelight_data_dir / "evals" / component


def _save(report: EvalReport) -> EvalReport:
    """Write the report to `<data>/evals/<component>/<UTC timestamp>.json`."""
    folder = _report_folder(report.component)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{report.started_at:%Y%m%dT%H%M%SZ}.json"
    report = report.model_copy(update={"saved_to": str(path)})
    path.write_text(report.model_dump_json(indent=2))
    return report


def run_eval(
    spec: EvalSpec,
    *,
    upload: bool = False,
    settings: LLMSettings | None = None,
    cases: list[str] | None = None,
) -> EvalReport:
    """Run the eval, compare every metric to its threshold, save and return the report.

    `cases` keeps only the dataset lines whose `metadata.case` is one of them.

    Raises `ModelNotPinnedError` before anything runs if the eval calls a model and no model
    is pinned, `EvalError` for a bad dataset or `upload` without `LANGSMITH_API_KEY` in
    `.env`, and `ConfigError` for an invalid LangSmith value in `.env`.
    """
    pinned = pinned_model(settings) if spec.needs_pinning else None
    if spec.preflight is not None:
        spec.preflight()
    langsmith = LangSmithSettings.load()
    apply_langsmith_settings(langsmith)
    if upload and langsmith.api_key is None:
        raise EvalError("--upload needs LANGSMITH_API_KEY in .env")
    started_at = utc_now()
    examples = (
        _only_cases(load_dataset(spec.dataset), cases) if cases else load_dataset(spec.dataset)
    )
    # Uploads always go through the masking client, whether or not tracing is on.
    client = masking_client() if upload else None
    data = _sync_dataset(client, spec.component, examples) if client else examples
    target, evaluators = spec.target, spec.evaluators
    if not upload:
        target, evaluators = _untraced(target), [_untraced(e) for e in evaluators]
    with track_usage(spec.component) as usage:
        rows = list(
            evaluate(
                target,
                data=data,
                evaluators=evaluators,
                upload_runs=upload,
                client=client,
                experiment_prefix=f"hirelight-{spec.component}",
                max_concurrency=1,
                num_repetitions=spec.repetitions,
            )
        )
    # Raw outputs (contact details included) stay in git-ignored data/ (D52).
    outputs_dir = _report_folder(spec.component) / f"{started_at:%Y%m%dT%H%M%SZ}"
    _save_outputs(outputs_dir, rows, examples)
    cases = _collect(rows, examples, spec.repetitions)
    metrics, failures = [], []
    for threshold in spec.thresholds:
        result, metric_failures = _judge(threshold, cases)
        metrics.append(result)
        failures.extend(metric_failures)
    named = {t.metric for t in spec.thresholds}
    others = sorted({key for c in cases for key in c.scores} - named)
    metrics.extend(_mean_only(metric, cases) for metric in others)
    report = EvalReport(
        component=spec.component,
        started_at=started_at,
        pinned_model=pinned,
        examples=len(examples),
        repetitions=spec.repetitions,
        metrics=metrics,
        failures=sorted(failures, key=lambda f: (f.example, f.run, f.metric)),
        tokens={model: counts["total_tokens"] for model, counts in usage.usage_metadata.items()},
        passed=all(m.passed for m in metrics),
        cases=cases,
        outputs_dir=str(outputs_dir),
    )
    return _save(report)


def _score_text(m: MetricResult, value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:g}" if m.threshold and m.threshold.hard else f"{value:.2f}"


def format_report(report: EvalReport) -> str:
    """The pass/fail table, the failing examples and where the report was saved."""
    model = report.pinned_model or "not used"
    repeated = report.repetitions > 1
    runs = f", {report.repetitions} runs" if repeated else ""
    worst_head = f"{'worst':<8}" if repeated else ""
    lines = [
        f"Eval: {report.component}  ({report.examples} examples{runs}, model: {model})",
        f"{'metric':<20}{'score':<8}{worst_head}{'threshold':<16}result",
    ]
    for m in report.metrics:
        worst = f"{_score_text(m, m.worst) if m.worst is not None else '':<8}" if repeated else ""
        threshold = m.threshold.describe() if m.threshold else ""
        result = ("PASS" if m.passed else "FAIL") if m.threshold else ""
        line = f"{m.metric:<20}{_score_text(m, m.score):<8}{worst}{threshold:<16}{result}"
        lines.append(line.rstrip())
    if report.failures:
        lines += ["", "Failures:"]
        for f in report.failures:
            where = f"example {f.example}" if f.example else "all examples"
            if repeated and f.example:
                where += f" run {f.run}"
            lines.append(f"  {where}  {f.metric}: {f.comment}")
    lines.append("")
    if report.outputs_dir:
        lines.append(f"Outputs: {report.outputs_dir}")
    if report.saved_to:
        lines.append(f"Saved: {report.saved_to}")
    return "\n".join(lines)


Summary = Callable[[dict[str, EvalReport | None]], tuple[str, bool]]


def _only_cases(examples: list[Example], cases: list[str]) -> list[Example]:
    """The examples whose `metadata.case` is in `cases`; `EvalError` for an unknown name."""
    known = sorted({(e.metadata or {}).get("case", "") for e in examples} - {""})
    unknown = [case for case in cases if case not in known]
    if unknown:
        raise EvalError(f"unknown case '{unknown[0]}'. Cases: {', '.join(known) or 'none'}")
    return [e for e in examples if (e.metadata or {}).get("case") in cases]


def _run_and_print(
    spec: EvalSpec, upload: bool, cases: list[str] | None = None
) -> EvalReport | None:
    """Run one eval and print its table; print the error and return None if it cannot run."""
    try:
        report = run_eval(spec, upload=upload, cases=cases)
    except (EvalError, ModelNotPinnedError, ConfigError) as error:
        typer.echo(f"{spec.component}: {error}", err=True)
        return None
    typer.echo(format_report(report))
    return report


def add_eval_command(
    app: typer.Typer,
    spec: EvalSpec,
    extra: dict[str, EvalSpec] | None = None,
    summary: Summary | None = None,
) -> None:
    """Give a component `hirelight <component> eval [--dataset NAME | --all] [--case C] [--upload]`.

    `spec` runs by default; `extra` names further datasets. `--all` runs `spec` (as
    "default") and every extra one, even after one fails, then prints `summary(reports)`
    (a missing report means that dataset could not run). Exit 1 on any failure.
    """
    extra = extra or {}

    @app.command("eval")
    def eval_command(
        upload: bool = typer.Option(False, help="Sync the dataset and results to LangSmith."),
        dataset: str | None = typer.Option(
            None, help=f"Run another dataset: {', '.join(extra) or 'none'}."
        ),
        all_datasets: bool = typer.Option(
            False, "--all", help="Run every dataset, then the summary."
        ),
        case: Annotated[
            list[str] | None,
            typer.Option(help="Run only the dataset lines of this case (repeatable)."),
        ] = None,
    ) -> None:
        """Run this component's eval and print the pass/fail table."""
        if all_datasets and dataset is not None:
            typer.echo("--all runs every dataset; leave out --dataset.", err=True)
            raise typer.Exit(1)
        if all_datasets and case:
            typer.echo("--case runs one dataset; leave out --all.", err=True)
            raise typer.Exit(1)
        if dataset is not None and dataset not in extra:
            choices = ", ".join(extra) or "none"
            typer.echo(f"Unknown dataset '{dataset}'. Choose from: {choices}", err=True)
            raise typer.Exit(1)
        if not all_datasets:
            chosen = extra[dataset] if dataset is not None else spec
            report = _run_and_print(chosen, upload, case)
            raise typer.Exit(0 if report is not None and report.passed else 1)
        reports: dict[str, EvalReport | None] = {}
        for name, chosen in {"default": spec, **extra}.items():
            reports[name] = _run_and_print(chosen, upload)
            typer.echo("")
        passed = all(r is not None and r.passed for r in reports.values())
        if summary is not None:
            text, summary_passed = summary(reports)
            typer.echo(text)
            passed = passed and summary_passed
        raise typer.Exit(0 if passed else 1)
