"""The only place chat models and embeddings are created (CLAUDE.md section 6).

Components ask for a model by role (`main`, `cheap`, `judge`, `vision`) and never see URLs,
keys or model names. All chat models go through OmniRoute's OpenAI-compatible endpoint.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Literal, get_args

from langchain.chat_models import init_chat_model
from langchain.embeddings import init_embeddings
from langchain_core.callbacks import UsageMetadataCallbackHandler, get_usage_metadata_callback
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from hirelight.config import EmbeddingSettings, LLMSettings

logger = logging.getLogger(__name__)

Role = Literal["main", "cheap", "judge", "vision"]
ROLES: tuple[Role, ...] = get_args(Role)


class ModelNotPinnedError(RuntimeError):
    """Raised when an eval run starts without one pinned model."""


def _check_role(role: str) -> None:
    """Reject role names that are not in `ROLES` (callers may pass plain strings)."""
    if role not in ROLES:
        raise ValueError(f"Unknown model role '{role}'. Valid roles: {', '.join(ROLES)}.")


def model_name_for(role: Role, settings: LLMSettings) -> str:
    """Return the OmniRoute model name a role uses.

    A pinned eval model wins over everything; otherwise the role's own setting, otherwise
    the shared `LLM_MODEL`. The vision role falls back to the main model first (D48), since
    reading images is part of the main model's job unless the user picks another.
    """
    _check_role(role)
    own = getattr(settings, f"llm_model_{role}")
    if role == "vision":
        own = own or settings.llm_model_main
    return settings.llm_eval_model or own or settings.llm_model


def get_chat_model(role: Role = "main", settings: LLMSettings | None = None) -> BaseChatModel:
    """Build the chat model for a role. No request is sent until the model is called."""
    settings = settings or LLMSettings.load()
    options: dict[str, Any] = {
        "model": model_name_for(role, settings),
        "model_provider": "openai",
        "base_url": settings.llm_base_url,
        "api_key": settings.llm_api_key.get_secret_value(),
        # A custom base_url turns off token counts while streaming unless asked for.
        "stream_usage": True,
        "timeout": settings.llm_timeout,
        "max_retries": settings.llm_max_retries,
    }
    if role == "judge":
        options["temperature"] = 0
    return init_chat_model(**options)


class NomicEmbeddings(Embeddings):
    """nomic-embed-text with the task prefixes its model card requires (D51).

    Stored texts get `search_document: ` and queries `search_query: `. `SqliteStore` embeds
    queries with `embed_documents` too, so callers put `query_prefix` before a query
    themselves; a text that already starts with a task prefix is passed on unchanged.
    """

    query_prefix = "search_query: "
    document_prefix = "search_document: "

    def __init__(self, model: Embeddings) -> None:
        self.model = model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed stored texts, each marked as a document unless already marked."""
        return self.model.embed_documents([self._mark(t, self.document_prefix) for t in texts])

    def embed_query(self, text: str) -> list[float]:
        """Embed a query, marked as a query unless already marked."""
        return self.model.embed_query(self._mark(text, self.query_prefix))

    def _mark(self, text: str, prefix: str) -> str:
        marked = text.startswith((self.query_prefix, self.document_prefix))
        return text if marked else prefix + text


def get_embeddings(settings: EmbeddingSettings | None = None) -> Embeddings:
    """Build the embeddings model from `EMBEDDINGS_MODEL` (`provider:model`).

    Needs no chat key. nomic-embed-text comes wrapped in `NomicEmbeddings`.
    """
    settings = settings or EmbeddingSettings()
    provider, _, name = settings.embeddings_model.partition(":")
    if provider == "ollama":
        model = init_embeddings(settings.embeddings_model, base_url=settings.ollama_base_url)
    else:
        model = init_embeddings(settings.embeddings_model)
    return NomicEmbeddings(model) if name.startswith("nomic-embed-text") else model


def pinned_model(settings: LLMSettings | None = None) -> str:
    """Return the model every role must use during evals, or fail if none is pinned."""
    settings = settings or LLMSettings.load()
    if not settings.llm_eval_model:
        raise ModelNotPinnedError(
            "Evals need one pinned model. Set LLM_EVAL_MODEL in .env to an OmniRoute model name."
        )
    return settings.llm_eval_model


@contextmanager
def track_usage(component: str) -> Iterator[UsageMetadataCallbackHandler]:
    """Count tokens for every model call inside the block and log the totals per model.

    Yields the callback handler, whose `usage_metadata` maps model name to token counts.
    """
    with get_usage_metadata_callback() as usage:
        try:
            yield usage
        finally:
            for model, counts in usage.usage_metadata.items():
                logger.info(
                    "%s used %s: %d in, %d out, %d total",
                    component,
                    model,
                    counts["input_tokens"],
                    counts["output_tokens"],
                    counts["total_tokens"],
                )
