"""Tests for the LLM-as-judge evaluator factory."""

from typing import Any

from hirelight.evals import llm_judge
from hirelight.testing import FakeChatModel, tool_call


class RecordingModel(FakeChatModel):
    """A fake model that remembers the messages it was sent."""

    prompts: list[Any] = []

    def invoke(self, input: Any, *args: Any, **kwargs: Any) -> Any:  # noqa: A002
        self.prompts.append(input)
        return super().invoke(input, *args, **kwargs)


def _model() -> RecordingModel:
    verdict = tool_call("Verdict", {"score": 0.75, "reasoning": "Mostly grounded."})
    return RecordingModel(messages=iter([verdict]), prompts=[])


def _text(model: RecordingModel) -> str:
    return "\n".join(str(m.content) for m in model.prompts[0])


def test_returns_score_and_reasoning() -> None:
    judge = llm_judge("grounded", "Every claim must come from the profile.", model=_model())
    result = judge({"jd": "Python"}, {"bullet": "Built APIs"}, {"bullet": "Built REST APIs"})
    assert result == {"key": "grounded", "score": 0.75, "comment": "Mostly grounded."}
    assert judge.uses_model
    assert judge.__name__ == "grounded"


def test_prompt_has_criteria_output_and_reference() -> None:
    model = _model()
    judge = llm_judge("grounded", "Every claim must come from the profile.", model=model)
    judge({"jd": "Python"}, {"bullet": "Built APIs"}, {"bullet": "Built REST APIs"})
    text = _text(model)
    assert "Every claim must come from the profile." in text
    assert '"bullet": "Built APIs"' in text
    assert "Reference:" in text and "Built REST APIs" in text


def test_prompt_omits_missing_reference() -> None:
    model = _model()
    llm_judge("grounded", "criteria", model=model)({"jd": "x"}, {"bullet": "y"})
    assert "Reference:" not in _text(model)
