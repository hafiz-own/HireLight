"""Fixtures for the eval harness tests: the toy eval and model environment."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from langchain.messages import AIMessage

from hirelight.evals import EvalSpec, Threshold, llm_judge
from hirelight.testing import FakeChatModel, tool_call

TOY_DATASET = Path(__file__).parent / "toy" / "dataset.jsonl"


def exact_match(outputs: dict, reference_outputs: dict) -> dict:
    """1 if the answer equals the reference answer."""
    got, expected = outputs["answer"], reference_outputs["answer"]
    return {
        "key": "exact_match",
        "score": got == expected,
        "comment": f"expected {expected!r}, got {got!r}",
    }


def no_empty_answer(outputs: dict) -> dict:
    """0 if the answer is empty."""
    return {"key": "no_empty_answer", "score": bool(outputs["answer"].strip())}


@pytest.fixture
def toy_spec() -> Callable[..., EvalSpec]:
    """Return a factory for the toy eval: three sums, one answered wrong by a fake model.

    `answers` scripts the fake model per question, in dataset order (`None` makes the
    target raise);
    other keyword arguments override `EvalSpec` fields.
    """

    def make(answers: tuple[str | None, ...] = ("4", "6", "6"), **overrides: Any) -> EvalSpec:
        # Keyed by question: LangSmith may return uploaded examples in any order.
        by_question = dict(zip(("2+2", "3+3", "3+4"), answers, strict=True))

        def target(inputs: dict) -> dict:
            answer = by_question[inputs["question"]]
            if answer is None:
                raise RuntimeError("model unavailable")
            model = FakeChatModel(messages=iter([AIMessage(answer)]))
            return {"answer": model.invoke(inputs["question"]).content}

        verdicts = (tool_call("Verdict", {"score": 1.0, "reasoning": "fine"}) for _ in range(9))
        judge = llm_judge(
            "helpful", "Is the answer a single number?", model=FakeChatModel(messages=verdicts)
        )
        fields: dict[str, Any] = {
            "component": "toy",
            "dataset": TOY_DATASET,
            "target": target,
            "evaluators": [exact_match, no_empty_answer, judge],
            "thresholds": [
                Threshold(metric="exact_match", op=">=", value=0.6),
                Threshold(metric="no_empty_answer", op="==", value=0, hard=True),
            ],
        }
        return EvalSpec(**(fields | overrides))

    return make


@pytest.fixture
def model_env(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolated run with model settings present but no pinned model; reports go to tmp."""
    monkeypatch.setenv("LLM_MODEL", "fake-model")
    monkeypatch.setenv("LLM_API_KEY", "test-secret-key")
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(isolated / "data"))
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    return isolated


@pytest.fixture
def pinned(model_env: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """`model_env` with `LLM_EVAL_MODEL` pinned."""
    monkeypatch.setenv("LLM_EVAL_MODEL", "fake-pinned")
    return model_env
