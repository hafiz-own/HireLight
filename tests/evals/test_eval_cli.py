"""`rizzume <component> eval` through `add_eval_command`, on a temporary dummy component."""

from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from rizzume.cli import build_app

_MANIFEST = """\
import typer

from rizzume.evals import EvalSpec, Threshold, add_eval_command
from rizzume.registry import ComponentManifest

MANIFEST = ComponentManifest(
    name="dummy",
    description="Dummy component with an eval.",
    version="0.1.0",
    cli="rizzume.components.dummy.manifest:app",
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
OTHER = EvalSpec(
    component="dummy-other",
    dataset=SPEC.dataset,
    target=lambda inputs: {{"answer": "wrong"}},
    evaluators=[exact_match],
    thresholds=[Threshold(metric="exact_match", op=">=", value=0.5)],
)
add_eval_command(app, SPEC, extra={{"other": OTHER}})
"""

DATASET = Path(__file__).parent / "toy" / "dataset.jsonl"


@pytest.fixture
def dummy_eval(make_component: Callable[..., Path], model_env: Path) -> Callable[..., object]:
    """Install the dummy component with the given threshold, then run `rizzume dummy eval`."""

    def run(minimum: float = 0.6, uses_model: bool = False, args: tuple = ()) -> object:
        source = _MANIFEST.format(dataset=str(DATASET), minimum=minimum, uses_model=uses_model)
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
