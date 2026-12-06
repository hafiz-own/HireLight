"""Connector plugins: each module here that defines `CONNECTOR` is one connector.

Components get a connector with `get_connector(name)` and call `fetch(target)`.
"""

from hirelight.connectors.base import Connector, ConnectorError, FetchResult, SkippedItem
from hirelight.connectors.registry import discover_connectors, enabled_connectors, get_connector

__all__ = [
    "Connector",
    "ConnectorError",
    "FetchResult",
    "SkippedItem",
    "discover_connectors",
    "enabled_connectors",
    "get_connector",
]
