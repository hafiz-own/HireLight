"""`daily`: off by default, the settings' cap, the saved report and its line (V-006, D50)."""

from collections.abc import Callable
from pathlib import Path

from langchain.messages import AIMessage
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault import memory
from hirelight.components.vault.api import (
    GITHUB_TIP,
    daily,
    daily_failed,
    daily_line,
    ingest,
    last_daily,
)
from hirelight.config import AppSettings, DailySettings, VaultSettings
from hirelight.contracts import DocumentResult, IngestReport, SkippedFile
from hirelight.storage import load_questions
from hirelight.testing import tool_call

DONE = AIMessage(content="Done.")


def _settings(enabled: bool, max_tokens: int = 100_000) -> AppSettings:
    return AppSettings(
        vault=VaultSettings(daily=DailySettings(enabled=enabled, max_tokens=max_tokens))
    )


def test_off_by_default_touches_nothing(
    tmp_path: Path, store: InMemoryStore, github_replay: Callable, scripted: Callable
) -> None:
    connector, transport = github_replay()
    model, script = scripted()

    report = daily(
        store=store, data_dir=tmp_path, settings=AppSettings(), model=model, connector=connector
    )

    assert report is None
    assert transport.requests == [] and script.calls == 0
    assert not (tmp_path / "vault" / "run.lock").exists()
    assert last_daily(store) is None


def test_on_runs_the_sync_saves_the_report_and_decides_nothing(
    tmp_path: Path, store: InMemoryStore, github_replay: Callable, scripted: Callable
) -> None:
    note = tmp_path / "fyp.md"
    note.write_text("# FYP\n\nI built HireLight.\n")
    first, _ = scripted(DONE)
    ingest(note, store=store, data_dir=tmp_path, model=first, settings=AppSettings())
    note.write_text("# FYP\n\nI built HireLight in 2026.\n")
    question = {"question": "Was HireLight a team project?", "context": "fyp.md does not say."}
    rule = {"note": "Word FYP facts in the past tense.", "reason": "fyp.md is finished work."}
    model, _ = scripted(
        tool_call("ask_question", question, "q1"), tool_call("suggest_memory", rule, "m1"), DONE
    )
    connector, _ = github_replay()

    report = daily(
        store=store, data_dir=tmp_path, settings=_settings(True), model=model, connector=connector
    )

    assert report is not None and last_daily(store) == report
    assert [d.name for d in report.documents] == ["fyp.md"]
    assert [q.status for q in load_questions(store)] == ["open"]
    assert len(memory.pending_suggestions(store=store)) == 1


def test_cap_comes_from_the_settings(
    tmp_path: Path, store: InMemoryStore, github_replay: Callable, scripted: Callable
) -> None:
    note = tmp_path / "fyp.md"
    note.write_text("one")
    first, _ = scripted(DONE)
    ingest(note, store=store, data_dir=tmp_path, model=first, settings=AppSettings())
    note.write_text("two")
    usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    model, script = scripted(AIMessage(content="Done.", usage_metadata=usage))
    connector, _ = github_replay()

    report = daily(
        store=store,
        data_dir=tmp_path,
        settings=_settings(True, 1),
        model=model,
        connector=connector,
    )

    assert report is not None and script.calls == 1  # nothing spent yet: the file starts


def _report(**fields: object) -> IngestReport:
    return IngestReport.model_validate({"target": "sync", **fields})


def test_daily_line_counts_the_report() -> None:
    document = DocumentResult(
        document_id="doc_1", name="fyp.md", status="complete", facts_proposed=["f1", "f2", "f3"]
    )
    report = _report(
        documents=[document],
        skipped_files=[SkippedFile(uri="github", reason=GITHUB_TIP)],
        tokens={"m": 24_310},
    )

    line = daily_line(report)

    assert line.startswith(f"Daily check {report.started_at.date()}: ")
    assert line.endswith(
        "1 document read, 3 facts proposed, 0 questions, 1 skipped, 0 incomplete (24,310 tokens)"
    )
    assert not daily_failed(report)


def test_github_error_is_named_and_fails_the_check() -> None:
    report = _report(
        skipped_files=[SkippedFile(uri="github", reason="GitHub refused the token (401)")]
    )

    assert daily_line(report).endswith("; GitHub: GitHub refused the token (401)")
    assert daily_failed(report)


def test_an_incomplete_run_fails_the_check() -> None:
    document = DocumentResult(document_id="doc_1", name="fyp.md", status="incomplete")

    assert daily_failed(_report(documents=[document]))
