"""Tests for the root `rizzume` command."""

from importlib.metadata import version

from typer.testing import CliRunner

from rizzume.cli import app

runner = CliRunner()


def test_version_prints_package_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.output.strip() == f"rizzume {version('rizzume')}"


def test_help_exits_zero() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "--version" in result.output
