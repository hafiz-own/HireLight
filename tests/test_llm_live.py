"""Live tests against the real OmniRoute and Ollama in `.env`. Run: `uv run pytest -m live`."""

import pytest

from hirelight import llm

pytestmark = pytest.mark.live


def test_main_model_replies() -> None:
    reply = llm.get_chat_model("main").invoke("Reply with the word ok.")

    assert reply.text.strip()
    assert reply.usage_metadata is not None
    assert reply.usage_metadata["total_tokens"] > 0


def test_embeddings_return_vector() -> None:
    vector = llm.get_embeddings().embed_query("hello")

    assert len(vector) > 0
    assert all(isinstance(value, float) for value in vector)
