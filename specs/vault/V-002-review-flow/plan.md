# Plan V-002: Review flow, preferences and memory


## Context

V-001/V-001b leave about 57 `proposed` facts per CV and nothing can confirm them, so no component can use the vault yet. V-002 (spec `specs/vault/V-002-review-flow/spec.md`, D46 + addendum) adds: review (confirm / edit / reject, with no bullet lost silently: `bullet_matches`, `move`, `merge`, orphans), a reader that never leaks unconfirmed facts or links, `vault prefs` and `vault contact`, and read-only agent memory (`suggest_memory`, `/memories/AGENTS.md`, rules written only by vault code). Versions checked: deepagents 0.7.44, langchain 1.5.2, langgraph 1.2.25 (notes/2026-12-04_v002_api_check).

**Agent shape:** unchanged deep agent (D42). Review, prefs, contact and rule writing are **plain Python** (no LLM decision); only `suggest_memory` is a new agent tool.

## Contracts (version bumps)

| Contract | Change | Files |
|---|---|---|
| `Fact` v1 -> v2 | `original_text: str \| None = None`; `@model_validator(mode="before")` upgrades a dict with `schema_version: 1` to 2 | `contracts/profile.py` |
| `MemorySuggestion` v1 (new) | as spec section 6 | `contracts/vault.py`, registered in `CONTRACTS` + `__all__` |
| `IngestReport` v2 -> v3 | `DocumentResult.memory_suggestions: list[str]` | `contracts/vault.py`; `SchemaVersion3` added to `contracts/base.py` |
| `Profile` | stays v1 (nests `Fact` v2) | schema regenerated |

Then `uv run python -m hirelight.contracts.export`; fixtures: `fact.json` (v2, with `original_text`), `profile.json` (every nested fact -> 2), `ingest_report.json` (v3), new `memory_suggestion.json`.

## Files and functions

### Shared text helpers: `components/vault/text.py`
- Move `_same_text` + `_LOOSE` from `tools.py` here as public `same_text(a, b)` (review needs it too).
- Add `SIMILAR = 85` and `similarity(a, b) -> float` (rapidfuzz `token_set_ratio` on `normalise(..).casefold()`); `evals/matcher.py` uses them instead of its own `_fold`/`THRESHOLD` copy (same behaviour, matcher tests unchanged).

### Tools: `components/vault/tools.py`
- `_same_fact` matches `fact.text` **or** `fact.original_text` via `same_text`.
- `VaultRun.suggest_memory(note, reason)` -> `memory.check_note` + `memory.put_suggestion`; appends id to `result.memory_suggestions`; duplicate of a rule or pending suggestion -> "already ..." reply.
- New `@tool suggest_memory(note, reason, runtime)` added to `TOOLS`; docstring as spec section 6, kept short (ceiling).

### Memory: `components/vault/memory.py` (new)
- `AGENTS_FILE = "/AGENTS.md"` (key inside the route; `CompositeBackend` strips `/memories`), `MEMORY_SOURCE = "/memories/AGENTS.md"`, `MAX_NOTE = 300`, `MAX_FILE = 4_000`.
- `rules_backend(store, user_id) -> StoreBackend(store=store, namespace=lambda _rt: (user_id, "memories"))` — factory ignores the runtime (works outside a graph; same namespace the agent route builds from `rt.context.user_id`). Read with `download_files`, write with `write` (overwrites), so the value format is deepagents' own.
- `class RuleError(ValueError)`; `check_note(note, existing) -> str | None` (empty, > 300, `mask_pii(note) != note`, duplicate via `same_text`) shared by the tool and `add_rule`.
- `list_rules(store, user_id) -> list[str]` (comments stripped), `add_rule(store, note, origin, user_id)` (appends `- note <!-- origin YYYY-MM-DD -->`, refuses past 4,000 chars), `forget_rule(store, n, user_id) -> str`.
- Suggestions in namespace `(user_id, "memory_suggestions")`: `put_suggestion`, `pending_suggestions`, `decide_suggestion(store, id, decision: "accept"|"reject", note=None)` (accept/edit -> `add_rule` origin `ingest`/`review`, then status + `decided_at`; a `RuleError` leaves it pending and re-raises).

### Review: `components/vault/review.py` (new, plain Python)
- `class ReviewError(ValueError)`; `FactEdit(BaseModel)` (`text: str | None`, `details: dict[str, str] | None`); `BulletMatch(BaseModel)` (`bullet: Fact`, `verdict: Literal["same","similar","unique"]`, `match: Fact | None`, `score: float`).
- `resolve_store(store) -> BaseStore`: given store or `open_store(connect(StorageSettings().db_path))` (same as `cli.show` today). memory.py / prefs.py reuse it.
- `pending_facts`, `confirm`, `edit`, `reject`, `bullet_matches`, `move`, `merge`, `orphans` with the spec's signatures (store keyword, optional). Each decision writes with `storage.put_fact`; facts read with `storage.load_facts`.
- Internal helpers: `_get(facts, id)`, `_children(facts, id)`, `_absorb(source, target)` (append evidence not already present, reject source), `_closest_entry(fact, facts)` (best `similarity` among same-kind, non-rejected headers; ties -> lowest id) for review defaults.
- `reject` order: compute `bullet_matches`; if any non-`same` left and neither option -> `ReviewError` listing them (nothing written); else absorb `same`, move/reject the rest, reject entry; return changed facts.

### Prefs and contact: `components/vault/prefs.py` (new)
- `get_preferences(store, user_id) -> Preferences` (stored or default), `city_default(store, user_id) -> str | None`, `set_preferences(store, user_id, **changes) -> Preferences` (validated through `Preferences.model_validate`; fills `cities` from the contact on first write when not given and empty).
- `set_contact(store, user_id, *, name, email, phone, city, links: dict[str, str|None]) -> Contact` via `storage.put_contact`; `name` required when no contact.

### Public API: `components/vault/api.py`
- Re-export from review, memory and prefs (`pending_facts, confirm, edit, reject, bullet_matches, move, merge, add_rule, list_rules, forget_rule, get_preferences, set_preferences, set_contact`), so other code uses `api.py` only (CLAUDE.md section 8).
- `ingest`/`_ingest_one`: pass `store` to `build_agent`.

### Agent: `components/vault/agent.py`
- `build_agent(model, sources_dir, limits, store)`; extract `backend_for(sources_dir, store)` (adds `"/memories/": StoreBackend(store=store, namespace=lambda rt: (rt.context.user_id, "memories"))`) and module constant `PERMISSIONS` (write deny on `/sources/**`, `/skills/**`, `/memories/**`), so the permission test reuses them.
- `memory=` stays unset; add `MemoryMiddleware(backend=backend, sources=[MEMORY_SOURCE], system_prompt=MEMORY_TEMPLATE)` to `middleware=`. `MEMORY_TEMPLATE`: 3-4 lines with `{agent_memory}`: the user's standing rules; follow them; a rule beats a skill instruction; read-only; propose new ones with `suggest_memory`.
- `as_subagent()` opens the store with `resolve_store(None)`.
- System prompt: one line pointing at `suggest_memory` only if the measured ceiling needs no more (else rely on the tool docstring).

### CLI: `components/vault/cli.py` + `components/vault/walk.py` (new, interactive prompts)
- `cli.py`: `_is_interactive()` (`sys.stdin.isatty()`, patched in tests like `hirelight.cli._is_interactive`). Commands: `review`, `confirm`, `reject` (`--reason`, `--move-bullets-to`, `--with-bullets`), `edit`, `move --to`, `merge --into`, `remember`, `memory`, `forget`, `prefs` (flags per spec table), `contact` (`--name --email --phone --city --link key=url`). `ingest`: report column `suggestions N`; in a terminal, walk this run's suggestions. `show`: `(edited)` marker and orphan count line.
- `walk.py`: `review_walk(store, user_id) -> Counts` in spec order (orphans, entries, skills by category, others, suggestions); `decide_suggestions(store, ids)`; `edit_form(fact) -> FactEdit | None` (first line text, then `key: value` lines; unparsable/unchanged -> None). Reject flow collects bullet decisions first, applies only when all decided (cancel = no writes).
- Foundation touch: rename `approvals._edit_text` -> public `edit_text` (vault reuses the `$EDITOR` helper; 3 monkeypatches in `tests/test_approvals_cli.py` updated).

### Reader: `storage/profile.py`
- `ProfileReader`: private `_visible(fact, confirmed_ids)` -> `None` if not confirmed or parent not confirmed, else copy with `proven_by` filtered to confirmed ids. `facts()` computes confirmed ids once; `fact()` and `search()` look up the parent / confirmed ids (one extra `load_facts(status="confirmed")` per call; fine at profile size).

### Docs (on approval, before code)
- `prd/01-profile-vault.md` 4.1: memory via `MemoryMiddleware` template not `memory=`; `suggest_memory`; review rules (1a); ceiling = measured value. Section 6: V-003 row gains "save as rule after answering". `PRD.md` 7.1: `MemorySuggestion` row; `Fact` note `original_text`. Spec: ceiling number after measuring.

## Changes during implementation

- `resolve_store` lives in `components/vault/store.py`, not `review.py`: `tools` imports `memory`, `memory` needs the store helper, and `review` imports `tools`, so keeping it in `review` made an import cycle.
- `storage.get_preferences` added (a read like `get_contact`), so the vault does not reach into storage namespaces.
- `reject` takes no `reason` and `vault reject` has no `--reason`: nothing stores it, and scripts never offer a rule. `move` returns the facts it changed, like `merge`.
- The permission test uses a fake model subclass with its own provider name, because the vault's harness profile (registered per provider key) would otherwise hide the write tools before the permission check.
- Measured fixed prompt: 3,922 tokens; `FIXED_PROMPT_CEILING = 4_050`.

## Dependencies

None new (`rapidfuzz`, `tiktoken`, deepagents already installed).

## Tests (fake models, `InMemoryStore`, no network; fixtures, never conftest imports)

- `tests/contracts/`: fixtures and schemas (existing tests cover new entries via `CONTRACTS`); add v1 fact upgrade test in `test_models.py`.
- `tests/storage/test_profile.py`: reader hides proposed/rejected, orphan bullets (parent proposed / rejected) in `facts/fact/search` (search with a fake `Embeddings`), filters `proven_by`, stored fact unchanged, `from_file` on a v1 profile.
- `tests/components/vault/test_review.py` (new): every API check in the spec (pending order; confirm refusals; edit + `original_text` once + one user evidence; `bullet_matches` verdicts; no-silent-loss reject with the three verdicts and evidence-set invariant; `move`; `merge`; orphans; re-ingest after edit via scripted `VaultRun` calls; rejected stays rejected).
- `tests/components/vault/test_memory.py` (new): `add_rule` format and refusals; `list_rules`/`forget_rule`; `suggest_memory` via `VaultRun`; suggestion decisions.
- `tests/components/vault/test_agent.py`: bound tools = `read_file`, `grep` + 9 vault tools; `add_rule` then the rule appears in the fake model's system prompt, stock phrase "As you learn from your interactions with the user" absent; missing AGENTS.md completes; **permission test**: `create_deep_agent(model, backend=backend_for(...), permissions=PERMISSIONS)` with no tool exclusion and a scripted `write_file`/`edit_file` on `/memories/AGENTS.md` -> "permission denied", stored rules unchanged; planted-instruction document + scripted `suggest_memory` -> AGENTS.md unchanged, one pending suggestion; `test_fixed_prompt_is_within_ceiling` with `FIXED_PROMPT_CEILING`.
- `tests/components/vault/test_tools.py`: `_same_fact` matches `original_text`.
- `tests/components/vault/test_vault_cli.py`: every CLI check in the spec (review walk incl. reject flow with `d`/`m`/cancel, `d` merge, orphans first; no-terminal exit 1; script commands; ingest suggestions with and without terminal; remember/memory/forget; prefs; contact).
- `tests/components/vault/test_eval_matcher.py`: unchanged, still passes after the `text.similarity` refactor.
- `tests/test_approvals_cli.py`: patches renamed to `edit_text`.

## Verification

1. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files`.
2. Measure the fixed prompt (printed by the ceiling test), set `FIXED_PROMPT_CEILING` = round up to 50 + 100; update spec and PRD.
3. Live, once, at the end (after `unset LANGSMITH_TRACING LANGSMITH_ENDPOINT LANGSMITH_AGENT_ID LANGSMITH_AGENT_ENVIRONMENT LANGSMITH_API_KEY` for any scratch run): `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval` (all gates incl. `tokens_ok`, total <= 300K) and the manual steps in the spec (review in a temp data dir; `vault remember "Do not propose the interests line."` then ingest the PDF into a fresh dir: no interests fact). Results into `research/notes/2026-12-04_v002_live_eval.md`, table shown to bitbyte.
4. Commit series on branch `feat/vault-v002-review-flow`, e.g. `feat(contracts): Fact v2, MemorySuggestion, IngestReport v3`, `feat(vault): review flow with no silent bullet loss`, `feat(vault): read-only memory and suggest_memory`, `feat(vault): prefs and contact commands`, `docs(vault): V-002 spec, plan, tasks, D46, live eval`.

## Risks

- `MemoryMiddleware` position inside `_apply_custom_middleware`: covered by the prompt test (rule present, stock text absent).
- `FakeChatModel` + `rt.context.user_id` in the namespace factory: covered by the agent prompt test.
- Ceiling growth: the memory template and `suggest_memory` schema; measured, not guessed.
