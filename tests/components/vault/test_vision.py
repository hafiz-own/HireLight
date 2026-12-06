"""Images: code transcribes them with the vision model, then the agent reads the transcript."""

import base64
from collections.abc import Callable
from pathlib import Path

import pytest
from langchain.messages import AIMessage
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault import api
from hirelight.components.vault.api import SOURCES, ingest, sources_dir
from hirelight.components.vault.vision import transcribe
from hirelight.config import AppSettings
from hirelight.connectors import FetchResult
from hirelight.connectors.files import FilesConnector
from hirelight.storage import load_facts
from hirelight.testing import tool_call

IMAGE = b"\x89PNG fake image bytes"
TRANSCRIPT = "Certificate of Completion\nAwarded to Hafiz Own\nTools of the Trade: Linux and SQL"
CLASSIFY = tool_call(
    "classify_document",
    {"document_type": "certificate", "reason": "a certificate", "holder_name": "Hafiz Own"},
    "c1",
)
PROPOSE = tool_call(
    "propose_fact",
    {"kind": "certificate", "text": "Tools of the Trade: Linux and SQL", "quote": "Awarded to"},
    "c2",
)
INVENTED = tool_call(
    "propose_fact",
    {"kind": "certificate", "text": "AWS Solutions Architect", "quote": "AWS Solutions"},
    "c3",
)
DONE = AIMessage(content="Done.")


def _used(text: str, tokens_in: int, tokens_out: int) -> AIMessage:
    return AIMessage(
        content=text,
        usage_metadata={
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "total_tokens": tokens_in + tokens_out,
        },
        response_metadata={"model_name": "fake-vision"},
    )


@pytest.fixture
def image(tmp_path: Path) -> Path:
    """A certificate image; its bytes are never decoded, the vision model is fake."""
    path = tmp_path / "in" / "certificate.png"
    path.parent.mkdir()
    path.write_bytes(IMAGE)
    return path


def _ingest(target: Path, model, vision, store: InMemoryStore, data_dir: Path, **kwargs):
    return ingest(
        target,
        store=store,
        data_dir=data_dir,
        model=model,
        vision_model=vision,
        settings=AppSettings(),
        **kwargs,
    )


# --- transcribe ---


def test_transcribe_sends_the_image_once_and_returns_its_text(
    recording_model: Callable,
) -> None:
    model = recording_model(AIMessage(content=f"  {TRANSCRIPT}\n"))

    text = transcribe(IMAGE, "image/png", model)

    assert text == TRANSCRIPT
    [[message]] = model.prompts
    blocks = message.content_blocks
    assert [b["type"] for b in blocks] == ["text", "image"]
    assert blocks[1]["base64"] == base64.b64encode(IMAGE).decode()
    assert blocks[1]["mime_type"] == "image/png"


@pytest.mark.parametrize("reply", ["", "NO TEXT", "[unreadable]\n [unreadable]"])
def test_no_readable_text_is_none(reply: str, recording_model: Callable) -> None:
    assert transcribe(IMAGE, "image/png", recording_model(AIMessage(content=reply))) is None


# --- ingest ---


def test_image_is_transcribed_kept_and_quoted_against_the_transcript(
    image: Path, scripted: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    vision, _ = scripted(_used(TRANSCRIPT, 700, 30))
    agent, _ = scripted(CLASSIFY, PROPOSE, INVENTED, DONE)

    [result] = _ingest(image, agent, vision, store, tmp_path / "data").documents

    assert (result.status, result.document_type) == ("complete", "certificate")
    folder = sources_dir(tmp_path / "data")
    assert (folder / f"{result.document_id}.txt").read_text() == TRANSCRIPT
    assert (folder / f"{result.document_id}.png").read_bytes() == IMAGE
    [fact] = load_facts(store)  # the invented certificate's quote is not in the transcript
    assert fact.text == "Tools of the Trade: Linux and SQL"
    assert (fact.evidence[0].source_type, fact.evidence[0].location) == (
        "file",
        "vision transcript, line 2",
    )
    assert result.model_calls == 5  # one vision call and four agent calls
    assert (result.input_tokens, result.output_tokens) == (700, 30)


def test_image_without_text_is_skipped_without_an_agent_run(
    image: Path, scripted: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    vision, _ = scripted(AIMessage(content="NO TEXT"))
    agent, agent_script = scripted()

    [result] = _ingest(image, agent, vision, store, tmp_path / "data").documents

    assert (result.status, result.reason) == ("skipped", "no readable text in the image")
    assert agent_script.calls == 0
    assert result.model_calls == 1


def test_failed_vision_call_is_incomplete_and_retried_next_time(
    image: Path, scripted: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    vision, _ = scripted(RuntimeError("vision endpoint down"))
    agent, agent_script = scripted()

    [failed] = _ingest(image, agent, vision, store, tmp_path / "data").documents

    assert failed.status == "incomplete"
    assert "vision endpoint down" in failed.reason
    assert agent_script.calls == 0
    assert store.get(("default", SOURCES), failed.document_id) is None
    vision_again, script_again = scripted(AIMessage(content="NO TEXT"))
    _ingest(image, agent, vision_again, store, tmp_path / "data")
    assert script_again.calls == 1


def test_same_image_again_makes_no_vision_call_unless_forced(
    image: Path, scripted: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    vision, _ = scripted(_used(TRANSCRIPT, 700, 30))
    agent, _ = scripted(CLASSIFY, PROPOSE, DONE)
    _ingest(image, agent, vision, store, tmp_path / "data")

    unused, unused_script = scripted()
    [again] = _ingest(image, agent, unused, store, tmp_path / "data").documents
    assert again.status == "skipped" and "already ingested" in again.reason
    assert unused_script.calls == 0

    forced, forced_script = scripted(AIMessage(content="NO TEXT"))
    _ingest(image, agent, forced, store, tmp_path / "data", force=True)
    assert forced_script.calls == 1


def test_image_changed_since_it_was_read_is_skipped(
    image: Path,
    scripted: Callable,
    store: InMemoryStore,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class ChangingConnector(FilesConnector):
        def fetch(self, target: str) -> FetchResult:
            result = super().fetch(target)
            image.write_bytes(b"other bytes")
            return result

    monkeypatch.setattr(api, "get_connector", lambda *args: ChangingConnector())
    vision, vision_script = scripted()
    agent, _ = scripted()

    [result] = _ingest(image, agent, vision, store, tmp_path / "data").documents

    assert (result.status, result.reason) == (
        "skipped",
        "file changed since it was read; ingest it again",
    )
    assert vision_script.calls == 0


def test_no_image_means_no_vision_model_is_built(
    scripted: Callable, store: InMemoryStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_vision(role: str = "main", settings: object = None) -> object:
        raise AssertionError(f"{role} model built")

    monkeypatch.setattr(api, "get_chat_model", no_vision)
    notes = tmp_path / "notes.txt"
    notes.write_text("I taught Data Structures labs.\n")
    classify = tool_call("classify_document", {"document_type": "notes", "reason": "notes"})
    agent, _ = scripted(classify, DONE)

    [result] = ingest(
        notes, store=store, data_dir=tmp_path / "data", model=agent, settings=AppSettings()
    ).documents

    assert result.status == "complete"
