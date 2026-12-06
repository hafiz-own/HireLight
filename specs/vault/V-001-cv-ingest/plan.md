# Plan V-001: CV ingest

## Context

V-001 is the first Profile vault spec: `specs/vault/V-001-cv-ingest/spec.md` (D42 shape, D43 interview). The user gives the CV as `.tex`, PDF or both. A deep agent reads it and stores `proposed` facts with evidence that code has checked, saves the contact from the header, stores questions, and returns an `IngestReport`. It is judged by `hirelight vault eval` against the 57-fact gold list (recall >= 0.9, precision >= 0.95).

**Shape:** a deep agent (`create_deep_agent`), as D42 decided. Around it, `api.py` is plain Python, because connectors, dedupe by sha256, storage and the report need no LLM decision.

## Verified in the installed code (scratch runs, deepagents 0.7.44, langchain 1.5.2)

- **Turning off the general-purpose subagent:** `register_harness_profile(key, HarnessProfile(general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)))` removes `task`.
  - The default tools are `delete, edit_file, execute, glob, grep, ls, read_file, task, write_file`. With the profile registered, `task` is gone.
  - The lookup key comes from the model object: OmniRoute models give `openai:<model name>`, and `FakeChatModel` gives provider `fakechatmodel` with no identifier.
- **Write denial:** `CompositeBackend(default=StateBackend(), routes={"/sources/": FilesystemBackend(root_dir, virtual_mode=True), "/skills/": ...})` with `permissions=[FilesystemPermission(operations=["write"], paths=["/sources/**", "/skills/**"], mode="deny")]`.
  - A scripted `write_file` and `edit_file` to `/sources/` both return `Error: permission denied for write on /sources/...`, and the file is unchanged.
- **Skills:** `skills=["/skills/"]` loads `SKILL.md` folders through the backend.
- **Call limits:** `ModelCallLimitMiddleware(run_limit=N, exit_behavior="error")` raises `ModelCallLimitExceededError`. `ToolCallLimitMiddleware` has the matching `ToolCallLimitExceededError` (`langchain.agents.middleware.tool_call_limit`).
- **Per-run context:** with `context_schema` plus `invoke(..., context=ctx)`, tools get `runtime.context` and `runtime.store` through `ToolRuntime`, and `runtime` is hidden from the model's schema.
- `CompiledSubAgent` keys: `name`, `description`, `runnable`, `mode`.

## Decisions taken in this plan (the spec left them open)

1. **Registry key for the general-purpose subagent:** `vault.agent._disable_general_purpose(model)` registers the profile under the key the harness will look up for *that model object*. It builds the key with deepagents' own `get_model_provider` / `get_model_identifier`, as `provider:identifier`, or just `provider` when there is no identifier.
   - Code comment: `shortcut: private deepagents helpers, so the key matches the lookup exactly; switch when deepagents exposes a public helper.`
   - Side effect: this model loses the general-purpose subagent in every deep agent in the same process. That is acceptable, since CLAUDE.md section 5 turns it off wherever named subagents are used.
2. **No `FilesystemMiddleware(tools=[...])` allowlist.** The write deny is enforced and verified, and keeping the StateBackend scratch space costs nothing. It can be added later in one line.
3. **Sources are recorded in the store:** namespace `(user_id, "sources")`, key = doc id, value `{name, uri, media_type, sha256, ingested_at}`. The duplicate check uses `store.search(filter={"sha256": ...})`. Text files go in `<data>/vault/sources/<doc_id>.txt`.
4. **Per-run state** goes through `context_schema=VaultRun`. `VaultRun` is a dataclass holding `user_id`, `document` (`SourceDocument`), `document_type`, and a mutable `DocumentResult` that the tools fill in. One compiled agent therefore serves every document, and `as_subagent()` wraps that same graph.
5. **No checkpointer.** Each document gets a fresh state (`thread_id = doc id` in the config, so LangSmith groups the run). Nothing pauses, so nothing needs resuming.

## Spec edits to approve with this plan

- **A. New tool `classify_document(document_type: "cv" | "other", reason)`, which must be called first.** `propose_fact` refuses with "classify the document first" until it has been called. This sets `Evidence.source_type` deterministically when the fact is proposed, with no structured-output call; free OmniRoute models are unreliable with `json_schema`.
- **B. The vault CLI test is named `tests/components/vault/test_vault_cli.py`.** `tests/test_cli.py` already exists, and `tests/` has no `__init__.py` files, so two files with the same name would collide in pytest's default import mode.
- **C. Eval data lives inside the component:** `src/hirelight/components/vault/evals/{dataset.jsonl,cv_gold.json}`, next to its code (CLAUDE.md section 8). Dataset paths are relative to the repo root, where `hirelight vault eval` is run.
- **D. The eval adds a hard per-case gate, `case_passes`:** 1 when that case has recall >= 0.9, precision >= 0.95 and questions <= 1. The harness compares means for normal thresholds, and the spec says *all three* cases must pass.
- **E. "Own thread" means a fresh state per document,** as in decision 5.

## Files

### New: contract

- `src/hirelight/contracts/vault.py`: three models.
  - `IngestReport` v1: `schema_version`, `user_id`, `target`, `started_at`, `finished_at`, `documents: list[DocumentResult]`, `skipped_files: list[SkippedFile]`, `tokens: dict[str, int]`.
  - `DocumentResult`: `document_id`, `name`, `document_type: Literal["cv", "other"] | None`, `status: Literal["complete", "incomplete", "skipped"]`, `reason`, `facts_proposed`, `facts_unchanged`, `questions`, `ignored: list[IgnoredItem]`, `contact: Literal["saved", "unchanged", "differs", "none"]`, `contact_differs: list[str]`.
  - `SkippedFile`: `uri`, `reason`.
- `contracts/__init__.py`: export the models and add `"ingest_report": IngestReport` to `CONTRACTS`. Regenerate schemas with `uv run python -m hirelight.contracts.export` and add `fixtures/contracts/ingest_report.json` (one complete CV document and one skipped file). The existing tests in `tests/contracts/` then cover it, since they iterate over `CONTRACTS`.

### Changed: Foundation (small)

- `src/hirelight/storage/profile.py`: add `put_contact(store, contact, user_id)`, which writes `contact` and `meta.updated_at` and is listed under "Writes: only the Profile vault". Also add `get_contact(store, user_id) -> Contact | None`, which is `None` when no contact is stored; the vault needs to know whether one exists without catching an exception.
- `src/hirelight/config.py`: add `VaultSettings(max_model_calls: int = 40, max_tool_calls: int = 150)`, with `vault: VaultSettings = VaultSettings()` on `AppSettings`.
- `hirelight.toml`: add a `[vault]` section with the two defaults and a comment.

### New: component `src/hirelight/components/vault/`

- `__init__.py` (empty) and `manifest.py`: `MANIFEST = ComponentManifest(name="vault", ..., requires_contracts=["fact", "source_document", "vault_question", "ingest_report"], connectors=["files"], cli=".cli:app", api=".api:ingest", subagent=".agent:as_subagent")`.
- `text.py`: pure functions.
  - `normalise(s)`: fold `--`, `–` and `—` to `-`, fold curly quotes, collapse whitespace.
  - `find_quote(text, quote) -> int | None`: the offset in the *original* text, found by building the normalised text with an index map back to the original.
  - `location(document, offset)`: `page N` (counting `\f`) for `application/pdf`, otherwise `line N`.
  - `digits(s)` and `bare_link(url)` (scheme, `www.` and trailing `/` stripped).
- `tools.py`: `VaultRun` (dataclass) and six `@tool` functions using `ToolRuntime[VaultRun]`: `classify_document`, `propose_fact`, `find_facts`, `ask_question`, `ignore_item`, `propose_contact`.
  - Each tool returns a short string, either the new id or `Error: ...`, and never raises.
  - The docstrings are the model's instructions, so they are precise.
  - Storage goes only through `hirelight.storage.profile` (`put_fact`, `put_question`, `put_contact`, `put_preferences`).
  - The duplicate check and `find_facts` read every user fact with `store.search((user_id, "facts"), limit=MAX_ITEMS)`, reusing the constant in `storage/profile.py`.
- `agent.py`:
  - `SYSTEM_PROMPT`, with the generic reading rules: classify first, quote exactly, call `find_facts` before proposing, use `existing_fact_id` for facts that already exist, ask only when something is truly ambiguous, and ignore the rest with a reason.
  - `build_agent(model, store, sources_dir, settings)` wires `create_deep_agent(model, tools, system_prompt, skills=["/skills/"], backend=CompositeBackend(...), permissions=[deny writes on /sources/** and /skills/**], middleware=[ModelCallLimitMiddleware(run_limit, exit_behavior="error"), ToolCallLimitMiddleware(run_limit, exit_behavior="error")], context_schema=VaultRun, store=store, name="vault")`, after `_disable_general_purpose(model)`.
  - `as_subagent()` returns `CompiledSubAgent(name="vault", description=..., runnable=build_agent(get_chat_model("main"), ...))`. How the Orchestrator passes `VaultRun` to it is decided in the Orchestrator spec.
- `skills/read-cv/SKILL.md`: frontmatter `name: read-cv` and `description`, then the CV rules from the spec: header plus bullets with `part_of`, one skill per item with `proven_by`, interests as one `other` fact, certificates, the contact through `propose_contact`, and when to ask.
- `api.py`: `ingest(target, *, force=False, user_id="default", store=None, data_dir=None, model=None, settings=None) -> IngestReport`. With no arguments it opens the real store (`connect(StorageSettings().db_path)` + `open_store`), the real data dir and `get_chat_model("main")`; tests pass fakes. For each document:
  1. `_already_ingested` checks the sha256 (unless `force`).
  2. Empty text means skipped.
  3. Write `<doc_id>.txt`.
  4. `agent.invoke({"messages": [user message naming /sources/<doc_id>.txt]}, context=VaultRun(...), config={"configurable": {"thread_id": doc.id}})`.
  5. On success, record the source. On any `Exception`, mark the document `incomplete` with `mask_pii(first line)` and do not record it.

  The whole call runs inside `llm.track_usage("vault")`, and the report's `tokens` take the per-model totals. Small helpers: `_open_defaults`, `_record_source`, `_skip`.
- `cli.py`: Typer `app`.
  - `ingest PATH [--force]` prints the report table and exits 1 if any document is incomplete.
  - `show [--status] [--kind]` prints `id | kind | status | text`, with bullets indented under their parent, then the contact. It reads with `load_profile`-style store reads, and works with no contact yet.
  - `add_eval_command(app, SPEC)`.
- `evals/__init__.py`, `evals/matcher.py`, `evals/spec.py`, `evals/dataset.jsonl`, `evals/cv_gold.json`:
  - `cv_gold.json` is generated once from `fixtures/contracts/profile.json`: key, kind, text, parent key, `proven_by` keys. That gives 57 facts.
  - `matcher.py`:
    - `match(gold, proposed) -> dict[gold_key, fact_id]`: same kind and `rapidfuzz.fuzz.token_set_ratio >= 85` on `normalise` plus LaTeX escapes folded (`\&`, `\%`, `\_`, `\#`, casefold). It is one-to-one and greedy by score. Top-level facts are matched first, then bullets, and a bullet only when its `part_of` is the fact matched to its gold parent.
    - `scores(...)` returns recall, precision and `skill_links`.
  - `spec.py`:
    - `target(inputs)` runs `ingest` file by file on an `InMemoryStore` and a temporary data dir, with `get_chat_model("main")` (pinned by the harness). It returns the facts, contact, questions per document and source texts.
    - Evaluators: `recall`, `precision`, `skill_links`, `no_confirmed_facts`, `quotes_ok`, `contact_ok`, `questions_ok` and `case_passes`, each 1 or 0 except the first three.
    - Thresholds: `recall >= 0.90`, `precision >= 0.95`, `no_confirmed_facts == 0 (hard)`, `quotes_ok == 0 (hard)`, `contact_ok == 0 (hard)`, `questions_ok == 0 (hard)`, `case_passes == 0 (hard)`. A hard threshold counts failing examples. `uses_model=True`.
    - `contact_ok` compares name, email, phone digits and the set of bare link values with the case's expected contact (the PDF case has no portfolio link).

### New dependency

- `uv add rapidfuzz`: fuzzy text matching for the eval matcher (D43). It is already named in CLAUDE.md's stack for Scout dedupe. Nothing else is added.

### Tests (`tests/components/vault/`, fixtures in its `conftest.py`, never imported)

- `conftest.py` fixtures:
  - `store` (`InMemoryStore`);
  - `cv_tex` and `cv_pdf` (`SourceDocument`s from `FilesConnector` over `fixtures/master/`);
  - `run_for(document)` (a `VaultRun` factory);
  - `scripted_ingest` (calls `ingest` with a `FakeChatModel` built from a list of tool calls, plus a temporary data dir).
- `test_text.py`:
  - `normalise` and `find_quote` work on wrapped PDF lines and on `--` versus `–`;
  - `location` gives `line N` and `page 1`.
- `test_tools.py`: the spec's tools checks.
  - `propose_fact` refuses a bad kind, a quote not in the text, an unknown `part_of` or `proven_by`, an exact duplicate, and any call before classification. Each refusal stores nothing.
  - `existing_fact_id` adds evidence instead of a second fact.
  - `find_facts` filters by kind and by query.
  - `ask_question` sets the document id.
  - `propose_contact` saves when no contact exists, reports a difference without overwriting, and refuses an email or link that is not in the text.
- `test_agent.py`:
  - no `task` tool, and no tool takes a `status`;
  - a scripted write or edit to `/sources/` is denied and the file is unchanged;
  - a scripted run ends `complete`;
  - an endless tool loop stops at the limit and the document is `incomplete`;
  - `as_subagent()` is named `vault`;
  - `build_agent(get_chat_model("main", llm_settings()))` (no network) also has no `task`, which checks the real `openai:` key.
- `test_api.py`: the spec's `api` checks (source file written and recorded, `ProfileReader.facts()` empty, `contact()` set, sha256 skip, `force`, failure midway, folder continues, empty text skipped).
- `test_vault_cli.py`: `ingest` prints the table and exits 0, or 1 when a document is incomplete; `show` indents bullets and shows the contact; `--help` lists `ingest`, `show` and `eval`. The CLI tests run through `isolated` with `HIRELIGHT_DATA_DIR` and a monkeypatched model factory.
- `test_eval_matcher.py`: the gold list against itself scores 1.0; a copy with dashes and whitespace changed still matches; a missing fact lowers recall and an extra fact lowers precision; a bullet under the wrong parent does not match; the gate evaluators count planted cases.
- `tests/storage/`: `put_contact` and `get_contact` round trip.
- `tests/test_config.py`: `[vault]` defaults and overrides.

## Verification

1. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pre-commit run --all-files`: all offline, with output shown to bitbyte.
2. `uv run hirelight vault eval`, live on the pinned `LLM_EVAL_MODEL` through OmniRoute (localhost:20128; the key is read from `.env` and never printed). All gates must pass, and the table with tokens is shown. If header matching causes misses, stop and report (spec, matcher cascade risk).
3. Manual run: `HIRELIGHT_DATA_DIR=<scratch> uv run hirelight vault ingest fixtures/master/`, then `vault show`. That should show about 57 proposed facts and the contact. Running `vault ingest` again should skip both files with no model call.

## Deviations found while implementing

- `storage._facts` became public `load_facts` (the vault reads facts of every status; other components keep `ProfileReader`).
- `make_component` (tests/conftest.py) now hides the real components, because vault is the first one and the registry tests assumed none.
- Quote check also folds LaTeX escapes; `propose_fact` replies `<id>: <start of text>`; the read-cv skill asks for plain-text `text` and one entry at a time (spec updated).
- `api.py` logs model calls per document; a failing `case_passes` comment names missed gold keys and extra proposals.

## Task order (becomes `tasks.md`)

1. `uv add rapidfuzz`. Add the `IngestReport` contract, its schema and fixture, plus the contract tests.
2. `put_contact` and `get_contact`, `VaultSettings`, the `[vault]` section, and their tests.
3. `text.py` and `test_text.py`.
4. `tools.py` and `test_tools.py`.
5. `skills/read-cv`, `agent.py` and `test_agent.py`.
6. `api.py` and `test_api.py`.
7. `manifest.py`, `cli.py` and `test_vault_cli.py`.
8. `cv_gold.json`, `matcher.py` and `test_eval_matcher.py`, then `dataset.jsonl` and `spec.py`.
9. Verify (offline suite, live eval, manual run). Fold spec edits A–E into `spec.md`, update the vault PRD 4.1 tool list with `classify_document` and add the plan decisions to D43, then commit `feat(vault): ingest a CV into proposed facts with evidence` on branch `v-001-cv-ingest`.
