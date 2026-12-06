"""Tests for `hirelight doctor`, with HTTP, PATH lookups and subprocesses faked."""

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from urllib.error import URLError

import pytest
from typer.testing import CliRunner

from hirelight import doctor
from hirelight.cli import build_app
from hirelight.connectors import github
from hirelight.contracts import Evidence, Fact
from hirelight.storage import connect, open_store, put_fact

runner = CliRunner()
API_KEY = "sk-very-distinctive-test-key-123"
TAGS = {"models": [{"name": "nomic-embed-text:latest"}]}


class FakeResponse:
    """Just enough of `http.client.HTTPResponse` for `doctor._get`."""

    def __init__(self, status: int, body: bytes) -> None:
        self.status, self._body = status, body

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body


@pytest.fixture
def services(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """A healthy machine; tests change entries to break one service.

    Keys: `omniroute` and `ollama` (a body dict, an HTTP status int, or `None` for
    unreachable), `binaries` (names found on PATH) and `gh_token` (what `gh auth token`
    prints, or `None`; the real `gh` is never run).
    """
    monkeypatch.setenv("LLM_MODEL", "base-model")
    monkeypatch.setenv("LLM_API_KEY", API_KEY)
    state: dict[str, object] = {
        "omniroute": {"data": []},
        "ollama": TAGS,
        "binaries": {"uv", "tectonic", "pdflatex"},
        "langsmith": None,
        "langsmith_requests": [],
        "gh_token": None,
    }

    def fake_urlopen(request, timeout: float) -> FakeResponse:
        if request.full_url.endswith("/settings"):
            state["langsmith_requests"].append(request.full_url)
            answer = state["langsmith"]
        else:
            answer = state["ollama" if request.full_url.endswith("/api/tags") else "omniroute"]
        if answer is None:
            raise URLError("connection refused")
        if isinstance(answer, int):
            return FakeResponse(answer, b"")
        return FakeResponse(200, json.dumps(answer).encode())

    def fake_which(name: str) -> str | None:
        return f"/usr/bin/{name}" if name in state["binaries"] else None

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, stdout=f"{args[0]} 1.0\n", stderr="")

    monkeypatch.setattr(doctor, "urlopen", fake_urlopen)
    monkeypatch.setattr(doctor.shutil, "which", fake_which)
    monkeypatch.setattr(doctor.subprocess, "run", fake_run)
    monkeypatch.setattr(github, "_gh_token", lambda: state["gh_token"])
    return state


def _run() -> tuple[int, list[str]]:
    result = runner.invoke(build_app(), ["doctor"])
    return result.exit_code, result.output.strip().splitlines()


def _line(lines: list[str], name: str) -> str:
    return next(line for line in lines if f" {name}:" in line)


def test_all_checks_ok(services: dict[str, object]) -> None:
    code, lines = _run()

    assert code == 0
    assert len(lines) == 10
    names = [
        "Python",
        "uv",
        ".env keys",
        "OmniRoute",
        "Ollama",
        "LangSmith",
        "TeX engine",
        "Data folder",
        "Search index",
        "GitHub",
    ]
    assert [line.split("]", 1)[1].split(":")[0].strip() for line in lines] == names
    assert all(line.startswith("[ok]") for line in lines)
    assert "vision model: base-model" in _line(lines, ".env keys")


def test_omniroute_unreachable_fails(services: dict[str, object]) -> None:
    services["omniroute"] = None

    code, lines = _run()

    assert code == 1
    assert _line(lines, "OmniRoute").startswith("[fail]")
    assert "fix:" in _line(lines, "OmniRoute")


def test_omniroute_http_error_fails(services: dict[str, object]) -> None:
    services["omniroute"] = 401

    code, lines = _run()

    assert code == 1
    assert "HTTP 401" in _line(lines, "OmniRoute")


def test_ollama_down_warns(services: dict[str, object]) -> None:
    services["ollama"] = None

    code, lines = _run()

    assert code == 0
    assert _line(lines, "Ollama").startswith("[warn]")


def test_ollama_model_missing_warns(services: dict[str, object]) -> None:
    services["ollama"] = {"models": [{"name": "llama3:latest"}]}

    code, lines = _run()

    assert code == 0
    assert "ollama pull nomic-embed-text" in _line(lines, "Ollama")


@pytest.mark.parametrize("name", ["nomic-embed-text", "nomic-embed-text:latest"])
def test_ollama_accepts_latest_tag(name: str, services: dict[str, object]) -> None:
    services["ollama"] = {"models": [{"name": name}]}

    _, lines = _run()

    assert _line(lines, "Ollama").startswith("[ok]")


def test_tex_missing_warns(services: dict[str, object]) -> None:
    services["binaries"] = {"uv"}

    code, lines = _run()

    assert code == 0
    assert _line(lines, "TeX engine").startswith("[warn]")
    assert "tectonic not found" in _line(lines, "TeX engine")


def test_texlive_checks_pdflatex(isolated: Path, services: dict[str, object]) -> None:
    (isolated / "hirelight.toml").write_text('[tex]\nengine = "texlive"\n')
    services["binaries"] = {"uv", "tectonic"}

    _, lines = _run()

    assert "pdflatex not found" in _line(lines, "TeX engine")


def test_missing_env_keys(services: dict[str, object], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_MODEL")
    monkeypatch.delenv("LLM_API_KEY")

    code, lines = _run()

    assert code == 1
    env_line = _line(lines, ".env keys")
    assert env_line.startswith("[fail]")
    assert "LLM_API_KEY" in env_line and "LLM_MODEL" in env_line
    assert "skipped" in _line(lines, "OmniRoute")


def test_data_dir_not_writable_fails(
    isolated: Path, services: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = isolated / "a_file"
    blocker.write_text("")
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(blocker / "data"))

    code, lines = _run()

    assert code == 1
    assert _line(lines, "Data folder").startswith("[fail]")


def test_python_too_old_fails() -> None:
    assert doctor.check_python((3, 13, 1)).status == "fail"
    assert doctor.check_python((3, 14, 0)).status == "ok"


@pytest.mark.parametrize("break_it", [lambda s: None, lambda s: s.update(omniroute=None)])
def test_api_key_never_printed(
    break_it: Callable[[dict[str, object]], None], services: dict[str, object]
) -> None:
    break_it(services)

    result = runner.invoke(build_app(), ["doctor"])

    assert API_KEY not in result.output


def test_invalid_toml_reported_not_blocking(isolated: Path, services: dict[str, object]) -> None:
    (isolated / "hirelight.toml").write_text('[tex]\nengine = "miktex"\n')

    code, lines = _run()

    assert code == 1
    assert len(lines) == 10
    assert _line(lines, "TeX engine").startswith("[fail]")
    assert "hirelight.toml invalid" in _line(lines, "TeX engine")


def test_invalid_env_value_reported(
    services: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_TIMEOUT", "abc")

    code, lines = _run()

    assert code == 1
    assert len(lines) == 10
    assert "invalid LLM_TIMEOUT" in _line(lines, ".env keys")
    assert _line(lines, "Ollama").startswith("[warn]")


LANGSMITH_KEY = "lsv2-distinctive-langsmith-key"


@pytest.mark.parametrize(
    ("dotenv", "answer", "status", "detail", "contacted"),
    [
        ("", None, "ok", "off", False),
        (f"LANGSMITH_API_KEY={LANGSMITH_KEY}", None, "ok", "key set; used by eval --upload", False),
        ("LANGSMITH_TRACING=true\nLANGSMITH_API_KEY=changeme", None, "warn", "no API key", False),
        (
            f"LANGSMITH_TRACING=true\nLANGSMITH_API_KEY={LANGSMITH_KEY}",
            {},
            "ok",
            "project hirelight",
            True,
        ),
        (
            f"LANGSMITH_TRACING=true\nLANGSMITH_API_KEY={LANGSMITH_KEY}",
            401,
            "fail",
            "rejected",
            True,
        ),
        (
            f"LANGSMITH_TRACING=true\nLANGSMITH_API_KEY={LANGSMITH_KEY}",
            None,
            "warn",
            "unreachable",
            True,
        ),
        ("LANGSMITH_TRACING=maybe", None, "fail", "langsmith_tracing", False),
    ],
    ids=["off", "off-with-key", "no-key", "ok", "rejected", "unreachable", "invalid"],
)
def test_langsmith_rows(
    isolated: Path,
    services: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    dotenv: str,
    answer: object,
    status: str,
    detail: str,
    contacted: bool,
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")  # the shell's setting never counts
    (isolated / ".env").write_text(dotenv + "\n")
    services["langsmith"] = answer

    result = runner.invoke(build_app(), ["doctor"])
    line = _line(result.output.splitlines(), "LangSmith")

    assert line.startswith(f"[{status}]")
    assert detail in line
    assert LANGSMITH_KEY not in result.output
    assert bool(services["langsmith_requests"]) is contacted


GITHUB_TOKEN = "github_pat_distinctive_test_token"


@pytest.mark.parametrize(
    ("dotenv", "gh_token", "status", "detail"),
    [
        (f"GITHUB_TOKEN={GITHUB_TOKEN}", GITHUB_TOKEN + "_gh", "ok", "token from .env"),
        ("", GITHUB_TOKEN, "warn", "gh login (can write to your repos"),
        ("GITHUB_TOKEN=changeme", None, "ok", "no token (optional)"),
    ],
    ids=["dotenv", "gh", "none"],
)
def test_github_rows(
    isolated: Path,
    services: dict[str, object],
    dotenv: str,
    gh_token: str | None,
    status: str,
    detail: str,
) -> None:
    (isolated / ".env").write_text(dotenv + "\n")
    services["gh_token"] = gh_token

    result = runner.invoke(build_app(), ["doctor"])
    line = _line(result.output.splitlines(), "GitHub")

    assert line.startswith(f"[{status}]")
    assert detail in line
    assert GITHUB_TOKEN not in result.output


# --- V-007: the search index ---


@pytest.fixture
def data_dir(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(isolated / "data"))
    return isolated / "data"


def _facts(store: object, *statuses: str) -> None:
    evidence = [Evidence(source_type="cv", source_ref="cv.tex", quote="x")]
    for n, status in enumerate(statuses):
        put_fact(
            store,
            Fact(id=f"fact_{n}", kind="skill", text=f"S{n}", evidence=evidence, status=status),
        )


def test_search_index_ok_without_a_database(data_dir: Path) -> None:
    result = doctor.check_search_index()

    assert (result.status, result.detail) == ("ok", "no database yet")
    assert not (data_dir / "hirelight.db").exists()  # doctor creates nothing


def test_search_index_warns_with_the_count(data_dir: Path) -> None:
    _facts(open_store(connect(data_dir / "hirelight.db")), "confirmed", "confirmed", "proposed")

    result = doctor.check_search_index()

    assert result.status == "warn"
    assert result.detail == "2 facts not searchable"
    assert result.fix == "uv run hirelight vault reindex"


def test_search_index_ok_when_every_fact_is_embedded(data_dir: Path, embeddings) -> None:
    _facts(open_store(connect(data_dir / "hirelight.db"), embeddings, dims=768), "confirmed")

    assert doctor.check_search_index().status == "ok"
