"""Tests for settings loading."""

from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError

from hirelight.config import (
    AppSettings,
    ConfigError,
    EmbeddingSettings,
    GitHubSettings,
    LangSmithSettings,
    LLMSettings,
)


def test_reads_values_from_environment(
    llm_settings: Callable[..., LLMSettings], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_MODEL_JUDGE", "judge-model")
    monkeypatch.setenv("LLM_MODEL_VISION", "vision-model")
    monkeypatch.setenv("LLM_TIMEOUT", "15")

    settings = llm_settings()

    assert settings.llm_model == "base-model"
    assert settings.llm_model_judge == "judge-model"
    assert settings.llm_model_vision == "vision-model"
    assert settings.llm_timeout == 15.0
    assert settings.llm_base_url == "http://localhost:20128/v1"
    assert settings.llm_max_retries == 2
    assert settings.embeddings_model == "ollama:nomic-embed-text"


def test_missing_model_raises_validation_error(
    llm_settings: Callable[..., LLMSettings], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LLM_MODEL")

    with pytest.raises(ValidationError, match="llm_model"):
        llm_settings()


def test_api_key_hidden_in_repr(llm_settings: Callable[..., LLMSettings]) -> None:
    settings = llm_settings()
    key = settings.llm_api_key.get_secret_value()

    assert key not in repr(settings)
    assert key not in str(settings)


def test_app_settings_defaults_when_file_missing(tmp_path: Path) -> None:
    settings = AppSettings.load(tmp_path / "missing.toml")

    assert settings.components == {}
    assert settings.tex.engine == "tectonic"
    assert (settings.vault.max_model_calls, settings.vault.max_tool_calls) == (40, 150)


def test_app_settings_reads_toml(tmp_path: Path) -> None:
    path = tmp_path / "hirelight.toml"
    path.write_text('[components.tailor]\nenabled = false\n\n[tex]\nengine = "texlive"\n')

    settings = AppSettings.load(path)

    assert settings.components["tailor"].enabled is False
    assert settings.tex.engine == "texlive"


def test_vault_limits_read_from_toml(tmp_path: Path) -> None:
    path = tmp_path / "hirelight.toml"
    path.write_text("[vault]\nmax_model_calls = 5\nmax_tool_calls = 9\n")

    settings = AppSettings.load(path)

    assert (settings.vault.max_model_calls, settings.vault.max_tool_calls) == (5, 9)


def test_vault_limit_below_one_raises_config_error(tmp_path: Path) -> None:
    path = tmp_path / "hirelight.toml"
    path.write_text("[vault]\nmax_model_calls = 0\n")

    with pytest.raises(ConfigError, match=r"vault\.max_model_calls"):
        AppSettings.load(path)


def test_daily_check_is_off_with_a_100k_cap_by_default(tmp_path: Path) -> None:
    daily = AppSettings.load(tmp_path / "missing.toml").vault.daily

    assert (daily.enabled, daily.max_tokens) == (False, 100_000)


def test_daily_check_read_from_toml(tmp_path: Path) -> None:
    path = tmp_path / "hirelight.toml"
    path.write_text("[vault.daily]\nenabled = true\nmax_tokens = 50000\n")

    daily = AppSettings.load(path).vault.daily

    assert (daily.enabled, daily.max_tokens) == (True, 50_000)


def test_daily_cap_below_one_raises_config_error(tmp_path: Path) -> None:
    path = tmp_path / "hirelight.toml"
    path.write_text("[vault.daily]\nmax_tokens = 0\n")

    with pytest.raises(ConfigError, match=r"vault\.daily\.max_tokens"):
        AppSettings.load(path)


def test_bad_engine_raises_config_error(tmp_path: Path) -> None:
    path = tmp_path / "hirelight.toml"
    path.write_text('[tex]\nengine = "miktex"\n')

    with pytest.raises(ConfigError, match=r"hirelight\.toml.*tex\.engine"):
        AppSettings.load(path)


def test_bad_toml_syntax_raises_config_error(tmp_path: Path) -> None:
    path = tmp_path / "hirelight.toml"
    path.write_text("[tex\n")

    with pytest.raises(ConfigError, match=r"hirelight\.toml"):
        AppSettings.load(path)


def test_hirelight_config_env_picks_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "other.toml"
    path.write_text('[tex]\nengine = "texlive"\n')
    monkeypatch.setenv("HIRELIGHT_CONFIG", str(path))

    assert AppSettings.load().tex.engine == "texlive"


def test_app_settings_ignore_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEX", '{"engine": "texlive"}')

    assert AppSettings.load(tmp_path / "missing.toml").tex.engine == "tectonic"


def test_app_settings_reads_connectors(tmp_path: Path) -> None:
    path = tmp_path / "hirelight.toml"
    path.write_text("[connectors.files]\nenabled = false\n")

    assert AppSettings.load(path).connectors["files"].enabled is False


def test_langsmith_defaults(isolated: Path) -> None:
    settings = LangSmithSettings.load()
    assert settings.langsmith_tracing is False
    assert settings.api_key is None
    assert settings.langsmith_project == "hirelight"
    assert settings.langsmith_endpoint == "https://api.smith.langchain.com"


def test_langsmith_reads_dotenv(isolated: Path) -> None:
    (isolated / ".env").write_text(
        "LANGSMITH_TRACING=true\nLANGSMITH_API_KEY=ls-key\n"
        "LANGSMITH_PROJECT=mine\nLANGSMITH_ENDPOINT=https://eu.example\n"
    )
    settings = LangSmithSettings.load()
    assert settings.langsmith_tracing is True
    assert settings.api_key == "ls-key"
    assert settings.langsmith_project == "mine"
    assert settings.langsmith_endpoint == "https://eu.example"


def test_langsmith_ignores_shell(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {
        "LANGSMITH_TRACING": "true",
        "LANGSMITH_API_KEY": "shell-key",
        "LANGSMITH_PROJECT": "other-tool",
        "LANGSMITH_ENDPOINT": "https://other.example",
    }.items():
        monkeypatch.setenv(name, value)
    assert LangSmithSettings.load() == LangSmithSettings(_env_file=None)


@pytest.mark.parametrize("line", ["LANGSMITH_API_KEY=changeme", "LANGSMITH_API_KEY=  ", ""])
def test_langsmith_placeholder_key(isolated: Path, line: str) -> None:
    (isolated / ".env").write_text(line + "\n")
    assert LangSmithSettings.load().api_key is None


def test_langsmith_invalid_value(isolated: Path) -> None:
    (isolated / ".env").write_text("LANGSMITH_TRACING=maybe\n")
    with pytest.raises(ConfigError, match="langsmith_tracing") as error:
        LangSmithSettings.load()
    assert "\n" not in str(error.value)


def test_github_token_read_from_dotenv_as_secret(isolated: Path) -> None:
    (isolated / ".env").write_text("GITHUB_TOKEN=github_pat_test\n")

    settings = GitHubSettings.load()

    assert settings.token == "github_pat_test"
    assert "github_pat_test" not in repr(settings)


def test_github_token_ignores_shell(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A shell GITHUB_TOKEN belongs to other tools and may be able to write (plan)."""
    monkeypatch.setenv("GITHUB_TOKEN", "shell-token")

    assert GitHubSettings.load().token is None


@pytest.mark.parametrize("line", ["GITHUB_TOKEN=changeme", "GITHUB_TOKEN=  ", ""])
def test_github_placeholder_token_is_unset(isolated: Path, line: str) -> None:
    (isolated / ".env").write_text(line + "\n")

    assert GitHubSettings.load().token is None


def test_embedding_settings_need_no_chat_key(isolated: Path) -> None:
    settings = EmbeddingSettings()

    assert settings.embeddings_model == "ollama:nomic-embed-text"
    assert settings.embeddings_dims == 768
    assert issubclass(LLMSettings, EmbeddingSettings)


def test_hirelight_config_read_from_dotenv(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HIRELIGHT_CONFIG")
    (isolated / "other.toml").write_text('[tex]\nengine = "texlive"\n')
    (isolated / ".env").write_text("HIRELIGHT_CONFIG=other.toml\n")

    assert AppSettings.load().tex.engine == "texlive"


def test_shell_hirelight_config_wins_over_dotenv(isolated: Path) -> None:
    (isolated / "other.toml").write_text('[tex]\nengine = "texlive"\n')
    (isolated / ".env").write_text("HIRELIGHT_CONFIG=other.toml\n")

    assert AppSettings.load().tex.engine == "tectonic"


def test_llm_settings_load_names_missing_keys(isolated: Path) -> None:
    with pytest.raises(ConfigError) as error:
        LLMSettings.load()

    assert str(error.value) == (
        "missing in .env: LLM_API_KEY, LLM_MODEL (copy .env.example to .env)"
    )


def test_llm_settings_load_reports_invalid_value(isolated: Path) -> None:
    (isolated / ".env").write_text("LLM_MODEL=m\nLLM_API_KEY=k\nLLM_TIMEOUT=soon\n")

    with pytest.raises(ConfigError, match=r"^\.env: llm_timeout"):
        LLMSettings.load()
