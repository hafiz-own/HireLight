"""Settings, read from environment variables and `.env`.

F-002 adds the model settings, F-004 the storage settings; F-005 adds `rizzume.toml`
and the remaining settings.
"""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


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
