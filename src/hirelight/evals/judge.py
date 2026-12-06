"""LLM-as-judge evaluators on the `judge` model role (temperature 0, from `llm.py`)."""

import json
from collections.abc import Callable
from typing import Any

from langchain.messages import HumanMessage, SystemMessage
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from hirelight.llm import get_chat_model

_SYSTEM = (
    "You are a strict evaluator. Score the output against the criteria below from 0 "
    "(fails them) to 1 (fully meets them), and give one or two sentences of reasoning.\n\n"
    "Criteria:\n{criteria}"
)


class Verdict(BaseModel):
    """A judge's verdict on one output."""

    score: float = Field(ge=0, le=1, description="0 = fails the criteria, 1 = fully meets them")
    reasoning: str = Field(description="One or two sentences on why")


def _prompt(
    criteria: str, inputs: dict, outputs: dict, reference_outputs: dict | None
) -> list[SystemMessage | HumanMessage]:
    """The judge's messages: the criteria, then the input, output and reference if any."""
    parts = [f"Input:\n{json.dumps(inputs, ensure_ascii=False)}"]
    parts.append(f"Output:\n{json.dumps(outputs, ensure_ascii=False)}")
    if reference_outputs:
        parts.append(f"Reference:\n{json.dumps(reference_outputs, ensure_ascii=False)}")
    return [SystemMessage(_SYSTEM.format(criteria=criteria)), HumanMessage("\n\n".join(parts))]


def llm_judge(
    name: str, criteria: str, *, model: BaseChatModel | None = None
) -> Callable[..., dict[str, Any]]:
    """Return an evaluator that asks a model to score outputs against `criteria`.

    The model (default: the `judge` role) is built on first use, so defining an eval needs
    no keys. The evaluator is marked `uses_model`, so `run_eval` insists on a pinned model.
    """
    judge = None

    def evaluator(inputs: dict, outputs: dict, reference_outputs: dict | None = None) -> dict:
        nonlocal judge
        if judge is None:
            judge = (model or get_chat_model("judge")).with_structured_output(
                Verdict, method="function_calling"
            )
        verdict = judge.invoke(_prompt(criteria, inputs, outputs, reference_outputs))
        return {"key": name, "score": verdict.score, "comment": verdict.reasoning}

    evaluator.__name__ = name
    evaluator.uses_model = True  # type: ignore[attr-defined]
    return evaluator
