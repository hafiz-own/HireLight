"""Tests for the shared test helpers."""

from pydantic import BaseModel

from hirelight.testing import FakeChatModel, tool_call


class Answer(BaseModel):
    """A scripted answer."""

    value: int


def test_bind_tools_returns_self() -> None:
    model = FakeChatModel(messages=iter([]))
    assert model.bind_tools([Answer]) is model


def test_tool_call_parses_as_structured_output() -> None:
    model = FakeChatModel(messages=iter([tool_call("Answer", {"value": 4})]))
    assert model.with_structured_output(Answer).invoke("2+2?") == Answer(value=4)
