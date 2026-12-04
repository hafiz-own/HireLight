"""The Profile vault's public API (plain Python around the agent, D42).

`ingest` reads files through the files connector, keeps each document's text in a
read-only sources folder, and runs the vault agent once per new document. An image is first
transcribed by the `vision` model; the agent reads the transcript (V-004, D48). Review,
memory rules, preferences and contact (V-002) and answering questions (V-003) are plain
Python, re-exported here so other code imports only this module (CLAUDE.md section 8).
"""

import hashlib
import logging
import shutil
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.language_models import BaseChatModel
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.base import BaseStore

from rizzume.components.vault.agent import build_agent, task_message
from rizzume.components.vault.memory import add_rule, forget_rule, list_rules
from rizzume.components.vault.prefs import get_preferences, set_contact, set_preferences
from rizzume.components.vault.questions import (
    QuestionError,
    add_user_fact,
    answer,
    dismiss,
    open_questions,
)
from rizzume.components.vault.review import (
    FactEdit,
    bullet_matches,
    confirm,
    edit,
    merge,
    move,
    pending_facts,
    reject,
)
from rizzume.components.vault.tools import VaultRun
from rizzume.components.vault.vision import transcribe
from rizzume.config import AppSettings, StorageSettings
from rizzume.connectors import get_connector
from rizzume.contracts import (
    DocumentResult,
    IgnoredItem,
    IngestReport,
    SkippedFile,
    SourceDocument,
    utc_now,
)
from rizzume.llm import get_chat_model, track_usage
from rizzume.log import mask_pii
from rizzume.storage import connect, load_facts, open_store

logger = logging.getLogger(__name__)

__all__ = [
    "FactEdit",
    "QuestionError",
    "add_rule",
    "add_user_fact",
    "answer",
    "bullet_matches",
    "confirm",
    "dismiss",
    "edit",
    "forget_rule",
    "get_preferences",
    "ingest",
    "list_rules",
    "merge",
    "move",
    "open_questions",
    "pending_facts",
    "reject",
    "set_contact",
    "set_preferences",
]

SOURCES = "sources"
SCANNED_PDF = (
    "scanned PDF with no text layer: export the pages as images and ingest those "
    "(OCR is not supported yet)"
)


class RunCounter(UsageMetadataCallbackHandler):
    """Tokens per model (as the parent class) plus model and tool calls, for one run."""

    def __init__(self) -> None:
        super().__init__()
        self.model_calls = 0
        self.tool_calls = 0

    def on_chat_model_start(self, *args: Any, **kwargs: Any) -> None:
        """Count every model call, including one that then fails."""
        self.model_calls += 1

    def on_tool_start(self, *args: Any, **kwargs: Any) -> None:
        """Count every tool call."""
        self.tool_calls += 1


def sources_dir(data_dir: Path) -> Path:
    """Where each ingested document's extracted text is kept, as `<doc_id>.txt`."""
    return data_dir / "vault" / SOURCES


def ingest(
    target: str | Path,
    *,
    force: bool = False,
    user_id: str = "default",
    store: BaseStore | None = None,
    data_dir: Path | None = None,
    model: BaseChatModel | None = None,
    settings: AppSettings | None = None,
    vision_model: BaseChatModel | None = None,
) -> IngestReport:
    """Read a file or folder into proposed facts, the contact and questions.

    A document already ingested (same bytes) is skipped unless `force`. A run that fails
    keeps what it proposed, is reported incomplete and is not recorded, so the next ingest
    runs it again. Images are transcribed first with `vision_model` (default: the `vision`
    role, built only if an image comes up). Raises `ConnectorError` if `target` cannot be
    read at all.
    """
    settings = settings or AppSettings.load()
    data_dir = data_dir or StorageSettings().rizzume_data_dir
    store = store or open_store(connect(data_dir / "rizzume.db"))
    report = IngestReport(user_id=user_id, target=str(target))
    fetched = get_connector("files", settings).fetch(str(target))
    report.skipped_files = [SkippedFile(uri=s.uri, reason=s.reason) for s in fetched.skipped]
    folder = sources_dir(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    agent = build_agent(model or get_chat_model("main"), folder, settings.vault, store)
    vision = cache(lambda: vision_model or get_chat_model("vision"))
    with track_usage("vault") as usage:
        for document in fetched.documents:
            report.documents.append(
                _ingest_one(document, agent, store, folder, vision, user_id=user_id, force=force)
            )
    report.tokens = {name: c["total_tokens"] for name, c in usage.usage_metadata.items()}
    report.finished_at = utc_now()
    return report


def _ingest_one(
    document: SourceDocument,
    agent: CompiledStateGraph,
    store: BaseStore,
    folder: Path,
    vision: Callable[[], BaseChatModel],
    *,
    user_id: str,
    force: bool,
) -> DocumentResult:
    """Run the agent over one document, unless it is empty or already ingested."""
    previous = None if force else _ingested_before(store, user_id, document)
    if previous:
        return _skipped(document, f"already ingested on {previous[:10]}")
    counter = RunCounter()
    if document.metadata.get("needs_vision") == "true":
        transcribed = _transcribed(document, folder, vision(), counter)
        if isinstance(transcribed, DocumentResult):
            return transcribed
        document = transcribed
    if not document.text.strip():
        scanned = document.metadata.get("needs_ocr") == "true"
        return _skipped(document, SCANNED_PDF if scanned else "no text")
    (folder / f"{document.id}.txt").write_text(document.text, encoding="utf-8")
    run = VaultRun.start(document, store=store, user_id=user_id)
    if pages := document.metadata.get("empty_pages"):
        reason = "no text layer (scanned); not read"
        run.result.ignored.append(
            IgnoredItem(item=f"pages {pages.replace(',', ', ')}", reason=reason)
        )
    try:
        agent.invoke(
            {"messages": [task_message(document, facts_stored=bool(load_facts(store, user_id)))]},
            context=run,
            config={"configurable": {"thread_id": document.id}, "callbacks": [counter]},
        )
    except Exception as error:  # a failed run must not stop the other documents
        run.result.reason = _error_line(error)
        logger.warning("vault: %s incomplete: %s", document.name, run.result.reason)
    else:
        run.result.status = "complete"
        _record_source(store, user_id, document)
    finally:
        _count(run.result, counter)
    logger.info("vault: %s took %d model calls", document.name, counter.model_calls)
    return run.result


def _transcribed(
    document: SourceDocument, folder: Path, model: BaseChatModel, counter: RunCounter
) -> SourceDocument | DocumentResult:
    """The image document with its transcript as text, or the result that ends it here.

    The image is kept next to the transcript in the sources folder, so the user (and the
    agent, if ever needed) can check what the transcript was made from.
    """
    path = Path(document.uri)
    try:
        data = path.read_bytes()
    except OSError:
        data = b""
    if hashlib.sha256(data).hexdigest() != document.metadata.get("sha256"):
        return _skipped(document, "file changed since it was read; ingest it again")
    try:
        text = transcribe(data, document.media_type, model, callbacks=[counter])
    except Exception as error:  # a failed vision call must not stop the other documents
        result = DocumentResult(document_id=document.id, name=document.name, status="incomplete")
        result.reason = _error_line(error)
        _count(result, counter)
        logger.warning("vault: %s incomplete: %s", document.name, result.reason)
        return result
    if text is None:
        result = _skipped(document, "no readable text in the image")
        _count(result, counter)
        return result
    shutil.copyfile(path, folder / f"{document.id}{path.suffix.lower()}")
    metadata = document.metadata | {"transcribed_by": getattr(model, "model_name", "") or "vision"}
    return document.model_copy(update={"text": text, "metadata": metadata})


def _error_line(error: Exception) -> str:
    """The first line of an error, masked, or the error's type when it has no message."""
    message = str(error).strip()
    return mask_pii(message.splitlines()[0]) if message else type(error).__name__


def _count(result: DocumentResult, counter: RunCounter) -> None:
    """Copy what one run cost into its result, summed over models."""
    result.model_calls = counter.model_calls
    result.tool_calls = counter.tool_calls
    result.input_tokens = sum(u["input_tokens"] for u in counter.usage_metadata.values())
    result.output_tokens = sum(u["output_tokens"] for u in counter.usage_metadata.values())


def _skipped(document: SourceDocument, reason: str) -> DocumentResult:
    return DocumentResult(
        document_id=document.id, name=document.name, status="skipped", reason=reason
    )


def _ingested_before(store: BaseStore, user_id: str, document: SourceDocument) -> str | None:
    """When a document with the same bytes was ingested, or `None`."""
    sha256 = document.metadata.get("sha256")
    if not sha256:
        return None
    items = store.search((user_id, SOURCES), filter={"sha256": sha256}, limit=1)
    return items[0].value["ingested_at"] if items else None


def _record_source(store: BaseStore, user_id: str, document: SourceDocument) -> None:
    """Remember a fully ingested document, so the same bytes are not read twice."""
    store.put(
        (user_id, SOURCES),
        document.id,
        {
            "name": document.name,
            "uri": document.uri,
            "media_type": document.media_type,
            "sha256": document.metadata.get("sha256", ""),
            "ingested_at": utc_now().isoformat(),
        },
    )
