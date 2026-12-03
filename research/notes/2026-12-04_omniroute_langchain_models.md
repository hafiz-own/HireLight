# OmniRoute and LangChain model setup (F-002)

Date: 4 Dec 2026 (interview started 3 Dec). For spec `specs/foundation/F-002-llm`.

## From bitbyte (pasted, close to verbatim)

OmniRoute runs locally. It exposes one OpenAI-compatible endpoint for many models; switching models means changing only the model name, which is taken from the OmniRoute settings.

```python
from langchain.chat_models import init_chat_model

# OmniRoute (local): one endpoint, many models. Change the model name, nothing else.
OMNIROUTE = dict(
    model_provider="openai",
    base_url="http://localhost:20128/v1",
    api_key="dummy",
    stream_usage=True,  # token counts while streaming (off by default for a custom base_url)
)

llm = init_chat_model(model="cx/gpt-5.6-luna", **OMNIROUTE)

# The grader only answers yes/no, so a cheaper, faster model is enough.
# (Same model for now: swap the name to try a cheap one.)
grader_llm = init_chat_model(model="cx/gpt-5.6-luna", temperature=0, **OMNIROUTE)
```

Model names available on bitbyte's OmniRoute: `cx/gpt-5.6-luna`, `cx/gpt-5.6-luna-medium`, `cx/gpt-5.6-terra`, `cx/gpt-5.6-terra-xhigh`, `cx/gpt-5.6-terra-low`, and others. Suggested `main`: `cx/gpt-5.6-luna`.

Takeaways:

- Port `20128` and path `/v1` confirmed (the `.env.example` placeholder from F-001 was right).
- The local server accepts a dummy API key.
- `stream_usage=True` is needed for token counts when streaming through a custom `base_url`.
- "Pinning a model" for evals means passing one concrete model name; there is no separate auto-routing switch to turn off on our side.

## LangChain docs (docs.langchain.com, read 3 Dec 2026)

- [Models: base URL and proxy settings](https://docs.langchain.com/oss/python/langchain/models#base-url-and-proxy-settings): `init_chat_model(model=..., model_provider="openai", base_url=..., api_key=...)` for any OpenAI-compatible API.
- Same page and [Chat integrations: Chat Completions API](https://docs.langchain.com/oss/python/integrations/chat/index#chat-completions-api): `ChatOpenAI` targets the official OpenAI spec only; non-standard fields from routers (`reasoning_content`, `reasoning`, `reasoning_details`) are not extracted or preserved. Dedicated integrations exist for OpenRouter and LiteLLM, none for OmniRoute.
- [LangGraph stores: semantic search](https://docs.langchain.com/oss/python/langgraph/stores#semantic-search): `from langchain.embeddings import init_embeddings`.

## Verified locally (scratch run, 3 Dec 2026)

Installed: langchain 1.5.2, langchain-core 1.9.0, langchain-openai 1.8.6, langchain-ollama 1.2.0.

- `init_chat_model("x", model_provider="openai", base_url="http://localhost:1/v1", api_key="k", temperature=0)` returns `ChatOpenAI` with `model_name="x"`, `openai_api_base` set, `temperature=0.0`. No network call at construction.
- `init_embeddings("ollama:nomic-embed-text", base_url="http://localhost:11434")` returns `OllamaEmbeddings` with that model and URL (the `ollama` provider maps to `langchain_ollama.OllamaEmbeddings`).
- `langchain_core.callbacks.get_usage_metadata_callback` and `UsageMetadataCallbackHandler` import fine (for token logging).
- bitbyte ran `ollama pull nomic-embed-text` (274 MB) successfully.

## Rejected or deferred

- Dedicated router integrations (`langchain-openrouter`, `langchain-litellm`): not our router.
- Keeping reasoning traces from thinking models: lost through `ChatOpenAI`; accepted for v1 (answers, tool calls, structured output and usage still work).
