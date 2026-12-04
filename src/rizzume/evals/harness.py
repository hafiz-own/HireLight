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
from typing import Any, Literal
from uuid import NAMESPACE_URL, uuid5

import typer
from langsmith import Client, evaluate, tracing_context
from langsmith.schemas import Example
from pydantic import AwareDatetime, BaseModel, Field

from rizzume.config import ConfigError, LangSmithSettings, LLMSettings, StorageSettings
from rizzume.contracts import utc_now
from rizzume.llm import ModelNotPinnedError, pinned_model, track_usage
from rizzume.log import apply_langsmith_settings, mask_payload, mask_pii, masking_client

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
    """

    component: str
    dataset: Path
    target: Callable[[dict], dict]
    evaluators: list[Callable[..., dict]]
    thresholds: list[Threshold] = field(default_factory=list)
    uses_model: bool = False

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


class ExampleFailure(BaseModel):
    """One example that failed one threshold metric."""

    example: int = Field(description="1-based position in the dataset")
    metric: str
    comment: str


class EvalReport(BaseModel):
    """The outcome of one eval run, saved as JSON under the data folder."""

    component: str
    started_at: AwareDatetime
    pinned_model: str | None
    examples: int
    metrics: list[MetricResult]
    failures: list[ExampleFailure]
    tokens: dict[str, int]
    passed: bool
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
    dataset_id = uuid5(NAMESPACE_URL, f"rizzume-dataset:{path.stem}")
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
    """Create or extend the LangSmith dataset `rizzume-<component>`; return its name.

    Example inputs and outputs are masked first: datasets are built on the real profile.
    """
    name = f"rizzume-{component}"
    if not client.has_dataset(dataset_name=name):
        client.create_dataset(name, description=f"Rizzume {component} eval (from JSONL)")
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


Scores = dict[str, tuple[float, str]]


def _collect(rows: list[dict[str, Any]], examples: list[Example]) -> list[tuple[Scores, str]]:
    """Per example in dataset order: its scores by metric, and the target's error ("" if none)."""
    by_id: dict[Any, tuple[Scores, str]] = {}
    for row in rows:
        scores = {
            result.key: (float(result.score), result.comment or "")
            for result in row["evaluation_results"]["results"]
            if result.score is not None
        }
        by_id[row["example"].id] = (scores, str(row["run"].error or "").strip())
    return [by_id.get(example.id, ({}, "no result")) for example in examples]


def _mean_only(metric: str, collected: list[tuple[Scores, str]]) -> MetricResult:
    """A metric no threshold names: shown as its mean over the examples that scored it."""
    values = [scores[metric][0] for scores, _ in collected if metric in scores]
    return MetricResult(metric=metric, score=sum(values) / len(values), passed=True)


def _judge(
    threshold: Threshold, collected: list[tuple[Scores, str]]
) -> tuple[MetricResult, list[ExampleFailure]]:
    """Score one threshold metric; a missing or zero score is a failure on that example."""
    metric = threshold.metric
    if not any(metric in scores for scores, _ in collected):
        failure = ExampleFailure(example=0, metric=metric, comment="no scores")
        return MetricResult(metric=metric, score=None, threshold=threshold, passed=False), [failure]
    values, failures = [], []
    for number, (scores, error) in enumerate(collected, start=1):
        value, comment = scores.get(metric, (0.0, error or "no score"))
        values.append(value)
        if value == 0:
            failures.append(
                ExampleFailure(example=number, metric=metric, comment=mask_pii(comment))
            )
    score = float(len(failures)) if threshold.hard else sum(values) / len(values)
    result = MetricResult(
        metric=metric, score=score, threshold=threshold, passed=threshold.passes(score)
    )
    return result, failures


def _save(report: EvalReport) -> EvalReport:
    """Write the report to `<data>/evals/<component>/<UTC timestamp>.json`."""
    folder = StorageSettings().rizzume_data_dir / "evals" / report.component
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{report.started_at:%Y%m%dT%H%M%SZ}.json"
    report = report.model_copy(update={"saved_to": str(path)})
    path.write_text(report.model_dump_json(indent=2))
    return report


def run_eval(
    spec: EvalSpec, *, upload: bool = False, settings: LLMSettings | None = None
) -> EvalReport:
    """Run the eval, compare every metric to its threshold, save and return the report.

    Raises `ModelNotPinnedError` before anything runs if the eval calls a model and no model
    is pinned, `EvalError` for a bad dataset or `upload` without `LANGSMITH_API_KEY` in
    `.env`, and `ConfigError` for an invalid LangSmith value in `.env`.
    """
    pinned = pinned_model(settings) if spec.needs_pinning else None
    langsmith = LangSmithSettings.load()
    apply_langsmith_settings(langsmith)
    if upload and langsmith.api_key is None:
        raise EvalError("--upload needs LANGSMITH_API_KEY in .env")
    started_at = utc_now()
    examples = load_dataset(spec.dataset)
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
                experiment_prefix=f"rizzume-{spec.component}",
                max_concurrency=1,
            )
        )
    collected = _collect(rows, examples)
    metrics, failures = [], []
    for threshold in spec.thresholds:
        result, metric_failures = _judge(threshold, collected)
        metrics.append(result)
        failures.extend(metric_failures)
    named = {t.metric for t in spec.thresholds}
    others = sorted({key for scores, _ in collected for key in scores} - named)
    metrics.extend(_mean_only(metric, collected) for metric in others)
    report = EvalReport(
        component=spec.component,
        started_at=started_at,
        pinned_model=pinned,
        examples=len(examples),
        metrics=metrics,
        failures=sorted(failures, key=lambda f: (f.example, f.metric)),
        tokens={model: counts["total_tokens"] for model, counts in usage.usage_metadata.items()},
        passed=all(m.passed for m in metrics),
    )
    return _save(report)


def format_report(report: EvalReport) -> str:
    """The pass/fail table, the failing examples and where the report was saved."""
    model = report.pinned_model or "not used"
    lines = [
        f"Eval: {report.component}  ({report.examples} examples, model: {model})",
        f"{'metric':<20}{'score':<8}{'threshold':<16}result",
    ]
    for m in report.metrics:
        if m.score is None:
            score = "-"
        elif m.threshold and m.threshold.hard:
            score = f"{m.score:g}"
        else:
            score = f"{m.score:.2f}"
        threshold = m.threshold.describe() if m.threshold else ""
        result = ("PASS" if m.passed else "FAIL") if m.threshold else ""
        lines.append(f"{m.metric:<20}{score:<8}{threshold:<16}{result}".rstrip())
    if report.failures:
        lines += ["", "Failures:"]
        for f in report.failures:
            where = f"example {f.example}" if f.example else "all examples"
            lines.append(f"  {where}  {f.metric}: {f.comment}")
    if report.saved_to:
        lines += ["", f"Saved: {report.saved_to}"]
    return "\n".join(lines)


def add_eval_command(
    app: typer.Typer, spec: EvalSpec, extra: dict[str, EvalSpec] | None = None
) -> None:
    """Give a component `rizzume <component> eval [--dataset NAME] [--upload]`.

    `spec` runs by default; `extra` names further datasets (exit 1 on any failure).
    """
    extra = extra or {}

    @app.command("eval")
    def eval_command(
        upload: bool = typer.Option(False, help="Sync the dataset and results to LangSmith."),
        dataset: str | None = typer.Option(
            None, help=f"Run another dataset: {', '.join(extra) or 'none'}."
        ),
    ) -> None:
        """Run this component's eval and print the pass/fail table."""
        if dataset is not None and dataset not in extra:
            choices = ", ".join(extra) or "none"
            typer.echo(f"Unknown dataset '{dataset}'. Choose from: {choices}", err=True)
            raise typer.Exit(1)
        chosen = extra[dataset] if dataset is not None else spec
        try:
            report = run_eval(chosen, upload=upload)
        except (EvalError, ModelNotPinnedError, ConfigError) as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(1) from error
        typer.echo(format_report(report))
        raise typer.Exit(0 if report.passed else 1)
