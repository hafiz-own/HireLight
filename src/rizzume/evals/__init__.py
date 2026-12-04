"""Eval harness: run a component's dataset, check thresholds, print a pass/fail table."""

from rizzume.evals.harness import (
    EvalError,
    EvalReport,
    EvalSpec,
    ExampleFailure,
    MetricResult,
    Threshold,
    add_eval_command,
    format_report,
    load_dataset,
    run_eval,
)
from rizzume.evals.judge import Verdict, llm_judge

__all__ = [
    "EvalError",
    "EvalReport",
    "EvalSpec",
    "ExampleFailure",
    "MetricResult",
    "Threshold",
    "Verdict",
    "add_eval_command",
    "format_report",
    "llm_judge",
    "load_dataset",
    "run_eval",
]
