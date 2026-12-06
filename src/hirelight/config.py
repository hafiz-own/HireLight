"""Settings.

Secrets and machine-specific values (`LLMSettings`, `StorageSettings`) come from environment
variables and `.env`. LangSmith settings and the GitHub token come from `.env` only (D41,
D49). Product settings (`AppSettings`) come from `hirelight.toml` only.
"""

import tomllib
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, Field, SecretStr, ValidationError
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)


class EmbeddingSettings(BaseSettings):
    """Embedding settings, apart from the chat ones so a store can embed without a chat key."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    embeddings_model: str = "ollama:nomic-embed-text"
    # Vector size of the embeddings model; the store's index needs it (nomic-embed-text: 768).
    embeddings_dims: int = 768
    ollama_base_url: str = "http://localhost:11434"


class LLMSettings(EmbeddingSettings):
    """Chat model and embedding settings. Each field is filled from the env var of the same name."""

    llm_base_url: str = "http://localhost:20128/v1"
    llm_api_key: SecretStr
    llm_model: str
    # Optional per-role model names; unset roles use `llm_model` (vision: the main model).
    llm_model_main: str | None = None
    llm_model_cheap: str | None = None
    llm_model_judge: str | None = None
    llm_model_vision: str | None = None
    # When set, every role uses this one model so eval scores stay comparable.
    llm_eval_model: str | None = None

    @classmethod
    def load(cls) -> Self:
        """Read the shell and `.env`; a missing or invalid value raises a one-line `ConfigError`."""
        try:
            return cls()
        except ValidationError as error:
            missing = sorted(
                str(e["loc"][0]).upper() for e in error.errors() if e["type"] == "missing"
            )
            if missing:
                raise ConfigError(
                    f"missing in .env: {', '.join(missing)} (copy .env.example to .env)"
                ) from error
            raise ConfigError(f".env: {_validation_reason(error)}") from error

    llm_timeout: float = 60.0
    llm_max_retries: int = 2


class StorageSettings(BaseSettings):
    """Where HireLight keeps user data on disk (git-ignored)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    hirelight_data_dir: Path = Path("data")

    @property
    def db_path(self) -> Path:
        """The one SQLite file holding the store, the job tables and agent checkpoints."""
        return self.hirelight_data_dir / "hirelight.db"


class ConfigError(ValueError):
    """Raised when `hirelight.toml` or `.env` cannot be parsed or holds an invalid value."""


def _validation_reason(error: ValidationError) -> str:
    """All of a validation error's problems on one line: `field: message; ...`."""
    return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())


PLACEHOLDER_KEYS = frozenset({"", "changeme"})


class _DotenvOnlySettings(BaseSettings):
    """Settings read from `.env` only: the shell's values belong to other tools (D41)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings, dotenv_settings)

    @classmethod
    def load(cls) -> Self:
        """Read `.env`; an invalid value raises `ConfigError` with a one-line reason."""
        try:
            return cls()
        except ValidationError as error:
            raise ConfigError(f".env: {_validation_reason(error)}") from error


def _secret(value: SecretStr | None) -> str | None:
    """The secret, or `None` when it is missing, blank or the `.env.example` placeholder."""
    if value is None:
        return None
    secret = value.get_secret_value().strip()
    return None if secret in PLACEHOLDER_KEYS else secret


class LangSmithSettings(_DotenvOnlySettings):
    """LangSmith tracing settings, read only from `.env` (D41): the shell's are ignored."""

    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "hirelight"
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    @property
    def api_key(self) -> str | None:
        """The key, or `None` when it is missing, blank or the `.env.example` placeholder."""
        return _secret(self.langsmith_api_key)


class GitHubSettings(_DotenvOnlySettings):
    """The GitHub token, read only from `.env` (D49): a shell token may be able to write."""

    github_token: SecretStr | None = None

    @property
    def token(self) -> str | None:
        """The token, or `None` when it is missing, blank or the `.env.example` placeholder."""
        return _secret(self.github_token)


class ComponentSettings(BaseModel):
    """Settings for one component, from `[components.<name>]`."""

    enabled: bool = True


class ConnectorSettings(BaseModel):
    """Settings for one connector, from `[connectors.<name>]`."""

    enabled: bool = True


class TexSettings(BaseModel):
    """The LaTeX engine used to compile resumes."""

    engine: Literal["tectonic", "texlive"] = "tectonic"


class DailySettings(BaseModel):
    """The optional daily check, from `[vault.daily]` (V-006, D50)."""

    enabled: bool = False
    max_tokens: int = Field(default=100_000, ge=1)


class VaultSettings(BaseModel):
    """Per-run call limits for the Profile vault agent, from `[vault]`."""

    max_model_calls: int = Field(default=40, ge=1)
    max_tool_calls: int = Field(default=150, ge=1)
    daily: DailySettings = DailySettings()


class _ConfigPath(BaseSettings):
    """Where `hirelight.toml` is: `HIRELIGHT_CONFIG` from the shell, else `.env` (D53)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    hirelight_config: Path = Path("hirelight.toml")


class AppSettings(BaseSettings):
    """Product settings from `hirelight.toml` (committed, no secrets)."""

    model_config = SettingsConfigDict(extra="forbid")

    components: dict[str, ComponentSettings] = {}
    connectors: dict[str, ConnectorSettings] = {}
    tex: TexSettings = TexSettings()
    vault: VaultSettings = VaultSettings()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Keyword arguments only: `load` passes the TOML file's values through them, so env
        # vars and `.env` can never change product settings.
        return (init_settings,)

    @classmethod
    def load(cls, path: Path | None = None) -> AppSettings:
        """Read `path`, else `HIRELIGHT_CONFIG` (shell, then `.env`), else `./hirelight.toml`.

        A missing file gives the defaults.

        Raises `ConfigError` with a one-line reason for bad TOML or an invalid value.
        """
        path = path or _ConfigPath().hirelight_config
        try:
            return cls(**TomlConfigSettingsSource(cls, toml_file=path)())
        except tomllib.TOMLDecodeError as error:
            raise ConfigError(f"{path}: {error}") from error
        except ValidationError as error:
            raise ConfigError(f"{path}: {_validation_reason(error)}") from error
