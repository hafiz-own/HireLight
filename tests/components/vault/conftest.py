"""Fixtures for the Profile vault tests: bitbyte's CV as documents, a store, run contexts."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from langchain.messages import AIMessage
from langchain_core.messages import BaseMessage
from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault.tools import VaultRun
from hirelight.connectors.files import FilesConnector
from hirelight.contracts import SourceDocument
from hirelight.testing import FakeChatModel

CV_DIR = Path(__file__).parents[3] / "fixtures" / "master"


def _read(name: str) -> SourceDocument:
    return FilesConnector().fetch(str(CV_DIR / name)).documents[0]


@pytest.fixture
def cv_tex() -> SourceDocument:
    """bitbyte's CV as LaTeX source (D37)."""
    return _read("resume.tex")


@pytest.fixture
def cv_pdf() -> SourceDocument:
    """The same CV as extracted PDF text: wrapped lines, en dashes."""
    return _read("resume.pdf")


@pytest.fixture
def cv_dir() -> Path:
    """The folder holding both CV files."""
    return CV_DIR


@pytest.fixture
def store() -> InMemoryStore:
    """An empty LangGraph store."""
    return InMemoryStore()


@pytest.fixture
def run_for(store: InMemoryStore) -> Callable[..., VaultRun]:
    """Return a factory for a run context over `store`, already classified as a CV."""

    def make(document: SourceDocument, document_type: str | None = "cv") -> VaultRun:
        return VaultRun.start(document, store=store, document_type=document_type)

    return make


class Script:
    """Scripted model replies; an exception in the list is raised at that call."""

    def __init__(self, *items: object) -> None:
        self.items = list(items)
        self.calls = 0

    def __iter__(self) -> Script:
        return self

    def __next__(self) -> object:
        self.calls += 1
        if not self.items:
            raise RuntimeError("the scripted model was called more often than scripted")
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def scripted() -> Callable[..., tuple[FakeChatModel, Script]]:
    """Return a factory for a fake model that plays the given replies (and raises errors)."""

    def make(*items: object) -> tuple[FakeChatModel, Script]:
        script = Script(*items)
        return FakeChatModel(messages=script), script

    return make


class RecordingModel(FakeChatModel):
    """A scripted model that also keeps the tool schemas it is bound with and every prompt."""

    bound: list[dict[str, Any]] = []
    prompts: list[list[BaseMessage]] = []

    def bind_tools(self, tools: Any, **kwargs: Any) -> RecordingModel:
        """Record the schemas the model would receive, then ignore them."""
        self.bound = [convert_to_openai_tool(tool) for tool in tools]
        return self

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> Any:
        self.prompts.append(messages)
        return super()._generate(messages, *args, **kwargs)


@pytest.fixture
def recording_model() -> Callable[..., RecordingModel]:
    """Return a factory for a model that plays the given replies, then "Done.", and records."""

    def make(*messages: AIMessage) -> RecordingModel:
        return RecordingModel(messages=iter([*messages, AIMessage(content="Done.")]))

    return make
