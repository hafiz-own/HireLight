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
add_eval_command(app, SPEC)
"""

DATASET = Path(__file__).parent / "toy" / "dataset.jsonl"


@pytest.fixture
def dummy_eval(make_component: Callable[..., Path], model_env: Path) -> Callable[..., object]:
    """Install the dummy component with the given threshold, then run `rizzume dummy eval`."""

    def run(minimum: float = 0.6, uses_model: bool = False) -> object:
        source = _MANIFEST.format(dataset=str(DATASET), minimum=minimum, uses_model=uses_model)
        make_component("dummy", manifest_src=source)
        return CliRunner().invoke(build_app(), ["dummy", "eval"])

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
