"""The Profile vault's public API (plain Python around the agent, D42).

`ingest` reads files through the files connector, keeps each document's text in a
read-only sources folder, and runs the vault agent once per new document. An image is first
transcribed by the `vision` model; the agent reads the transcript (V-004, D48).
`ingest_github` reads the user's ticked GitHub repos, in batches, with the repo-reader
subagent (V-005, D49). `sync` reads new or changed repos and changed files read before,
and `daily` runs it under a token cap for the user's scheduler (V-006, D50). Review,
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
from langgraph.store.base import BaseStore, Item

from hirelight.components.vault.agent import build_agent, github_task_message, task_message
from hirelight.components.vault.backup import (
    BackupError,
    ExportError,
    ImportCounts,
    export_profile,
    import_profile,
)
from hirelight.components.vault.filing import ProposalError, file_proposal
from hirelight.components.vault.github import (
    TOKENS_PER_REPO,
    batches,
    combine,
    forks,
    index_lines,
    load_ticks,
    save_ticks,
    starting_ticks,
)
from hirelight.components.vault.lock import VaultBusy, vault_lock
from hirelight.components.vault.memory import add_rule, forget_rule, list_rules
from hirelight.components.vault.prefs import get_preferences, set_contact, set_preferences
from hirelight.components.vault.questions import (
    QuestionError,
    add_user_fact,
    answer,
    dismiss,
    open_questions,
)
from hirelight.components.vault.review import (
    FactEdit,
    bullet_matches,
    confirm,
    edit,
    merge,
    move,
    pending_facts,
    reject,
)
from hirelight.components.vault.store import open_vault_store
from hirelight.components.vault.tools import VaultRun
from hirelight.components.vault.vision import transcribe
from hirelight.config import AppSettings, StorageSettings
from hirelight.connectors import ConnectorError, get_connector
from hirelight.connectors.github import GitHubConnector, RepoListing
from hirelight.contracts import (
    DocumentResult,
    IgnoredItem,
    IngestReport,
    SkippedFile,
    SourceDocument,
    utc_now,
)
from hirelight.llm import get_chat_model, track_usage
from hirelight.log import mask_pii
from hirelight.storage import (
    ProfileReader,
    ReindexCounts,
    count_unsearchable,
    load_facts,
    reindex_facts,
)

logger = logging.getLogger(__name__)

__all__ = [
    "TOKENS_PER_REPO",
    "BackupError",
    "ExportError",
    "FactEdit",
    "ImportCounts",
    "ProfileReader",
    "ProposalError",
    "QuestionError",
    "ReindexCounts",
    "VaultBusy",
    "add_rule",
    "add_user_fact",
    "answer",
    "bullet_matches",
    "confirm",
    "daily",
    "daily_failed",
    "daily_line",
    "dismiss",
    "edit",
    "export_profile",
    "file_proposal",
    "forget_rule",
    "get_preferences",
    "import_profile",
    "ingest",
    "ingest_github",
    "last_daily",
    "list_rules",
    "load_ticks",
    "merge",
    "move",
    "open_questions",
    "pending_facts",
    "reader",
    "reindex",
    "reject",
    "save_ticks",
    "set_contact",
    "set_preferences",
    "starting_ticks",
    "sync",
    "unsearchable_line",
]

SOURCES = "sources"
# What a repo's listing says about its state; the listing skip matches records on them (V-010).
LISTING_KEYS = ("pushed_at", "updated_at", "default_branch")
# Saved on a repo's source record: the listing values and the releases line.
RECORDED_KEYS = (*LISTING_KEYS, "releases")
DAILY = "daily"
CAP_REASON = "daily token cap reached; next check"
GITHUB_TIP = 'not used: run "vault connect github" once to choose repos'
GONE_REASON = "gone or moved; its facts are unchanged"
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
    data_dir = data_dir or StorageSettings().hirelight_data_dir
    store = store or open_vault_store(data_dir / "hirelight.db")
    with vault_lock(data_dir):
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
                    _ingest_one(
                        document, agent, store, folder, vision, user_id=user_id, force=force
                    )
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
        return _skipped(document, f"already ingested on {previous.value['ingested_at'][:10]}")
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
    message = task_message(document, facts_stored=bool(load_facts(store, user_id)))
    if _run_agent(agent, run, message, counter):
        _record_source(store, user_id, document)
    return run.result


def _run_agent(agent: CompiledStateGraph, run: VaultRun, message: str, counter: RunCounter) -> bool:
    """Run the agent on its document's own thread; True when the run completed."""
    document = run.document
    try:
        agent.invoke(
            {"messages": [message]},
            context=run,
            config={"configurable": {"thread_id": document.id}, "callbacks": [counter]},
        )
    except Exception as error:  # a failed run must not stop the other documents
        run.result.reason = _error_line(error)
        logger.warning("vault: %s incomplete: %s", document.name, run.result.reason)
        return False
    else:
        run.result.status = "complete"
        return True
    finally:
        _count(run.result, counter)
        logger.info("vault: %s took %d model calls", document.name, counter.model_calls)


def ingest_github(
    repos: list[str] | None = None,
    *,
    force: bool = False,
    user_id: str = "default",
    store: BaseStore | None = None,
    data_dir: Path | None = None,
    model: BaseChatModel | None = None,
    settings: AppSettings | None = None,
    connector: GitHubConnector | None = None,
    max_tokens: int | None = None,
    login: str | None = None,
    listings: list[RepoListing] | None = None,
) -> IngestReport:
    """Read the user's GitHub repos into proposed projects, skills and evidence (V-005, D49).

    `repos` names `owner/repo` (a bare name is the user's own); `None` uses the saved
    checklist ticks, or public non-forks the first time. Forks are never read. Unless
    `force`, a repo whose listing values and releases line match its last read is not
    downloaded (V-010), and a downloaded repo whose text is unchanged since a complete run
    is skipped. `login` and `listings` are the ones a caller already fetched, so the listing
    is sent once per command. Nothing reaches a model when nothing is left to read. With
    `max_tokens`, no batch starts once the run has spent that many; its repos are skipped
    and not recorded (the daily cap, V-006). Raises `ConnectorError` without a token, for a
    refused token or a spent rate limit, before any model call, and `VaultBusy` when another
    vault run holds the lock.
    """
    settings = settings or AppSettings.load()
    data_dir = data_dir or StorageSettings().hirelight_data_dir
    store = store or open_vault_store(data_dir / "hirelight.db")
    with vault_lock(data_dir):
        github = connector or get_connector("github", settings)
        login = login or github.login()
        listings = github.list_repos() if listings is None else listings
        report = IngestReport(user_id=user_id, target="github", skipped_files=forks(listings))
        if repos is None:
            names = starting_ticks(listings, load_ticks(store, user_id))
        else:
            names = {name if "/" in name else f"{login}/{name}" for name in repos}
            names -= {r.full_name for r in listings if r.fork}
        if not force:
            names, unchanged = _skip_from_listing(github, store, user_id, names, listings)
            report.skipped_files += unchanged
        fetched = github.fetch(",".join(sorted(names)))
        report.skipped_files += [SkippedFile(uri=s.uri, reason=s.reason) for s in fetched.skipped]
        to_read = []
        for document in fetched.documents:
            previous = None if force else _ingested_before(store, user_id, document)
            if previous:
                ingested_at = previous.value["ingested_at"]
                reason = f"unchanged since {ingested_at[:10]}"
                report.skipped_files.append(SkippedFile(uri=document.uri, reason=reason))
                # The same text at newer listing values: save them, so the next run skips
                # this repo from the listing.
                _record_source(store, user_id, document, key=previous.key, ingested_at=ingested_at)
            else:
                to_read.append(document)
        if to_read:
            folder = sources_dir(data_dir)
            folder.mkdir(parents=True, exist_ok=True)
            agent = build_agent(
                model or get_chat_model("main"), folder, settings.vault, store, github=True
            )
            with track_usage("vault") as usage:
                for batch in batches(to_read):
                    if _capped(report, max_tokens):
                        report.skipped_files += [_cap_skip(d.uri) for d in batch]
                        continue
                    report.documents.append(
                        _ingest_batch(batch, login, agent, store, folder, user_id)
                    )
            report.tokens = {name: c["total_tokens"] for name, c in usage.usage_metadata.items()}
        report.finished_at = utc_now()
        return report


def sync(
    source: str | None = None,
    *,
    max_tokens: int | None = None,
    user_id: str = "default",
    store: BaseStore | None = None,
    data_dir: Path | None = None,
    model: BaseChatModel | None = None,
    settings: AppSettings | None = None,
    connector: GitHubConnector | None = None,
    vision_model: BaseChatModel | None = None,
) -> IngestReport:
    """Read new or changed GitHub repos, then changed files read before (V-006, D50).

    `source` is `"github"`, `"files"` or `None` for both. GitHub uses the saved checklist
    ticks plus public non-forks new since then; with no saved ticks it is skipped with a
    tip, and a GitHub error is one skipped item while files still run. Files are the paths
    recorded by earlier ingests: a changed one is ingested again, a missing one is
    reported and its facts stay. With `max_tokens`, nothing new starts once that many
    tokens are spent. Only proposals and questions come out: nothing confirmed changes.
    Raises `VaultBusy` when another vault run holds the lock.
    """
    settings = settings or AppSettings.load()
    data_dir = data_dir or StorageSettings().hirelight_data_dir
    store = store or open_vault_store(data_dir / "hirelight.db")
    with vault_lock(data_dir):
        report = IngestReport(user_id=user_id, target=f"sync:{source}" if source else "sync")
        if source != "files":
            if load_ticks(store, user_id) is None:
                report.skipped_files.append(SkippedFile(uri="github", reason=GITHUB_TIP))
            else:
                try:
                    part = ingest_github(
                        user_id=user_id,
                        store=store,
                        data_dir=data_dir,
                        model=model,
                        settings=settings,
                        connector=connector,
                        max_tokens=max_tokens,
                    )
                except ConnectorError as error:
                    report.skipped_files.append(
                        SkippedFile(uri="github", reason=_error_line(error))
                    )
                else:
                    _merge(report, part)
        if source != "github":
            _sync_files(report, max_tokens, store, data_dir, settings, model, vision_model, user_id)
        report.finished_at = utc_now()
        return report


def _sync_files(
    report: IngestReport,
    max_tokens: int | None,
    store: BaseStore,
    data_dir: Path,
    settings: AppSettings,
    model: BaseChatModel | None,
    vision_model: BaseChatModel | None,
    user_id: str,
) -> None:
    """Ingest again every recorded file whose bytes changed; report gone ones."""
    folder = sources_dir(data_dir)
    # Built only when a file has changed, so an all-unchanged sync builds no model.
    agent = cache(
        lambda: build_agent(model or get_chat_model("main"), folder, settings.vault, store)
    )
    vision = cache(lambda: vision_model or get_chat_model("vision"))
    files = get_connector("files", settings)
    with track_usage("vault") as usage:
        for uri in _recorded_paths(store, user_id):
            if not Path(uri).exists():
                report.skipped_files.append(SkippedFile(uri=uri, reason=GONE_REASON))
                continue
            if _capped(report, max_tokens):
                report.skipped_files.append(_cap_skip(uri))
                continue
            try:
                fetched = files.fetch(uri)
            except ConnectorError as error:
                report.skipped_files.append(SkippedFile(uri=uri, reason=_error_line(error)))
                continue
            report.skipped_files += [
                SkippedFile(uri=s.uri, reason=s.reason) for s in fetched.skipped
            ]
            for document in fetched.documents:
                if previous := _ingested_before(store, user_id, document):
                    reason = f"unchanged since {previous.value['ingested_at'][:10]}"
                    report.skipped_files.append(SkippedFile(uri=uri, reason=reason))
                    continue
                folder.mkdir(parents=True, exist_ok=True)
                result = _ingest_one(
                    document, agent(), store, folder, vision, user_id=user_id, force=False
                )
                report.documents.append(result)
    _add_tokens(report, {name: c["total_tokens"] for name, c in usage.usage_metadata.items()})


def _recorded_paths(store: BaseStore, user_id: str) -> list[str]:
    """Every file path an earlier ingest recorded, once each; GitHub repos left out."""
    records = store.search((user_id, SOURCES), limit=10_000)
    return sorted(
        {r.value["uri"] for r in records if not r.value["uri"].startswith("https://github.com/")}
    )


def _spent(report: IngestReport) -> int:
    """Tokens the report's runs spent so far (the repo-reader's included)."""
    return sum(d.input_tokens + d.output_tokens for d in report.documents)


def _capped(report: IngestReport, max_tokens: int | None) -> bool:
    return max_tokens is not None and _spent(report) >= max_tokens


def _cap_skip(uri: str) -> SkippedFile:
    return SkippedFile(uri=uri, reason=CAP_REASON)


def _add_tokens(report: IngestReport, tokens: dict[str, int]) -> None:
    for name, count in tokens.items():
        report.tokens[name] = report.tokens.get(name, 0) + count


def _merge(report: IngestReport, part: IngestReport) -> None:
    """Add one source's report to the sync report."""
    report.documents += part.documents
    report.skipped_files += part.skipped_files
    _add_tokens(report, part.tokens)


def daily(
    *,
    user_id: str = "default",
    store: BaseStore | None = None,
    data_dir: Path | None = None,
    settings: AppSettings | None = None,
    model: BaseChatModel | None = None,
    connector: GitHubConnector | None = None,
    vision_model: BaseChatModel | None = None,
) -> IngestReport | None:
    """The daily check: `sync` under the `[vault.daily]` cap, its report saved (V-006, D50).

    Returns `None`, touching nothing, when the check is off. Never interactive: memory
    suggestions wait for `vault review` and questions for `vault questions`.
    """
    settings = settings or AppSettings.load()
    if not settings.vault.daily.enabled:
        return None
    data_dir = data_dir or StorageSettings().hirelight_data_dir
    store = store or open_vault_store(data_dir / "hirelight.db")
    report = sync(
        max_tokens=settings.vault.daily.max_tokens,
        user_id=user_id,
        store=store,
        data_dir=data_dir,
        model=model,
        settings=settings,
        connector=connector,
        vision_model=vision_model,
    )
    store.put((user_id, DAILY), "last", report.model_dump(mode="json"))
    return report


def last_daily(store: BaseStore, user_id: str = "default") -> IngestReport | None:
    """The report of the last daily check, or `None` if none has run."""
    item = store.get((user_id, DAILY), "last")
    return IngestReport.model_validate(item.value) if item else None


def _github_error(report: IngestReport) -> str | None:
    """Why the GitHub part failed, or `None` (the no-ticks tip is not a failure)."""
    return next(
        (s.reason for s in report.skipped_files if s.uri == "github" and s.reason != GITHUB_TIP),
        None,
    )


def daily_failed(report: IngestReport) -> bool:
    """True when a run is incomplete or the GitHub part failed: the scheduler should see it."""
    return _github_error(report) is not None or any(
        d.status == "incomplete" for d in report.documents
    )


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def daily_line(report: IngestReport) -> str:
    """One line on a daily check, for `vault review` and `vault show`."""
    documents = report.documents
    proposed = sum(len(d.facts_proposed) for d in documents)
    asked = sum(len(d.questions) for d in documents)
    incomplete = sum(d.status == "incomplete" for d in documents)
    line = (
        f"Daily check {(report.finished_at or report.started_at).date()}: "
        f"{_plural(len(documents), 'document')} read, {_plural(proposed, 'fact')} proposed, "
        f"{_plural(asked, 'question')}, {len(report.skipped_files)} skipped, "
        f"{incomplete} incomplete ({sum(report.tokens.values()):,} tokens)"
    )
    error = _github_error(report)
    return f"{line}; GitHub: {error}" if error else line


def reader(
    *, user_id: str = "default", store: BaseStore | None = None, data_dir: Path | None = None
) -> ProfileReader:
    """The vault's public read entry: confirmed facts, search by meaning, facts by skill.

    Other components call this instead of opening the store themselves (CLAUDE.md section 8).
    """
    data_dir = data_dir or StorageSettings().hirelight_data_dir
    return ProfileReader(store or open_vault_store(data_dir / "hirelight.db"), user_id)


def reindex(
    *,
    everything: bool = False,
    user_id: str = "default",
    store: BaseStore | None = None,
    data_dir: Path | None = None,
) -> ReindexCounts:
    """Embed confirmed facts that have no vector or a stale one; `everything` redoes all.

    For facts confirmed before V-007, or while Ollama was down. Holds the vault lock.
    """
    data_dir = data_dir or StorageSettings().hirelight_data_dir
    store = store or open_vault_store(data_dir / "hirelight.db")
    with vault_lock(data_dir):
        return reindex_facts(store, user_id, everything=everything)


def unsearchable_line(store: BaseStore, user_id: str = "default") -> str | None:
    """A warning line when confirmed facts cannot be found by search yet, else `None`."""
    count = count_unsearchable(store, user_id)
    if count == 0:
        return None
    verb = "is" if count == 1 else "are"
    return (
        f"{_plural(count, 'fact')} {verb} not searchable yet (or out of date): start Ollama, "
        'then run "vault reindex"'
    )


def _ingest_batch(
    batch: list[SourceDocument],
    login: str,
    agent: CompiledStateGraph,
    store: BaseStore,
    folder: Path,
    user_id: str,
) -> DocumentResult:
    """One run over a batch's combined text; its repos are recorded only if it completes."""
    combined = combine(batch, login)
    (folder / f"{combined.id}.txt").write_text(combined.text, encoding="utf-8")
    run = VaultRun.start(combined, store=store, user_id=user_id, document_type="github")
    stored = bool(load_facts(store, user_id))
    message = github_task_message(combined, index_lines(batch), facts_stored=stored)
    if _run_agent(agent, run, message, RunCounter()):
        for document in batch:  # an incomplete batch is read again next time
            _record_source(store, user_id, document)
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


def _ingested_before(store: BaseStore, user_id: str, document: SourceDocument) -> Item | None:
    """The source record of a document with the same content, or `None`.

    A repo is matched on `content_sha256` (its text without the commits line, D50), then on
    `sha256`, which also covers V-005 records that have no `content_sha256`.
    """
    for key in ("content_sha256", "sha256"):
        if value := document.metadata.get(key):
            items = store.search((user_id, SOURCES), filter={key: value}, limit=1)
            if items:
                return items[0]
    return None


def _record_source(
    store: BaseStore,
    user_id: str,
    document: SourceDocument,
    *,
    key: str | None = None,
    ingested_at: str | None = None,
) -> None:
    """Remember a fully ingested document, so the same bytes are not read twice.

    With `key` and `ingested_at`, the record of an earlier read of the same text is updated
    instead: its date stays, its listing values become the document's (V-010).
    """
    store.put(
        (user_id, SOURCES),
        key or document.id,
        {
            "name": document.name,
            "uri": document.uri,
            "media_type": document.media_type,
            "sha256": document.metadata.get("sha256", ""),
            **({"content_sha256": c} if (c := document.metadata.get("content_sha256")) else {}),
            "ingested_at": ingested_at or utc_now().isoformat(),
            # A repo's listing values and releases line, for the listing skip (V-010).
            **{k: v for k in RECORDED_KEYS if (v := document.metadata.get(k))},
        },
    )


def listing_records(store: BaseStore, user_id: str, repo: RepoListing) -> list[Item]:
    """Source records of `repo` read at the listing's pushed_at, updated_at and default_branch.

    Empty when any of the three is missing from the listing. The listing's timestamps only
    move forward, so a match with any record means this state was read.
    """
    values = {k: getattr(repo, k) for k in LISTING_KEYS}
    if not all(values.values()):
        return []
    uri = f"https://github.com/{repo.full_name}"
    return store.search((user_id, SOURCES), filter={"uri": uri, **values}, limit=20)


def _skip_from_listing(
    github: GitHubConnector,
    store: BaseStore,
    user_id: str,
    names: set[str],
    listings: list[RepoListing],
) -> tuple[set[str], list[SkippedFile]]:
    """Leave out the repos whose listing values and releases line match a past read (V-010).

    A matching repo costs one releases GET instead of a download; when that GET fails it is
    downloaded as before. Returns the names still to download and the skipped repos.
    """
    by_name = {repo.full_name: repo for repo in listings}
    left, skipped = set(names), []
    for name in sorted(names):
        records = listing_records(store, user_id, by_name[name]) if name in by_name else []
        if not records:
            continue
        line = github.releases_of(name)
        matching = [r.value["ingested_at"] for r in records if r.value.get("releases") == line]
        if line is not None and matching:
            left.discard(name)
            reason = f"unchanged since {max(matching)[:10]} (listing)"
            skipped.append(SkippedFile(uri=f"https://github.com/{name}", reason=reason))
    return left, skipped
