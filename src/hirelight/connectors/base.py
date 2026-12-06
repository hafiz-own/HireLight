"""The connector interface every connector plugin implements (main PRD section 8).

F-006 covers the read side only. Outward actions (send, push, submit) arrive with
`ApprovalRequest` (F-007) and the first connector that sends something.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar, Literal

from hirelight.contracts import SourceDocument

AuthType = Literal["none", "file", "token", "oauth", "mcp"]
Capability = Literal[
    "read_files", "read_repos", "write_repo", "send_email", "read_email", "read_drive"
]


class ConnectorError(Exception):
    """A connector cannot run: unknown, disabled, or its target cannot be read at all."""


@dataclass(frozen=True)
class SkippedItem:
    """One item a connector did not turn into a document, and why."""

    uri: str
    reason: str


@dataclass
class FetchResult:
    """The documents a fetch produced, plus the items it skipped."""

    documents: list[SourceDocument] = field(default_factory=list)
    skipped: list[SkippedItem] = field(default_factory=list)


class Connector(ABC):
    """A source of `SourceDocument`s. Subclasses set the class attributes and `fetch`."""

    name: ClassVar[str]
    description: ClassVar[str]
    auth_type: ClassVar[AuthType]
    scopes: ClassVar[tuple[str, ...]] = ()
    capabilities: ClassVar[frozenset[Capability]]

    @abstractmethod
    def fetch(self, target: str) -> FetchResult:
        """Read `target` into documents.

        One item that fails becomes a `SkippedItem`; a target that cannot be read at all
        raises `ConnectorError`.
        """
