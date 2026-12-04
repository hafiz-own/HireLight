# Profile vault agent shape (step 0), 4 Dec 2026

Research behind D42. Versions installed: deepagents 0.7.44, langchain 1.5.2, langchain-core 1.9.0, langgraph 1.2.25.

## Verified in the installed code

How: `uv run python -c "import inspect; ..."` against the project venv.

- `create_deep_agent(model, tools, *, system_prompt, middleware, subagents, skills, memory, permissions, backend, interrupt_on, response_format, state_schema, context_schema, checkpointer, store, debug, name, cache)`.
- `SubAgent` keys: `name, description, tools, model, middleware, interrupt_on, skills, permissions, response_format, system_prompt, mode`.
- `FilesystemPermission(operations: list["read" | "write"], paths: list[str], mode: "allow" | "deny" | "interrupt" = "allow")`. With `FilesystemBackend` the rule is matched against both the requested path and its symlink target.
- `FilesystemBackend(root_dir=None, virtual_mode=True, max_file_size_mb=10)`.
- `read_file` returns multimodal content blocks for images, audio, video and PDFs (`deepagents/middleware/filesystem.py`, tool description). Images and PDFs are not paginated.
- The auto-added `general-purpose` subagent is changed through `HarnessProfile.general_purpose_subagent` (`GeneralPurposeSubagentProfile`), registered with `register_harness_profile(key, profile)`. Beta API (`deepagents.profiles`). The exact call that switches it off is checked in the first spec that builds the agent.

## From the docs (docs.langchain.com, via the LangChain docs MCP)

- Deep agents overview: harness = tools, virtual filesystem, skills, memory, summarization, subagents, HITL. For agents without these, use `create_agent` or LangGraph. https://docs.langchain.com/oss/python/deepagents/overview
- Long-term memory: `CompositeBackend(default=StateBackend(), routes={"/memories/": StoreBackend(namespace=...)})` with `store=` passed to `create_deep_agent`. `memory=[paths]` files are always loaded into the prompt; the agent updates them with `write_file` / `edit_file`. https://docs.langchain.com/oss/python/deepagents/context-engineering#long-term-memory , https://docs.langchain.com/oss/python/deepagents/memory
- Namespace factories (`namespace=lambda rt: (...)`) scope memory per user. https://docs.langchain.com/oss/python/deepagents/going-to-production#configuration

## Options weighed (with bitbyte)

| Question | Chosen | Turned down |
|---|---|---|
| Shape | Deep agent core; plain-Python `api.py` runs one agent run per `SourceDocument` | LangGraph fixed workflow (most predictable, but no skills and no reasoning about mixed files); `create_agent` per document; plain Python + one structured-output call (weak on ambiguity questions) |
| Subagents | None in V-001..V-004, skills only; a repo-reader subagent in V-005; general-purpose subagent off | Per-source subagents now; one generic extractor subagent |
| Document access | Read-only `/sources/` folder: `FilesystemBackend(root_dir=data/vault/sources, virtual_mode=True)` with extracted text per document plus original images, writes denied | Raw files as-is (PDFs and images go to the model as multimodal blocks that free OmniRoute models may reject; `.docx` unreadable; quotes would not match our extracted text); `StateBackend` per run (no look-back across sources) |
| Writes and HITL | Proposal tools (`propose_fact`, `ask_question`, `ignore_item`) validated in vault code; agent never confirms; user reviews afterwards; no `interrupt_on` | `interrupt_on` per proposal (about 40 stops per CV); pausing on questions; one structured result at the end |
| Conflicts | Read tool `find_facts` + `conflict-check` skill; deterministic exact-duplicate refusal in `propose_fact` | Deterministic only; conflict-checker subagent |
| Memory | `/memories/AGENTS.md` routed to `StoreBackend`, namespaced by `user_id`, how-to-work notes only, never user facts (bitbyte asked for it: user choices should not need repeating) | No memory for now |
| Who writes memory | Agent reads only (writes denied); `suggest_memory(note, reason)` tool queues suggestions; user approves y / n / edit at the end of an interactive ingest or in `vault review`; plus "save as rule" after answers and rejections, and `vault remember` | Agent writes freely (an ingested document could plant a lasting instruction; the docs advise read-only shared memory against prompt injection); `FilesystemPermission(mode="interrupt")` per write (stalls the unattended daily check, needs a checkpointer); a separate structured call after the run (one extra model call, agent lacks nothing it would add) |
| Limits | `ModelCallLimitMiddleware`, `ToolCallLimitMiddleware` per run; token logging with `llm.track_usage("vault")` (required by CLAUDE.md section 6) | `PIIMiddleware` (the CV must reach the model with contact details; logs already masked by `mask_pii`) |
