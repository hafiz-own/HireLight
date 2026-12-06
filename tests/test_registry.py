"""Tests for the component registry and the component commands in the root CLI."""

import re
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

import hirelight.components
from hirelight.cli import build_app
from hirelight.registry import EntryPointError, discover, enabled_components, load_entry

runner = CliRunner()


def _commands(help_text: str) -> list[str]:
    """Command names listed in the help output's Commands panel."""
    panel = help_text.split("Commands")[-1]
    return re.findall(r"^│ ([a-z][a-z0-9_-]*) ", panel, flags=re.MULTILINE)


def _disable(isolated: Path, name: str) -> None:
    (isolated / "hirelight.toml").write_text(f"[components.{name}]\nenabled = false\n")


def test_dummy_component_appears_in_cli(
    isolated: Path, make_component: Callable[..., Path]
) -> None:
    # Foundation done-criterion: only a folder (`__init__.py`) and `manifest.py`.
    folder = make_component("dummy")
    assert sorted(p.name for p in folder.iterdir()) == ["__init__.py", "manifest.py"]
    app = build_app()

    help_result = runner.invoke(app, ["--help"])
    run_result = runner.invoke(app, ["dummy", "hello"])

    assert help_result.exit_code == 0
    assert "dummy" in _commands(help_result.output)
    assert "The dummy test component." in help_result.output
    assert run_result.exit_code == 0
    assert run_result.output.strip() == "hello from dummy"


def test_disabled_component_hidden_and_explained(
    isolated: Path, make_component: Callable[..., Path]
) -> None:
    make_component("dummy")
    _disable(isolated, "dummy")
    app = build_app()

    help_result = runner.invoke(app, ["--help"])
    run_result = runner.invoke(app, ["dummy", "hello"])

    assert [m.name for m in enabled_components()] == []
    assert "dummy" not in _commands(help_result.output)
    assert run_result.exit_code == 2
    assert "Component 'dummy' is disabled in hirelight.toml" in run_result.output


def test_toggle_seen_without_restart(isolated: Path, make_component: Callable[..., Path]) -> None:
    make_component("dummy")
    app = build_app()

    before = [m.name for m in enabled_components()]
    help_before = runner.invoke(app, ["--help"]).output
    _disable(isolated, "dummy")
    after = [m.name for m in enabled_components()]
    help_after = runner.invoke(app, ["--help"]).output

    assert before == ["dummy"]
    assert after == []
    assert "dummy" in _commands(help_before)
    assert "dummy" not in _commands(help_after)


def test_component_cli_loaded_lazily(isolated: Path, make_component: Callable[..., Path]) -> None:
    make_component("dummy", separate_cli=True)
    app = build_app()

    runner.invoke(app, ["--help"])
    loaded_after_help = "hirelight.components.dummy.cli" in sys.modules
    result = runner.invoke(app, ["dummy", "hello"])

    assert not loaded_after_help
    assert result.exit_code == 0
    assert "hirelight.components.dummy.cli" in sys.modules


_BROKEN_MANIFESTS = {
    "import_error": "import does_not_exist\n",
    "no_manifest": "VALUE = 1\n",
    "wrong_type": "MANIFEST = {'name': 'wrong_type'}\n",
    "mismatch": (
        "from hirelight.registry import ComponentManifest\n"
        "MANIFEST = ComponentManifest(name='other', description='x', version='1', cli='a:b')\n"
    ),
    "doctor": (
        "from hirelight.registry import ComponentManifest\n"
        "MANIFEST = ComponentManifest(name='doctor', description='x', version='1', cli='a:b')\n"
    ),
    "approvals": (
        "from hirelight.registry import ComponentManifest\n"
        "MANIFEST = ComponentManifest(name='approvals', description='x', version='1', "
        "cli='a:b')\n"
    ),
    "connectors": (
        "from hirelight.registry import ComponentManifest\n"
        "MANIFEST = ComponentManifest(name='connectors', description='x', version='1', "
        "cli='a:b')\n"
    ),
}


@pytest.mark.parametrize("name", _BROKEN_MANIFESTS)
def test_broken_manifests_are_skipped(
    name: str,
    isolated: Path,
    make_component: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
) -> None:
    make_component("good")
    make_component(name, manifest_src=_BROKEN_MANIFESTS[name])

    names = [m.name for m in discover()]
    help_result = runner.invoke(build_app(), ["--help"])

    assert names == ["good"]
    assert f"Skipping component '{name}'" in caplog.text
    assert help_result.exit_code == 0
    assert "good" in _commands(help_result.output)


def test_load_entry_returns_attribute() -> None:
    assert load_entry("hirelight.registry:load_entry") is load_entry


@pytest.mark.parametrize(
    "path",
    ["hirelight.registry", "hirelight.registry:", ":x", "no_such_module:x", "hirelight:nope"],
)
def test_load_entry_rejects_bad_paths(path: str) -> None:
    with pytest.raises(EntryPointError, match="cannot load"):
        load_entry(path)


def test_broken_component_cli_reports_error(
    isolated: Path, make_component: Callable[..., Path]
) -> None:
    manifest = (
        "from hirelight.registry import ComponentManifest\n"
        "MANIFEST = ComponentManifest(\n"
        "    name='dummy', description='x', version='1', cli='hirelight.components.dummy.cli:app'\n"
        ")\n"
    )
    make_component("dummy", manifest_src=manifest)

    result = runner.invoke(build_app(), ["dummy", "hello"])

    assert result.exit_code == 1
    assert "Component 'dummy'" in result.output
    assert "hirelight.components.dummy.cli:app" in result.output


def test_no_components_lists_only_builtins(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hirelight.components, "__path__", [])

    result = runner.invoke(build_app(), ["--help"])

    assert result.exit_code == 0
    assert sorted(_commands(result.output)) == [
        "approvals",
        "connectors",
        "delete-my-data",
        "doctor",
    ]


def test_invalid_config_is_one_line_error(isolated: Path) -> None:
    (isolated / "hirelight.toml").write_text('[tex]\nengine = "miktex"\n')

    result = runner.invoke(build_app(), ["--help"])

    assert result.exit_code == 1
    assert "Invalid config:" in result.output
    assert "hirelight.toml" in result.output
    assert "Traceback" not in result.output
