"""Shared test fixtures."""

import importlib
import logging
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest
from langchain_core.embeddings import Embeddings
from langgraph.store.sqlite import SqliteStore
from langsmith import run_trees
from langsmith.utils import get_env_var, get_tracer_project

import hirelight.components
import hirelight.components.vault.store as vault_store
from hirelight.approvals import ApprovalStore
from hirelight.config import LLMSettings
from hirelight.connectors import github
from hirelight.contracts import Profile
from hirelight.storage import connect, open_store
from hirelight.testing import github_replay as replay

_MODEL_ENV_VARS = (
    "LLM_BASE_URL",
    "LLM_API_KEY",
    "LLM_MODEL",
    "LLM_MODEL_MAIN",
    "LLM_MODEL_CHEAP",
    "LLM_MODEL_JUDGE",
    "LLM_EVAL_MODEL",
    "LLM_TIMEOUT",
    "LLM_MAX_RETRIES",
    "EMBEDDINGS_MODEL",
    "EMBEDDINGS_DIMS",
    "OLLAMA_BASE_URL",
)


@pytest.fixture
def llm_settings(monkeypatch: pytest.MonkeyPatch) -> Callable[..., LLMSettings]:
    """Return a factory for `LLMSettings` that ignores the developer's shell and `.env`.

    Only `LLM_MODEL` and `LLM_API_KEY` are set; keyword arguments override any field.
    """
    for name in _MODEL_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_MODEL", "base-model")
    monkeypatch.setenv("LLM_API_KEY", "test-secret-key")

    def make(**overrides: object) -> LLMSettings:
        return LLMSettings(_env_file=None, **overrides)

    return make


@pytest.fixture
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run in an empty `tmp_path`: no `.env`, no `hirelight.toml`, no real `data/` or home.

    `HIRELIGHT_CONFIG` points at `tmp_path / "hirelight.toml"` (absent until a test writes it).
    """
    monkeypatch.chdir(tmp_path)
    for name in (*_MODEL_ENV_VARS, "HIRELIGHT_DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HIRELIGHT_CONFIG", str(tmp_path / "hirelight.toml"))
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return tmp_path


_MANIFEST_TEMPLATE = """\
import typer

from hirelight.registry import ComponentManifest

MANIFEST = ComponentManifest(
    name="{name}",
    description="The {name} test component.",
    version="0.1.0",
    cli="{cli}",
)
"""

_CLI_TEMPLATE = """\
import typer

app = typer.Typer()


@app.command()
def hello() -> None:
    typer.echo("hello from {name}")
"""


@pytest.fixture
def make_component(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[..., Path]]:
    """Return a factory that adds a component under `hirelight.components` from a temp folder.

    `make(name)` writes only `<name>/__init__.py` and `<name>/manifest.py`, with the Typer app
    inside the manifest. `separate_cli=True` puts the app in its own `cli.py`; `manifest_src`
    replaces the manifest entirely. The real components are hidden meanwhile. No file under
    `src/` is touched.
    """
    packages = tmp_path / "components"
    packages.mkdir()
    # Only the temp folder: the real components (vault, ...) would change what tests see.
    monkeypatch.setattr(hirelight.components, "__path__", [str(packages)])
    prefixes: list[str] = []

    def make(name: str, *, manifest_src: str | None = None, separate_cli: bool = False) -> Path:
        folder = packages / name
        folder.mkdir()
        (folder / "__init__.py").write_text("")
        cli_module = f"hirelight.components.{name}.{'cli' if separate_cli else 'manifest'}"
        cli_src = _CLI_TEMPLATE.format(name=name)
        if manifest_src is None:
            manifest_src = _MANIFEST_TEMPLATE.format(name=name, cli=f"{cli_module}:app")
            if separate_cli:
                (folder / "cli.py").write_text(cli_src)
            else:
                manifest_src += "\n" + cli_src.removeprefix("import typer\n")
        (folder / "manifest.py").write_text(manifest_src)
        prefixes.append(f"hirelight.components.{name}")
        importlib.invalidate_caches()
        return folder

    yield make
    # Forget the temp modules so the next test can reuse the same component name.
    for module in list(sys.modules):
        if any(module == p or module.startswith(p + ".") for p in prefixes):
            del sys.modules[module]


@pytest.fixture(autouse=True)
def no_langsmith(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep every test away from LangSmith, whatever the developer's shell sets.

    langsmith caches environment reads, so the cache and its global client are reset too.
    """
    for name in [n for n in os.environ if n.startswith(("LANGSMITH_", "LANGCHAIN_"))]:
        monkeypatch.delenv(name)
    get_env_var.cache_clear()
    get_tracer_project.cache_clear()
    run_trees.configure(client=None)
    yield
    get_env_var.cache_clear()
    get_tracer_project.cache_clear()
    run_trees.configure(client=None)


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    """Undo `setup_logging()` (run by every CLI invocation) so tests do not leak handlers."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


class Spy:
    """A stand-in outward action that records every payload it is called with."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, payload: dict) -> str:
        self.calls.append(payload)
        return "sent"


@pytest.fixture
def spy() -> Spy:
    """An outward action that must stay uncalled unless a request was approved."""
    return Spy()


@pytest.fixture
def approval_store() -> ApprovalStore:
    """An `ApprovalStore` over an in-memory database."""
    return ApprovalStore(connect(":memory:"))


GITHUB_FIXTURES = Path(__file__).parent / "fixtures" / "github"


@pytest.fixture
def github_token(monkeypatch: pytest.MonkeyPatch) -> str:
    """A fake token from `.env`: no `.env` is read and the real `gh` is never run."""
    token = "ghp_fake_test_token_never_logged"
    monkeypatch.setattr(github, "resolve_token", lambda: (token, "env"))
    return token


@pytest.fixture
def github_replay(
    github_token: str,
) -> Callable[..., tuple[github.GitHubConnector, httpx.MockTransport]]:
    """Return a factory for a GitHub connector over the saved responses of the 14 repos.

    `make(overrides)` adds or replaces responses (hand-made edge cases); it returns the
    connector and its transport, whose `requests` lists every `(method, url)` sent.
    """

    def make(
        overrides: dict[str, dict] | None = None,
    ) -> tuple[github.GitHubConnector, httpx.MockTransport]:
        transport = replay(GITHUB_FIXTURES, overrides)
        return github.GitHubConnector(transport=transport), transport

    return make


PROFILE_FIXTURE = Path(__file__).parent.parent / "fixtures" / "contracts" / "profile.json"


class KeywordEmbeddings(Embeddings):
    """Offline stand-in for a real embeddings model: one dimension per keyword.

    Texts sharing keywords get similar vectors, which is enough to test ranking. Texts with
    no keyword use a dimension of their own, so they never look similar to a query. Vectors
    are padded to nomic's 768 dimensions, so a store opened with the real size accepts them.
    """

    WORDS = (
        "python",
        "fastapi",
        "langchain",
        "backend",
        "api",
        "c++",
        "game",
        "sql",
        "database",
        "teaching",
    )
    DIMS = 768

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        lowered = text.lower()
        vector = [float(word in lowered) for word in self.WORDS]
        vector.append(0.0 if any(vector) else 1.0)
        return vector + [0.0] * (self.DIMS - len(vector))


@pytest.fixture
def embeddings() -> KeywordEmbeddings:
    """The keyword embedding: offline, deterministic, 768 dimensions."""
    return KeywordEmbeddings()


@pytest.fixture
def profile_path() -> Path:
    """Path of bitbyte's profile fixture."""
    return PROFILE_FIXTURE


@pytest.fixture
def profile() -> Profile:
    """bitbyte's real profile (D32), 57 confirmed facts."""
    return Profile.model_validate_json(PROFILE_FIXTURE.read_text())


@pytest.fixture
def sqlite_store(tmp_path: Path, embeddings: KeywordEmbeddings) -> SqliteStore:
    """A SQLite store in a temporary folder, with semantic search."""
    return open_store(connect(tmp_path / "hirelight.db"), embeddings, dims=KeywordEmbeddings.DIMS)


@pytest.fixture(autouse=True)
def no_ollama(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit tests never reach Ollama, even though it runs here (CLAUDE.md section 10).

    A vault path that opens its own store gets the keyword embedding at nomic's size.
    Live tests keep the real model.
    """
    if request.node.get_closest_marker("live"):
        return
    monkeypatch.setenv("EMBEDDINGS_DIMS", str(KeywordEmbeddings.DIMS))
    monkeypatch.setattr(vault_store, "get_embeddings", lambda settings=None: KeywordEmbeddings())
