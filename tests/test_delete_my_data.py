"""Tests for `hirelight delete-my-data`."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from hirelight.cli import build_app
from hirelight.privacy import unsafe_reason

runner = CliRunner()


@pytest.fixture
def data_dir(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A data folder with a file, a subfolder and a sibling file that must survive."""
    path = isolated / "data"
    (path / "outputs").mkdir(parents=True)
    (path / "hirelight.db").write_text("db")
    (path / "outputs" / "cv.tex").write_text("cv")
    (isolated / "sibling.txt").write_text("keep me")
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(path))
    return path


def test_yes_empties_folder_keeps_it(data_dir: Path) -> None:
    result = runner.invoke(build_app(), ["delete-my-data", "--yes"])

    assert result.exit_code == 0
    assert data_dir.is_dir()
    assert list(data_dir.iterdir()) == []


def test_typed_phrase_deletes(data_dir: Path) -> None:
    result = runner.invoke(build_app(), ["delete-my-data"], input="delete my data\n")

    assert result.exit_code == 0
    assert list(data_dir.iterdir()) == []


def test_wrong_phrase_deletes_nothing(data_dir: Path) -> None:
    result = runner.invoke(build_app(), ["delete-my-data"], input="yes\n")

    assert result.exit_code == 1
    assert "Nothing was deleted" in result.output
    assert (data_dir / "hirelight.db").exists()


def test_missing_folder_nothing_to_delete(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(isolated / "absent"))

    result = runner.invoke(build_app(), ["delete-my-data"])

    assert result.exit_code == 0
    assert "Nothing to delete" in result.output


def test_sibling_file_survives(data_dir: Path) -> None:
    runner.invoke(build_app(), ["delete-my-data", "--yes"])

    assert (data_dir.parent / "sibling.txt").read_text() == "keep me"


def test_symlink_target_untouched(data_dir: Path) -> None:
    outside = data_dir.parent / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep")
    (data_dir / "link_dir").symlink_to(outside)
    (data_dir / "link_file").symlink_to(outside / "keep.txt")

    result = runner.invoke(build_app(), ["delete-my-data", "--yes"])

    assert result.exit_code == 0
    assert list(data_dir.iterdir()) == []
    assert (outside / "keep.txt").read_text() == "keep"


@pytest.mark.parametrize("target", ["home", "cwd", "project"])
def test_refuses_unsafe_folders(
    target: str, isolated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = {"home": isolated / "home", "cwd": Path("."), "project": isolated / "proj"}[target]
    if target == "project":
        folder.mkdir()
        (folder / "pyproject.toml").write_text("")
    keep = folder / "keep.txt"
    keep.write_text("keep")
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(folder))

    result = runner.invoke(build_app(), ["delete-my-data", "--yes"])

    assert result.exit_code == 1
    assert "Refusing" in result.output
    assert keep.exists()


def test_root_is_unsafe() -> None:
    # Checked on the guard alone: deletion is never run against the real root.
    assert unsafe_reason(Path("/")) == "it is the filesystem root"


def test_mentions_langsmith(data_dir: Path) -> None:
    result = runner.invoke(build_app(), ["delete-my-data", "--yes"])

    assert "LangSmith traces are not deleted" in result.output


def test_works_with_broken_config(data_dir: Path) -> None:
    (data_dir.parent / "hirelight.toml").write_text("[tex\n")

    result = runner.invoke(build_app(), ["delete-my-data", "--yes"])

    assert result.exit_code == 0
    assert list(data_dir.iterdir()) == []
