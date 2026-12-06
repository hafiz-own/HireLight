"""`hirelight <component> eval` through `add_eval_command`, on a temporary dummy component."""

from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hirelight.cli import build_app

_MANIFEST = """\
import typer

from hirelight.evals import EvalError, EvalSpec, Threshold, add_eval_command
from hirelight.registry import ComponentManifest

MANIFEST = ComponentManifest(
    name="dummy",
    description="Dummy component with an eval.",
    version="0.1.0",
    cli="hirelight.components.dummy.manifest:app",
)

app = typer.Typer()


@app.command()
def hello() -> None:
    typer.echo("hello")


def target(inputs: dict) -> dict:
    return {{"answer": {{"2+2": "4", "3+3": "6"}}.get(inputs["question"], "6")}}


def exact_match(outputs: dict, reference_outputs: dict) -> dict:
    return {{"key": "exact_match", "score": outputs["answer"] == reference_outputs["answer"]}}


exact_match.uses_model = {uses_model}

SPEC = EvalSpec(
    component="dummy",
    dataset=__import__("pathlib").Path({dataset!r}),
    target=target,
    evaluators=[exact_match],
    thresholds=[Threshold(metric="exact_match", op=">=", value={minimum})],
)
def refuse() -> None:
    raise EvalError("other cannot run")


OTHER = EvalSpec(
    component="dummy-other",
    dataset=SPEC.dataset,
    target=lambda inputs: {{"answer": "wrong"}},
    evaluators=[exact_match],
    thresholds=[Threshold(metric="exact_match", op=">=", value=0.5)],
    preflight={other_preflight},
)


def summary(reports: dict) -> tuple[str, bool]:
    ran = ", ".join(f"{{name}}={{'ran' if r else 'missing'}}" for name, r in reports.items())
    return f"Summary: {{ran}}", all(reports.values())


add_eval_command(app, SPEC, extra={{"other": OTHER}}, summary=summary)
"""

DATASET = Path(__file__).parent / "toy" / "dataset.jsonl"


@pytest.fixture
def dummy_eval(make_component: Callable[..., Path], model_env: Path) -> Callable[..., object]:
    """Install the dummy component with the given threshold, then run `hirelight dummy eval`."""

    def run(
        minimum: float = 0.6,
        uses_model: bool = False,
        args: tuple = (),
        other_preflight: str = "None",
    ) -> object:
        source = _MANIFEST.format(
            dataset=str(DATASET),
            minimum=minimum,
            uses_model=uses_model,
            other_preflight=other_preflight,
        )
        make_component("dummy", manifest_src=source)
        return CliRunner().invoke(build_app(), ["dummy", "eval", *args])

    return run


def test_eval_passes(dummy_eval: Callable[..., object]) -> None:
    result = dummy_eval()
    assert result.exit_code == 0, result.output
    assert "Eval: dummy  (3 examples, model: not used)" in result.stdout
    assert "PASS" in result.stdout


def test_eval_fails_threshold(dummy_eval: Callable[..., object]) -> None:
    result = dummy_eval(minimum=0.9)
    assert result.exit_code == 1
    assert "FAIL" in result.stdout


def test_eval_needs_pinned_model(dummy_eval: Callable[..., object]) -> None:
    result = dummy_eval(uses_model=True)
    assert result.exit_code == 1
    assert "LLM_EVAL_MODEL" in result.stderr
    assert result.stdout == ""


def test_dataset_option_runs_the_named_spec(dummy_eval: Callable[..., object]) -> None:
    result = dummy_eval(args=("--dataset", "other"))

    assert result.exit_code == 1  # the other spec's target always answers wrong
    assert "Eval: dummy-other" in result.stdout


def test_unknown_dataset_lists_the_names(dummy_eval: Callable[..., object]) -> None:
    result = dummy_eval(args=("--dataset", "nope"))

    assert result.exit_code == 1
    assert "Unknown dataset 'nope'. Choose from: other" in result.stderr


def test_all_runs_every_dataset_then_the_summary(dummy_eval: Callable[..., object]) -> None:
    result = dummy_eval(args=("--all",))

    assert result.exit_code == 1  # the other spec fails its threshold
    out = result.stdout
    assert out.index("Eval: dummy ") < out.index("Eval: dummy-other") < out.index("Summary:")
    assert "Summary: default=ran, other=ran" in out


def test_all_keeps_going_when_a_dataset_raises(dummy_eval: Callable[..., object]) -> None:
    result = dummy_eval(args=("--all",), other_preflight="refuse")

    assert result.exit_code == 1
    assert "Eval: dummy " in result.stdout
    assert "other cannot run" in result.stderr
    assert "Summary: default=ran, other=missing" in result.stdout


def test_all_with_dataset_is_refused(dummy_eval: Callable[..., object]) -> None:
    result = dummy_eval(args=("--all", "--dataset", "other"))

    assert result.exit_code == 1
    assert "--all runs every dataset" in result.stderr


def test_unknown_case_exits_1(dummy_eval: Callable[..., object]) -> None:
    result = dummy_eval(args=("--case", "nope"))

    assert result.exit_code == 1
    assert "unknown case 'nope'" in result.stderr


def test_case_with_all_is_refused(dummy_eval: Callable[..., object]) -> None:
    result = dummy_eval(args=("--all", "--case", "a"))

    assert result.exit_code == 1
    assert "--case runs one dataset" in result.stderr
