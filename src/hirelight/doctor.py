"""Environment checks for `hirelight doctor` (FD-7).

Each check returns a `CheckResult`; nothing here needs a model, so `doctor` works even when
the model endpoint is down. Results never contain the API key (FD-4).
"""

import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from dataclasses import dataclass
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import ValidationError

from hirelight.config import (
    AppSettings,
    ConfigError,
    LangSmithSettings,
    LLMSettings,
    StorageSettings,
)
from hirelight.connectors import github
from hirelight.llm import model_name_for

Status = Literal["ok", "warn", "fail"]

_TIMEOUT = 5
_TEX_BINARIES = {"tectonic": "tectonic", "texlive": "pdflatex"}
_TEX_INSTALL = {
    "tectonic": "install Tectonic: https://tectonic-typesetting.github.io/",
    "texlive": "install TeX Live (it provides pdflatex)",
}


@dataclass(frozen=True)
class CheckResult:
    """The outcome of one doctor check."""

    name: str
    status: Status
    detail: str
    fix: str = ""


class _Unreachable(Exception):
    """The server could not be reached at all."""


def _get(url: str, headers: dict[str, str] | None = None) -> tuple[int, bytes]:
    """GET `url` and return (status, body); raises `_Unreachable` when there is no answer."""
    try:
        with urlopen(Request(url, headers=headers or {}), timeout=_TIMEOUT) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, b""
    except (URLError, OSError) as error:
        raise _Unreachable(str(getattr(error, "reason", error))) from error


def check_python(version: tuple[int, ...] = tuple(sys.version_info)) -> CheckResult:
    """Python must be 3.14 or newer."""
    shown = ".".join(map(str, version[:3]))
    if tuple(version[:2]) >= (3, 14):
        return CheckResult("Python", "ok", shown)
    return CheckResult("Python", "fail", f"{shown} is too old", "uv python install 3.14")


def check_uv() -> CheckResult:
    """uv should be on PATH."""
    if path := shutil.which("uv"):
        return CheckResult("uv", "ok", path)
    return CheckResult(
        "uv", "warn", "not on PATH", "https://docs.astral.sh/uv/getting-started/installation/"
    )


def check_env_keys() -> tuple[CheckResult, LLMSettings | None]:
    """`LLM_MODEL` and `LLM_API_KEY` must be set; returns the settings for later checks."""
    try:
        settings = LLMSettings()
    except ValidationError as error:
        problems = [
            f"{'missing' if e['type'] == 'missing' else 'invalid'} {str(e['loc'][0]).upper()}"
            for e in error.errors()
        ]
        fix = "cp .env.example .env and fill in or correct the values"
        return CheckResult(".env keys", "fail", ", ".join(sorted(problems)), fix), None
    vision = model_name_for("vision", settings)
    detail = f"LLM_MODEL and LLM_API_KEY set; vision model: {vision}"
    return CheckResult(".env keys", "ok", detail), settings


def check_omniroute(settings: LLMSettings | None) -> CheckResult:
    """The OmniRoute endpoint must answer `GET /models` with 200."""
    if settings is None:
        return CheckResult("OmniRoute", "fail", "skipped: no API key or model", "fix .env first")
    url = f"{settings.llm_base_url.rstrip('/')}/models"
    headers = {"Authorization": f"Bearer {settings.llm_api_key.get_secret_value()}"}
    fix = "start OmniRoute or fix LLM_BASE_URL"
    try:
        status, _ = _get(url, headers)
    except _Unreachable as error:
        return CheckResult("OmniRoute", "fail", f"unreachable at {url} ({error})", fix)
    if status != 200:
        return CheckResult("OmniRoute", "fail", f"{url} returned HTTP {status}", fix)
    return CheckResult("OmniRoute", "ok", f"{url} answered")


def check_ollama(settings: LLMSettings) -> CheckResult:
    """Ollama should run and have the embeddings model pulled (only `search()` needs it)."""
    provider, _, model = settings.embeddings_model.partition(":")
    if provider != "ollama":
        return CheckResult("Ollama", "ok", f"not using Ollama ({settings.embeddings_model})")
    url = f"{settings.ollama_base_url.rstrip('/')}/api/tags"
    try:
        status, body = _get(url)
    except _Unreachable as error:
        return CheckResult("Ollama", "warn", f"unreachable at {url} ({error})", "ollama serve")
    if status != 200:
        return CheckResult("Ollama", "warn", f"{url} returned HTTP {status}", "ollama serve")
    pulled = {m.get("name") for m in json.loads(body or b"{}").get("models", [])}
    if model in pulled or f"{model}:latest" in pulled:
        return CheckResult("Ollama", "ok", f"{model} available")
    return CheckResult("Ollama", "warn", f"{model} not pulled", f"ollama pull {model}")


def check_tex() -> CheckResult:
    """The TeX engine from `hirelight.toml` should run (only the Tailor needs it)."""
    try:
        engine = AppSettings.load().tex.engine
    except ConfigError as error:
        return CheckResult("TeX engine", "fail", f"hirelight.toml invalid: {error}", "fix the file")
    binary = _TEX_BINARIES[engine]
    if not shutil.which(binary):
        return CheckResult("TeX engine", "warn", f"{binary} not found", _TEX_INSTALL[engine])
    try:
        result = subprocess.run(
            [binary, "--version"], capture_output=True, text=True, timeout=10, check=True
        )
    except (OSError, subprocess.SubprocessError) as error:
        return CheckResult("TeX engine", "warn", f"{binary} failed: {error}", _TEX_INSTALL[engine])
    first_line = (result.stdout.strip().splitlines() or [binary])[0]
    return CheckResult("TeX engine", "ok", first_line)


def check_data_dir() -> CheckResult:
    """The data folder must be creatable and writable."""
    path = StorageSettings().hirelight_data_dir
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path):
            pass
    except OSError as error:
        return CheckResult(
            "Data folder", "fail", f"{path} not writable ({error})", "fix HIRELIGHT_DATA_DIR"
        )
    return CheckResult("Data folder", "ok", f"{path} writable")


def _ollama_check(settings: LLMSettings | None) -> CheckResult:
    """Run the Ollama check even when check 3 failed, as long as the Ollama values are valid."""
    if settings is None:
        try:
            # Fill only the required model fields; Ollama needs none of them.
            settings = LLMSettings(llm_model="-", llm_api_key="-")
        except ValidationError:
            return CheckResult(
                "Ollama", "warn", "skipped: invalid values in .env", "fix .env first"
            )
    return check_ollama(settings)


def check_langsmith() -> CheckResult:
    """LangSmith settings from `.env`; when tracing is on, the key must be accepted."""
    try:
        settings = LangSmithSettings.load()
    except ConfigError as error:
        return CheckResult("LangSmith", "fail", str(error), "fix the LANGSMITH_* values in .env")
    key = settings.api_key
    if not settings.langsmith_tracing:
        return CheckResult(
            "LangSmith", "ok", "off (key set; used by eval --upload)" if key else "off"
        )
    if key is None:
        return CheckResult(
            "LangSmith", "warn", "tracing on but no API key", "set LANGSMITH_API_KEY in .env"
        )
    endpoint = settings.langsmith_endpoint.rstrip("/")
    fix = "check LANGSMITH_ENDPOINT or your network"
    try:
        status, _ = _get(f"{endpoint}/settings", {"x-api-key": key})
    except _Unreachable as error:
        return CheckResult("LangSmith", "warn", f"unreachable at {endpoint} ({error})", fix)
    if status in (401, 403):
        return CheckResult("LangSmith", "fail", "API key rejected", "fix LANGSMITH_API_KEY in .env")
    if status != 200:
        return CheckResult("LangSmith", "warn", f"unreachable at {endpoint} (HTTP {status})", fix)
    return CheckResult("LangSmith", "ok", f"tracing to project {settings.langsmith_project}")


def check_github() -> CheckResult:
    """Where the GitHub token would come from; offline, and never the token itself (D49)."""
    try:
        found = github.resolve_token()
    except ConfigError as error:
        return CheckResult("GitHub", "fail", str(error), "fix GITHUB_TOKEN in .env")
    if found is None:
        return CheckResult("GitHub", "ok", "no token (optional)")
    source = found[1]
    return CheckResult(
        "GitHub", "ok" if source == "env" else "warn", github.TOKEN_SOURCE_LINES[source]
    )


# Confirmed facts with no current vector, over every user (V-007). Read-only SQL, so doctor
# never migrates or writes the database.
UNSEARCHABLE_SQL = """
    SELECT count(*) FROM store
    WHERE prefix LIKE '%.facts'
      AND json_extract(value, '$.status') = 'confirmed'
      AND coalesce(json_extract(value, '$.embedded'), 0) != 1
"""


def check_search_index() -> CheckResult:
    """Confirmed facts should all be searchable; `vault reindex` embeds the rest."""
    path = StorageSettings().db_path
    if not path.exists():
        return CheckResult("Search index", "ok", "no database yet")
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as conn:
            (count,) = conn.execute(UNSEARCHABLE_SQL).fetchone()
    except sqlite3.Error as error:
        return CheckResult("Search index", "warn", f"cannot read {path} ({error})")
    if count:
        noun = "fact" if count == 1 else "facts"
        return CheckResult(
            "Search index",
            "warn",
            f"{count} {noun} not searchable",
            "uv run hirelight vault reindex",
        )
    return CheckResult("Search index", "ok", "every confirmed fact is searchable")


def run_checks() -> list[CheckResult]:
    """Run the ten checks in order."""
    env_result, settings = check_env_keys()
    return [
        check_python(),
        check_uv(),
        env_result,
        check_omniroute(settings),
        _ollama_check(settings),
        check_langsmith(),
        check_tex(),
        check_data_dir(),
        check_search_index(),
        check_github(),
    ]


def format_result(result: CheckResult) -> str:
    """One line: status tag, check name, detail and, for warn or fail, a fix hint."""
    line = f"{f'[{result.status}]':<7}{result.name}: {result.detail}"
    return f"{line} (fix: {result.fix})" if result.fix else line
