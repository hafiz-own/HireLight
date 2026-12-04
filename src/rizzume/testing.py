"""Test helpers shared by every component's tests (CLAUDE.md section 10).

Kept in `src/` so component tests can import them; nothing heavier than `langchain_core`.
"""

from __future__ import annotations

from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage


class FakeChatModel(GenericFakeChatModel):
    """Scripted chat model for tests; tools are accepted and ignored.

    Give it `messages=iter([...])`; each call returns the next message.
    """

    def bind_tools(self, tools: Any, **kwargs: Any) -> FakeChatModel:
        """Return the model unchanged, so agents and structured output can bind tools."""
        return self


def tool_call(name: str, args: dict[str, Any], id: str = "call_1") -> AIMessage:
    """An AI message carrying one tool call, to script agents and structured output."""
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": id}])
