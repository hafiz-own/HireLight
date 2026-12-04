"""Test helpers shared by every component's tests (CLAUDE.md section 10).

Kept in `src/` so component tests and evals can import them; nothing heavier than
`langchain_core` and `httpx`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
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


def replay_key(url: httpx.URL) -> str:
    """`path?query` with the query sorted: how saved GitHub responses are looked up."""
    query = "&".join(f"{k}={v}" for k, v in sorted(url.params.multi_items()))
    return f"{url.path}?{query}" if query else url.path


def github_replay(
    folder: Path, overrides: dict[str, dict[str, Any]] | None = None
) -> httpx.MockTransport:
    """A transport that answers from the saved responses in `folder` (every `*.json`).

    Each file maps `replay_key` to `{"status", "body", "headers"?}`; `overrides` adds or
    replaces entries (hand-made responses). An unknown URL gets 404. Every request is kept
    in `transport.requests` as `(method, url)`.
    """
    saved: dict[str, dict[str, Any]] = {}
    for path in sorted(folder.glob("*.json")):
        saved |= json.loads(path.read_text())
    saved |= overrides or {}
    requests: list[tuple[str, str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, str(request.url)))
        entry = saved.get(
            replay_key(request.url), {"status": 404, "body": {"message": "Not Found"}}
        )
        return httpx.Response(entry["status"], json=entry["body"], headers=entry.get("headers"))

    transport = httpx.MockTransport(answer)
    transport.requests = requests  # type: ignore[attr-defined]
    return transport
