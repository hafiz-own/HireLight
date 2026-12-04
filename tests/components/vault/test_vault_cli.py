"""`rizzume vault ingest`, `show` and the registered component."""

from collections.abc import Callable
from pathlib import Path

import pytest
from langchain.messages import AIMessage
from typer.testing import CliRunner

from rizzume.cli import build_app
from rizzume.components.vault import api
from rizzume.testing import tool_call

runner = CliRunner()

SCRIPT = [
    tool_call("classify_document", {"document_type": "cv", "reason": "a resume"}, "c1"),
    tool_call(
        "propose_fact",
        {"kind": "project", "text": "Space Invaders project", "quote": "Space Invaders"},
        "c2",
    ),
    AIMessage(content="Done."),
]


@pytest.fixture
def use_model(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Make `ingest` use a scripted model, with data in a temporary folder."""
    monkeypatch.setenv("RIZZUME_DATA_DIR", str(isolated / "data"))

    def install(model) -> None:
        monkeypatch.setattr(api, "get_chat_model", lambda role: model)

    return install


def _bullet_reply(project_id: str) -> list[AIMessage]:
    """A second run that hangs a bullet under the project proposed by `SCRIPT`."""
    quote = "Built a 2D arcade-style shooter in C++"
    return [
        tool_call("classify_document", {"document_type": "cv", "reason": "a resume"}, "d1"),
        tool_call(
            "propose_fact",
            {"kind": "project", "text": quote, "quote": quote, "part_of": project_id},
            "d2",
        ),
        AIMessage(content="Done."),
    ]


def test_help_lists_vault_commands(isolated: Path) -> None:
    result = runner.invoke(build_app(), ["vault", "--help"])

    assert result.exit_code == 0
    for command in ("ingest", "show", "eval"):
        assert command in result.output


def test_ingest_prints_the_report(use_model: Callable, scripted: Callable, cv_dir: Path) -> None:
    model, _ = scripted(*SCRIPT)
    use_model(model)

    result = runner.invoke(build_app(), ["vault", "ingest", str(cv_dir / "resume.tex")])

    assert result.exit_code == 0, result.output
    assert "resume.tex  cv  complete  proposed 1" in result.output
    assert "calls 3/2  tokens 0/0" in result.output  # the fake model reports no usage
    assert "tokens:" in result.output


def test_incomplete_run_exits_1(use_model: Callable, scripted: Callable, cv_dir: Path) -> None:
    model, _ = scripted(RuntimeError("endpoint down"))
    use_model(model)

    result = runner.invoke(build_app(), ["vault", "ingest", str(cv_dir / "resume.tex")])

    assert result.exit_code == 1
    assert "incomplete" in result.output and "endpoint down" in result.output


def test_missing_path_exits_1_with_one_line(use_model: Callable, scripted: Callable) -> None:
    use_model(scripted()[0])

    result = runner.invoke(build_app(), ["vault", "ingest", "no/such/file.tex"])

    assert result.exit_code == 1


def test_show_indents_bullets_and_shows_the_contact(
    use_model: Callable, scripted: Callable, cv_dir: Path, isolated: Path
) -> None:
    model, _ = scripted(
        *SCRIPT[:2],
        tool_call("propose_contact", {"name": "Hafiz Own", "quote": "Hafiz Own"}, "c3"),
        SCRIPT[2],
    )
    use_model(model)
    runner.invoke(build_app(), ["vault", "ingest", str(cv_dir / "resume.tex")])
    project_id = runner.invoke(build_app(), ["vault", "show"]).output.split(" | ")[0]
    model, _ = scripted(*_bullet_reply(project_id))
    use_model(model)
    runner.invoke(build_app(), ["vault", "ingest", "--force", str(cv_dir / "resume.tex")])

    result = runner.invoke(build_app(), ["vault", "show", "--status", "proposed"])

    lines = result.output.splitlines()
    assert lines[0] == f"{project_id} | project | proposed | Space Invaders project"
    assert lines[1].startswith("    fact_") and "arcade-style shooter" in lines[1]
    assert '"name":"Hafiz Own"' in result.output


def test_show_with_an_empty_vault(isolated: Path, use_model: Callable) -> None:
    result = runner.invoke(build_app(), ["vault", "show"])

    assert result.exit_code == 0
    assert "No facts." in result.output and "contact: none" in result.output
