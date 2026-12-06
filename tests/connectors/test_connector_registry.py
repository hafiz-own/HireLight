"""Tests for connector discovery, toggles and lookup."""

from collections.abc import Callable
from pathlib import Path

import pytest

from hirelight.connectors import (
    ConnectorError,
    discover_connectors,
    enabled_connectors,
    get_connector,
)

_ECHO = """\
from hirelight.connectors.base import Connector, FetchResult


class EchoConnector(Connector):
    name = "{name}"
    description = "Test connector."
    auth_type = "none"
    capabilities = frozenset({{"read_files"}})

    def fetch(self, target: str) -> FetchResult:
        return FetchResult()


CONNECTOR = EchoConnector()
"""


def _names(connectors: list) -> list[str]:
    return [c.name for c in connectors]


def test_discovers_files() -> None:
    assert "files" in _names(discover_connectors())


def test_new_connector_module_appears(make_connector: Callable[[str, str], Path]) -> None:
    make_connector("echo", _ECHO.format(name="echo"))

    assert {"echo", "files"} <= set(_names(discover_connectors()))


_BROKEN = {
    "import_error": "import does_not_exist\n",
    "no_connector": "VALUE = 1\n",
    "wrong_type": "CONNECTOR = object()\n",
    "mismatch": _ECHO.format(name="other"),
}


@pytest.mark.parametrize("name", _BROKEN)
def test_broken_connectors_skipped(
    name: str, make_connector: Callable[[str, str], Path], caplog: pytest.LogCaptureFixture
) -> None:
    make_connector(name, _BROKEN[name])

    names = _names(discover_connectors())

    assert name not in names
    assert "files" in names
    assert f"Skipping connector '{name}'" in caplog.text


def test_disabled_connector(isolated: Path) -> None:
    (isolated / "hirelight.toml").write_text("[connectors.files]\nenabled = false\n")

    assert "files" not in _names(enabled_connectors())
    with pytest.raises(ConnectorError, match="Connector 'files' is disabled in hirelight.toml"):
        get_connector("files")


def test_toggle_without_restart(isolated: Path) -> None:
    config = isolated / "hirelight.toml"
    config.write_text("[connectors.files]\nenabled = false\n")
    disabled = _names(enabled_connectors())
    config.write_text("[connectors.files]\nenabled = true\n")

    assert "files" not in disabled
    assert "files" in _names(enabled_connectors())
    assert get_connector("files").name == "files"


def test_unknown_connector_lists_available(isolated: Path) -> None:
    with pytest.raises(ConnectorError, match=r"Unknown connector 'nope'\. Available: .*files"):
        get_connector("nope")
