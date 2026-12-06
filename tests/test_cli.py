"""Tests for the root `hirelight` command."""

import re
from importlib.metadata import version
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hirelight.cli import app, build_app

runner = CliRunner()


def test_version_prints_package_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.output.strip() == f"hirelight {version('hirelight')}"


def test_help_exits_zero() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "--version" in result.output


FIXTURES = Path(__file__).parents[1] / "fixtures"


def test_connectors_list(isolated: Path) -> None:
    result = runner.invoke(build_app(), ["connectors", "list"])

    assert result.exit_code == 0
    assert re.search(r"^files\s+enabled\s+read_files\s+Local files", result.output, re.MULTILINE)


def test_connectors_list_shows_disabled(isolated: Path) -> None:
    (isolated / "hirelight.toml").write_text("[connectors.files]\nenabled = false\n")

    result = runner.invoke(build_app(), ["connectors", "list"])

    assert re.search(r"^files\s+disabled", result.output, re.MULTILINE)


def test_connectors_fetch_preview(isolated: Path) -> None:
    tex = FIXTURES / "master" / "resume.tex"

    result = runner.invoke(build_app(), ["connectors", "fetch", "files", str(tex)])

    assert result.exit_code == 0
    assert "resume.tex  text/x-tex" in result.output
    assert "  sha256=" in result.output
    assert tex.read_text()[:300] in result.output
    assert tex.read_text()[300:600] not in result.output


def test_connectors_fetch_full(isolated: Path) -> None:
    tex = FIXTURES / "master" / "resume.tex"

    result = runner.invoke(build_app(), ["connectors", "fetch", "files", str(tex), "--full"])

    assert result.exit_code == 0
    assert tex.read_text().strip() in result.output


def test_connectors_fetch_shows_skipped(isolated: Path) -> None:
    (isolated / "archive.zip").write_bytes(b"zip")

    result = runner.invoke(build_app(), ["connectors", "fetch", "files", str(isolated)])

    assert result.exit_code == 0
    assert "skipped:" in result.output
    assert "unsupported file type '.zip'" in result.output


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["files", "absent"], "No such file or folder"),
        (["nope", "x"], "Unknown connector 'nope'"),
        (["files", "x", "--disabled"], "is disabled in hirelight.toml"),
    ],
)
def test_connectors_fetch_errors(isolated: Path, args: list[str], message: str) -> None:
    if "--disabled" in args:
        args = args[:-1]
        (isolated / "hirelight.toml").write_text("[connectors.files]\nenabled = false\n")

    result = runner.invoke(build_app(), ["connectors", "fetch", *args])

    assert result.exit_code == 1
    assert message in result.output
    assert len(result.output.strip().splitlines()) == 1
