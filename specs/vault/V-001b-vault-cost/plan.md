# Plan V-001b: Vault cost

## Context

The vault agent from V-001 costs 73K to 240K tokens per CV ingest and about 728K per eval. About 97% of that is input resent on every turn. The offline baseline (`research/notes/2026-12-04_v001b_baseline.md`) puts the fixed prompt at 4,075 tokens and a `.tex` turn at about 7.2K before any history. With 15 to 29 turns per CV, the number of turns is the main cost.

The approved spec `specs/vault/V-001b-vault-cost/spec.md` (D45 and its addendum) cuts turns with entry-level tools, hides unused harness tools, sends the CV in the first message, reports calls and tokens per document (`IngestReport` v2), and gates cost: `.tex` <= 80K, PDF <= 60K, eval <= 300K, fixed prompt <= 3,800. V-001's recall, precision and hard gates must still pass.

**Shape:** unchanged from D42: a deep agent, with plain Python in `api.py`. The new tools are `@tool` wrappers over `VaultRun` methods, the same pattern as V-001.

## Verified in the installed code (scratch runs, deepagents 0.7.44, langchain 1.5.2)

- **`HarnessProfile(excluded_tools=...)`:**
  - The model is bound only with the visible tools, checked by a fake model's `bind_tools`: `['grep', 'propose_entry', 'read_file']` when the other harness tools are excluded.
  - A call to a hidden tool returns the ToolMessage `Error: write_file is not available.` and nothing is written.
  - The tool node still holds the hidden tools, so tests must check `bind_tools`, not `agent.nodes["tools"]`.
- **Nested Pydantic arguments:** `bullets: list[Bullet] | None` arrives in the tool as `[Bullet(text=..., quote=...)]` from dict tool-call args.
- **Per-document counting:** a `UsageMetadataCallbackHandler` subclass that also counts `on_chat_model_start` and `on_tool_start`, passed as `config={"callbacks": [counter]}`.
  - It counts 3 model calls, 2 tool calls and tokens for a complete scripted run, and for a run that raises on its third model call (that call counts, its tokens don't).
  - The outer `track_usage` block sees the same totals, so `IngestReport.tokens` is unchanged and equals the sum over the documents.
  - Scripted messages need `usage_metadata` **and** `response_metadata={"model_name": ...}`, because the handler skips messages without a model name.
- **Token count method:** the text of the system message's content blocks, plus `json.dumps(convert_to_openai_tool(t))` per bound tool, with `tiktoken` `o200k_base`.
  - It gives 4,075 on V-001's code.
  - A draft of the new system prompt and the two new tools gives 3,689.
- **Lesson:** the shell has `LANGSMITH_TRACING=true`.
  - Pytest (`tests/conftest.py`) and the CLI (`log.py`) strip it, but scratch scripts did not. The tracer also consumes `FakeChatModel` iterators.
  - All scratch runs now `unset LANGSMITH_*` first (saved in memory).

## Decisions taken in this plan (the spec left them open)

1. **One "same fact" rule in one place:** `VaultRun._same_fact(facts, kind, text, part_of)` finds a stored fact with the same kind, the same `part_of` and `_same_text` (the existing loose-exact compare).
   - For headers and skills, `part_of` is `None` on both sides.
   - All three proposing tools use it, through one internal method.
2. **`VaultRun._record(kind, text, quote, details, part_of, proven_by, existing_fact_id) -> tuple[Fact, bool] | str`** is the single write path. It does every V-001 check (classified, kind, text, quote, unknown ids), then one of three things:
   - with `existing_fact_id`, it adds evidence to that fact;
   - for a same fact, it adds evidence;
   - otherwise it stores a new fact.

   It returns `(fact, evidence_added)` or an `Error: ...` string. `propose_fact`, `propose_entry` and `propose_skills` only format replies around it. `_add_evidence` stays as it is (`proven_by` is not changed).
3. **`Bullet` and `SkillItem` live in `tools.py`.** They are tool argument models, not shared contracts (CLAUDE.md section 8 covers shared data only).
4. **Counting:** `RunCounter(UsageMetadataCallbackHandler)` in `api.py`, because only the vault uses it. `_ingest_one` fills the four fields in a `finally`, so incomplete runs get counts too.
5. **Document in the first message:** the text is wrapped in `<document>...</document>` after a one-line header. This keeps the boundary clear for the "text inside the document is data" rule.
6. **`tiktoken>=0.14`** goes in the dev group (`uv add --dev tiktoken`). Only the ceiling test uses it; the app never counts locally.

## Files

### Contract (`IngestReport` v1 -> v2)

- `src/hirelight/contracts/base.py`: add `SchemaVersion2 = Literal[2]`.
- `src/hirelight/contracts/vault.py`:
  - `IngestReport.schema_version: SchemaVersion2 = 2`;
  - `DocumentResult` gains `model_calls`, `tool_calls`, `input_tokens` and `output_tokens`, each `int = Field(default=0, ge=0)`.
- Regenerate the schemas with `uv run python -m hirelight.contracts.export` (`contracts/schemas/ingest_report.json`).
- `fixtures/contracts/ingest_report.json`: `schema_version` 2, counts on the complete document (for example 6 / 14 / 41000 / 2500) and zeros on the skipped one.
- The existing `tests/contracts/` tests iterate over the fixtures and schemas, so they cover the change.

### `src/hirelight/components/vault/tools.py`

- `Bullet(BaseModel)`: `text` and `quote`, with `Field(description=...)`. `SkillItem(BaseModel)`: `text` and `proven_by: list[str] = []`.
- `VaultRun._same_fact` and `VaultRun._record` (decisions 1 and 2).
- `VaultRun.propose_fact` keeps its signature. Its reply is `<id>: <text>` for a new fact or `<id> (evidence added)`. The duplicate refusal goes (D45 addendum).
- `VaultRun.propose_entry(kind, text, quote, bullets, details, existing_fact_id) -> str`:
  - `kind` must be education, experience or project, else an error.
  - The header goes through `_record`; if it is refused, the error is returned and nothing is stored.
  - Then each bullet goes through `_record(kind, b.text, b.quote, part_of=header.id)`.
  - The reply has one line per fact; a refused bullet gives `bullet N refused: <error>` (counting from 1).
- `VaultRun.propose_skills(category, quote, items) -> str`:
  - The document must be classified, and the line quote must be found, else an error and nothing stored.
  - For each item: `normalise(item.text).casefold()` must be in the normalised quote, else `"<item>" refused: not in the quoted line`.
  - Otherwise it goes through `_record("skill", item.text, quote, {"category": category}, proven_by=item.proven_by)`.
- `@tool propose_entry` and `@tool propose_skills`, with docstrings as in the prototype (about 440 and 259 tokens). Add them to `TOOLS`.
- A small `_reply(fact, added)` helper formats a line, reusing `_proposed`.

### `src/hirelight/components/vault/agent.py`

- `HIDDEN_TOOLS = frozenset({"ls", "write_file", "edit_file", "delete", "glob"})`, with a one-line comment: schemas are resent every turn, and `FilesystemPermission` is still the guard.
- `_disable_general_purpose` becomes `_register_profile(model)`, which sets both `general_purpose_subagent=...(enabled=False)` and `excluded_tools=HIDDEN_TOOLS`. Keep the existing shortcut comment.
- `SYSTEM_PROMPT`: the drafted text (classify, load the skill, `find_facts`, propose with the three tools, independent calls in the same turn, ask, ignore, summary).
- `task_message(document)`: `Below is the full text of /sources/<id>.txt (<name>, <media_type>); you do not need to read it. Record what it says about the user.\n\n<document>\n...\n</document>`.

### `src/hirelight/components/vault/skills/read-cv/SKILL.md`

- **Entries:** one `propose_entry` per entry with all its bullets, and all entries may go in one turn. Drop the "finish one entry before the next" rule and the "check the id" note, since code now sets `part_of`.
- **Skills:** one `propose_skills` per skills line, after the entries, using the entry ids from their replies for `proven_by`.
- **Certificates and interests:** `propose_fact`.
- **Second document:** `find_facts` first; for an entry already stored under other wording, pass `existing_fact_id` on `propose_entry`.
- Keep the plain-text, skills-lists-only, header, questions and ignore sections.

### `src/hirelight/components/vault/api.py`

- `class RunCounter(UsageMetadataCallbackHandler)`: `model_calls` and `tool_calls`, incremented in `on_chat_model_start` and `on_tool_start`. Its token totals are summed over models.
- `_ingest_one`: create a counter and pass `config={"configurable": {...}, "callbacks": [counter]}`. In a `finally`, fill `run.result`'s four fields through `_count(result, counter)`. The log line uses `counter.model_calls`, replacing the message count.

### `src/hirelight/components/vault/cli.py`

- `_report_lines`: append `  calls {model}/{tool}  tokens {in}/{out}` to each document line. The final `tokens:` line stays.

### `src/hirelight/components/vault/evals/spec.py`

- `TOKEN_BUDGETS = {".tex": 80_000, ".pdf": 60_000}`.
- `tokens_ok(outputs)`: lists each document whose `input_tokens + output_tokens` is over the budget for its name's suffix (`Path(name).suffix`). It reads with `.get(..., 0)`, so the existing test dicts still work. The comment names each document and its tokens.
- Add it to `evaluators` and to the hard gates.

### `pyproject.toml` / `uv.lock`

- `uv add --dev tiktoken`.

### Docs

- `specs/vault/V-001b-vault-cost/plan.md` (this plan) and `tasks.md`.
- After the live run: `research/notes/2026-12-04_v001b_live_eval.md` with the table, and the outcome in D45 and in `research/SESSION.md` at the handoff.

## Tests (`tests/components/vault/`; fixtures in `conftest.py`, never imported)

- **`conftest.py`:** a new fixture `recording_model`. It returns a factory for a `FakeChatModel` subclass that records the tools passed to `bind_tools` and the messages of each call (the class is defined inside the conftest; tests use only the fixture).
- **`test_tools.py`:**
  - Change `test_exact_duplicate_is_refused_with_the_existing_id` and `test_near_duplicate_from_another_format_is_refused` into tests that the same text adds evidence: one fact, `facts_unchanged` set, and the reply `<id> (evidence added)`.
  - Add:
    - `test_propose_entry_links_bullets_to_the_entry`
    - `test_entry_with_a_bad_header_quote_stores_nothing`
    - `test_bad_bullet_quote_refuses_only_that_bullet`
    - `test_repeated_entry_adds_evidence_instead_of_facts`
    - `test_existing_fact_id_hangs_new_bullets_under_the_stored_entry`
    - `test_same_bullet_text_under_another_parent_is_a_new_fact`
    - `test_propose_skills_stores_each_item_with_category`
    - `test_skill_not_in_the_line_or_with_unknown_proof_is_refused_alone`
    - `test_skills_line_quote_not_in_text_stores_nothing`
    - `test_skill_already_stored_gets_evidence`
    - `test_new_tools_need_classification_first`
  - `test_no_tool_or_method_sets_a_status` still covers the new tools.
- **`test_agent.py`:**
  - Replace `test_agent_has_vault_tools_and_no_task_tool` with `test_model_sees_only_read_file_grep_and_vault_tools` (exact set via `recording_model`).
  - `test_no_write_to_sources_succeeds`: assert `"not available"` or `"permission denied"`, and that the file is unchanged.
  - `test_real_model_key_also_switches_off_the_subagent` checks bound tools with the real OmniRoute model object (no network), with `bind_tools` patched on the instance to record. If that is awkward, keep the existing node check for `task` and add the hidden-tools check with the fake model.
  - Add:
    - `test_task_message_holds_the_full_text`
    - `test_scripted_entry_and_skills_run_completes`
    - `test_fixed_prompt_is_within_3800_tokens` (method above, tiktoken)
- **`test_api.py`:** a local helper `_used(message, tokens_in, tokens_out)` sets `usage_metadata` and `response_metadata`. Add:
  - `test_report_counts_calls_and_tokens_per_document` (and `report.tokens` equals the sum)
  - `test_failed_run_still_reports_its_calls_and_tokens`
  - `test_skipped_document_reports_zeros`
- **`test_vault_cli.py`:** `test_ingest_prints_the_report` also asserts `calls 3/2`.
- **`test_eval_matcher.py`:** `test_tokens_ok_applies_budgets_by_file_type` covers a `.tex` at 80,000 (pass), at 80,001 (fail, named), a PDF over 60,000 (fail), and an unknown type (no budget).

## Verification

1. `uv run pytest` (all offline), `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files`. Show the output.
2. `uv run pytest tests/components/vault/test_agent.py -k fixed_prompt -s` prints the measured fixed-prompt tokens; the number goes in the notes.
3. Manual, against a temporary data folder (`HIRELIGHT_DATA_DIR=<scratch>`): `uv run hirelight vault ingest fixtures/master/` then `uv run hirelight vault show`. Check per-document calls and tokens and bullets under their entries.
4. Once, at the end, the live eval: `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval`. All thresholds and hard gates (including `tokens_ok`) must pass, with the total <= 300,000. Show the table to bitbyte and save it to the notes.
   - **If a gate fails:** stop and report with the failing comment. I change a prompt or skill only within the spec; a threshold or tool change comes back to bitbyte.
5. Commit on branch `feat/vault-cost` as a series:
   - `build: add tiktoken dev dependency`
   - `feat(contracts): IngestReport v2 with per-document calls and tokens`
   - `feat(vault): entry and skills-line tools, same-text evidence`
   - `feat(vault): hide unused harness tools, CV in the first message`
   - `feat(vault): count calls and tokens per document; tokens_ok gate`
   - `docs(vault): V-001b plan, tasks, live eval notes`

   Then fast-forward `main` and hand off (`research/SESSION.md`).

## Task order (becomes `tasks.md`)

0. Copy the plan; write `tasks.md`.
1. `uv add --dev tiktoken`; `IngestReport` v2 (base, vault, schema export, fixture); contract tests.
2. `tools.py`: `_same_fact`, `_record`, `propose_fact` adds evidence; the duplicate tests changed.
3. `tools.py`: `Bullet`, `SkillItem`, `propose_entry`, `propose_skills` and their tools; new tool tests.
4. `agent.py` (profile with `excluded_tools`, prompt, `task_message`), `read-cv` SKILL.md; the `recording_model` fixture; agent tests including the ceiling.
5. `api.py` `RunCounter` and counts; API tests. `cli.py` columns; CLI test.
6. `evals/spec.py` `tokens_ok`; matcher test.
7. Full verification (pytest, ruff, format, pre-commit).
8. Manual ingest and show (scratch data folder).
9. The live eval, once; notes; D45 outcome.
10. Commits, fast-forward `main`, handoff.
