"""`ingest`: one agent run per new document; proposals only; failures never lose work."""

import shutil
from collections.abc import Callable
from pathlib import Path

from langchain.messages import AIMessage
from langgraph.store.memory import InMemoryStore

from rizzume.components.vault.api import SOURCES, ingest, sources_dir
from rizzume.config import AppSettings
from rizzume.storage import ProfileReader, load_facts
from rizzume.testing import tool_call

CLASSIFY = tool_call("classify_document", {"document_type": "cv", "reason": "a resume"}, "c1")
KOTLIN = tool_call("propose_fact", {"kind": "skill", "text": "Kotlin", "quote": "Kotlin"}, "c2")
CONTACT = tool_call("propose_contact", {"name": "Hafiz Own", "quote": "Hafiz Own"}, "c3")
DONE = AIMessage(content="Done.")


def _ingest(target: Path, model, store: InMemoryStore, data_dir: Path, **kwargs):
    return ingest(
        target, store=store, data_dir=data_dir, model=model, settings=AppSettings(), **kwargs
    )


def test_ingest_proposes_and_saves_contact_but_confirms_nothing(
    cv_dir: Path, scripted: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    model, _ = scripted(CLASSIFY, KOTLIN, CONTACT, DONE)

    report = _ingest(cv_dir / "resume.tex", model, store, tmp_path)

    [result] = report.documents
    assert (result.status, result.document_type, result.contact) == ("complete", "cv", "saved")
    assert len(result.facts_proposed) == 1
    assert (sources_dir(tmp_path) / f"{result.document_id}.txt").read_text().startswith("%")
    assert store.get(("default", SOURCES), result.document_id) is not None
    reader = ProfileReader(store)
    assert reader.facts() == []  # no unconfirmed fact leaks
    assert reader.contact().name == "Hafiz Own"
    assert report.finished_at is not None


def test_same_bytes_again_make_no_model_call(
    cv_dir: Path, scripted: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    first, _ = scripted(CLASSIFY, KOTLIN, DONE)
    _ingest(cv_dir / "resume.tex", first, store, tmp_path)
    second, script = scripted()

    report = _ingest(cv_dir / "resume.tex", second, store, tmp_path)

    assert report.documents[0].status == "skipped"
    assert report.documents[0].reason.startswith("already ingested on ")
    assert script.calls == 0


def test_force_runs_again_without_duplicates(
    cv_dir: Path, scripted: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    first, _ = scripted(CLASSIFY, KOTLIN, DONE)
    _ingest(cv_dir / "resume.tex", first, store, tmp_path)
    again, script = scripted(CLASSIFY, KOTLIN, DONE)

    report = _ingest(cv_dir / "resume.tex", again, store, tmp_path, force=True)

    assert report.documents[0].status == "complete"
    assert script.calls == 3
    assert [fact.text for fact in load_facts(store)] == ["Kotlin"]


def test_failed_run_keeps_proposals_and_the_folder_continues(
    cv_dir: Path, scripted: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    folder = tmp_path / "cv"
    folder.mkdir()
    for name in ("resume.pdf", "resume.tex"):  # the connector reads them in this order
        shutil.copy(cv_dir / name, folder / name)
    model, _ = scripted(
        CLASSIFY,
        KOTLIN,
        RuntimeError("OmniRoute down for ownmustafvi92@gmail.com"),
        CLASSIFY,
        DONE,
    )

    report = _ingest(folder, model, store, tmp_path / "data")

    failed, finished = report.documents
    assert failed.status == "incomplete"
    assert "ownmustafvi92@gmail.com" not in failed.reason
    assert "OmniRoute down" in failed.reason
    assert store.get(("default", SOURCES), failed.document_id) is None  # reruns next time
    assert [fact.text for fact in load_facts(store)] == ["Kotlin"]
    assert finished.status == "complete"


def test_empty_text_is_skipped_without_a_model_call(
    scripted: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    blank = tmp_path / "blank.txt"
    blank.write_text("  \n\n ")
    model, script = scripted()

    report = _ingest(blank, model, store, tmp_path / "data")

    assert report.documents[0].status == "skipped"
    assert "no text" in report.documents[0].reason
    assert script.calls == 0


def test_unsupported_files_are_listed(
    scripted: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "notes.xyz").write_text("x")
    model, _ = scripted()

    report = _ingest(folder, model, store, tmp_path / "data")

    assert report.documents == []
    assert report.skipped_files[0].uri.endswith("notes.xyz")
