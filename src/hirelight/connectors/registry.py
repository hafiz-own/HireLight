"""Finds connector modules in `hirelight.connectors` and says which are enabled."""

import importlib
import logging
import pkgutil

import hirelight.connectors
from hirelight.config import AppSettings, ConnectorSettings
from hirelight.connectors.base import Connector, ConnectorError

logger = logging.getLogger(__name__)

# Modules in the package that are framework code, not connectors.
_NOT_CONNECTORS = frozenset({"base", "registry"})


def _load(module_name: str) -> Connector:
    """Import one connector module and check its `CONNECTOR`; raises `ValueError` if wrong."""
    module = importlib.import_module(f"hirelight.connectors.{module_name}")
    connector = getattr(module, "CONNECTOR", None)
    if not isinstance(connector, Connector):
        raise ValueError("module has no CONNECTOR of type Connector")
    if connector.name != module_name:
        raise ValueError(f"CONNECTOR.name '{connector.name}' does not match the module name")
    return connector


def discover_connectors() -> list[Connector]:
    """Return every valid connector, sorted by name; a broken one is skipped with a warning."""
    connectors = []
    for module in pkgutil.iter_modules(hirelight.connectors.__path__):
        if module.ispkg or module.name in _NOT_CONNECTORS:
            continue
        try:
            connectors.append(_load(module.name))
        except Exception as error:  # connector code is arbitrary; never let it crash us
            logger.warning("Skipping connector '%s': %s", module.name, error)
    return sorted(connectors, key=lambda c: c.name)


def _is_enabled(connector: Connector, settings: AppSettings) -> bool:
    return settings.connectors.get(connector.name, ConnectorSettings()).enabled


def enabled_connectors(settings: AppSettings | None = None) -> list[Connector]:
    """Return the enabled connectors; `hirelight.toml` is re-read on every call without settings."""
    settings = settings or AppSettings.load()
    return [c for c in discover_connectors() if _is_enabled(c, settings)]


def get_connector(name: str, settings: AppSettings | None = None) -> Connector:
    """Return the connector called `name`; raises `ConnectorError` if unknown or disabled."""
    settings = settings or AppSettings.load()
    connectors = {c.name: c for c in discover_connectors()}
    if name not in connectors:
        available = ", ".join(connectors) or "none"
        raise ConnectorError(f"Unknown connector '{name}'. Available: {available}")
    if not _is_enabled(connectors[name], settings):
        raise ConnectorError(f"Connector '{name}' is disabled in hirelight.toml")
    return connectors[name]
