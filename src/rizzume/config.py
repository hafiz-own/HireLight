"""Settings.

Secrets and machine-specific values (`LLMSettings`, `StorageSettings`) come from environment
variables and `.env`. Product settings (`AppSettings`) come from `rizzume.toml` only.
"""

import os
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, SecretStr, ValidationError
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)


class LLMSettings(BaseSettings):
    """Chat model and embedding settings. Each field is filled from the env var of the same name."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_base_url: str = "http://localhost:20128/v1"
    llm_api_key: SecretStr
    llm_model: str
    # Optional per-role model names; unset roles use `llm_model`.
    llm_model_main: str | None = None
    llm_model_cheap: str | None = None
    llm_model_judge: str | None = None
    # When set, every role uses this one model so eval scores stay comparable.
    llm_eval_model: str | None = None
    llm_timeout: float = 60.0
    llm_max_retries: int = 2
    embeddings_model: str = "ollama:nomic-embed-text"
    # Vector size of the embeddings model; the store's index needs it (nomic-embed-text: 768).
    embeddings_dims: int = 768
    ollama_base_url: str = "http://localhost:11434"


class StorageSettings(BaseSettings):
    """Where Rizzume keeps user data on disk (git-ignored)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    rizzume_data_dir: Path = Path("data")

    @property
    def db_path(self) -> Path:
        """The one SQLite file holding the store, the job tables and agent checkpoints."""
        return self.rizzume_data_dir / "rizzume.db"


class ConfigError(ValueError):
    """Raised when `rizzume.toml` cannot be parsed or holds an invalid value."""


class ComponentSettings(BaseModel):
    """Settings for one component, from `[components.<name>]`."""

    enabled: bool = True


class ConnectorSettings(BaseModel):
    """Settings for one connector, from `[connectors.<name>]`."""

    enabled: bool = True


class TexSettings(BaseModel):
    """The LaTeX engine used to compile resumes."""

    engine: Literal["tectonic", "texlive"] = "tectonic"


class AppSettings(BaseSettings):
    """Product settings from `rizzume.toml` (committed, no secrets)."""

    model_config = SettingsConfigDict(extra="forbid")

    components: dict[str, ComponentSettings] = {}
    connectors: dict[str, ConnectorSettings] = {}
    tex: TexSettings = TexSettings()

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
        """Read `path`, else `$RIZZUME_CONFIG`, else `./rizzume.toml`; missing file: defaults.

        Raises `ConfigError` with a one-line reason for bad TOML or an invalid value.
        """
        path = path or Path(os.environ.get("RIZZUME_CONFIG", "rizzume.toml"))
        try:
            return cls(**TomlConfigSettingsSource(cls, toml_file=path)())
        except tomllib.TOMLDecodeError as error:
            raise ConfigError(f"{path}: {error}") from error
        except ValidationError as error:
            reasons = "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()
            )
            raise ConfigError(f"{path}: {reasons}") from error
