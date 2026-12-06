# Plan V-009: vault gaps

## Context

The spec (`specs/vault/V-009-vault-gaps/spec.md`, D53) was approved when bitbyte asked for this plan. It closes the five gaps from `docs/vault-guide.md` section 14:
1. no export or import (PV-11);
2. `connect github` does not choose repos;
3. reworded duplicate entries;
4. `HIRELIGHT_CONFIG` ignored in `.env`;
5. a missing key gives a traceback.

It also adds `eval --case`, so the live check can run only the planted case.

After approval:
- this plan is copied to `specs/vault/V-009-vault-gaps/plan.md`;
- `tasks.md` is written;
- the spec status changes to Approved.

No new dependencies, no contract change, no LangChain API changes. All the work is plain Python plus one tool-side check.

## Reused code (found while planning)

- **`filing.py`:**
  - `_add_evidence(store, user_id, fact, evidence)`: adds evidence once and skips evidence already there, so a repeated import adds nothing;
  - `_conflict(...)`: one question per differing detail, never asks twice (`conflicts.repeat_of`).
- **`tools.same_fact`**, the `ENTRY_KINDS` constant, and `conflicts.same_entry` and `conflicts._same_org`.
- **`storage`:** `load_profile`, `load_facts`, `get_contact`, `put_contact`, `get_preferences`, `put_preferences`, `put_fact`, and `ProfileReader(store).facts()` for `--confirmed-only`.
- **`lock.vault_lock(data_dir, wait=0)`** and `VaultBusy`; `store.open_vault_store`.
- **`cli._checklist(connector, store, force)`**, plus `starting_ticks`, `load_ticks` and `save_ticks` (`github.py`).
- **`config._validation_reason`** and `ConfigError`. `doctor.check_env_keys` already words missing keys; the new loader follows its style.

## Files and changes

### 1. Export and import: new `src/hirelight/components/vault/backup.py`

The module is plain Python with no model.

**`export_profile(store, *, confirmed_only=False, user_id="default") -> Profile`**
- Builds on `load_profile(store, user_id)`. With no stored contact it raises `ExportError("Nothing to export: no contact is stored yet ...")`.
- With `confirmed_only`, it returns `profile.model_copy(update={"facts": ProfileReader(store, user_id=user_id).facts()})`.

**`ImportCounts(NamedTuple)`** holds:
- `proposed`, `evidence_added`, `questions` and `rejected_skipped`;
- `contact`: "saved", "kept" or "differs: email, ...";
- `preferences`: "set" or "kept".

**`import_profile(path, *, store=None, data_dir=None, user_id="default") -> ImportCounts`**
1. Read and validate `Profile` from the file. A bad file raises `BackupError` with a one-line reason; nothing is stored.
2. Run everything else inside `vault_lock(data_dir)` (wait 0):
   - **Contact:** `put_contact` only if `get_contact` is `None`. Otherwise list the differing fields from the two `model_dump()`s.
   - **Preferences:** `put_preferences` only if `get_preferences` is `None` or equals `Preferences()`.
3. Take facts in two passes: top-level facts (`part_of is None`) first, then children. Skip `rejected` facts.
4. `ids: dict[str, str]` maps a file id to a stored id. `part_of` and `proven_by` go through `ids`, and an id not in `ids` is dropped. A child whose parent was dropped becomes top-level, so it is kept.
5. For each fact, with `live` holding the non-rejected stored facts (kept up to date as facts are written):
   - **Top-level entry kinds:** call `filing._conflict(..., said=f'{path.name} says "{new}"')`. If it returns a question, `ids[old] = stored.id`, so the entry's bullets go under the stored entry, and `questions` is counted.
   - **Otherwise:** `same_fact(live, kind, text, part_of)`. If one exists, `_add_evidence` runs for each evidence item (counted when anything is added), and `ids[old] = same.id`.
   - **Otherwise:** `put_fact` stores a copy with a new id, `status="proposed"`, `original_text=None`, the remapped links, and the evidence and `proposed_by` as they were.

**`filing.py` change.** `_conflict` gains a `said: str` parameter for the clause after "stored ...". `file_proposal` passes its current wording (`f'{component} was told "{new}"'`), so behaviour is unchanged. The option's evidence is the imported fact's first evidence.

**`api.py`** re-exports `export_profile`, `import_profile` and `ImportCounts` as public functions over contracts.

**`cli.py`:**
- **`vault export FILE [--confirmed-only] [--force]`:**
  - Refuses an existing file without `--force`. Creates the parent folder.
  - Writes `profile.model_dump_json(indent=2)`.
  - Prints `Exported N facts (a confirmed, b proposed, c rejected) to FILE` and `This file holds your personal data; keep it out of git.`
  - An `OSError` becomes one line and exit 1.
- **`vault import FILE`:**
  - Prints the summary line from the spec, then `run "vault review"` when `proposed > 0`.
  - `BackupError` and `VaultBusy` become one line and exit 1.

### 2. `vault connect github` (`cli.py`)

- `connect_command` gets `--yes`. After the login line:
  - without `--yes`, it calls `_checklist(connector, store, force=False)`;
  - with `--yes`, it saves `starting_ticks(...)` with `save_ticks`.
- It prints `Saved N repos. Run "vault ingest github" to read them.`
- With 0 listings: `No repos found for <login>.`; nothing is saved. `q` prints `Cancelled: nothing saved.`
- `--yes` and `_checklist` share a small helper that lists and sorts the repos, so neither reads content.
- `ingest github` is unchanged.

### 3. Reworded duplicate entries (`tools.py`)

In `_record`, right after the variant-project check, for `kind in ("experience", "education")`, `part_of is None` and `existing_fact_id is None`:
- `_same_org_entry(kind, details, facts)` returns the one stored, non-rejected, top-level entry of that kind whose `details["org"]` matches by `conflicts._same_org`.
  - It returns `None` when there are zero or two or more, or when the new entry has no org.
  - `_guard` has already run, so a `same_entry` match never gets here.
- Pointers already given are kept in the existing `variant_pointers` set, renamed `pointers` (key `(fact.id, text_key)`), so the same call again goes through.
- The reply is the exact text in spec section 4. `conflicts._same_org` is renamed to `same_org` (public), because `tools.py` uses it now.

### 4. `HIRELIGHT_CONFIG` (`config.py`)

- New `class _ConfigPath(BaseSettings)`: `env_file=".env"`, `extra="ignore"`, `hirelight_config: Path = Path("hirelight.toml")`.
- pydantic-settings already ranks the shell above `.env`.
- `AppSettings.load` becomes `path = path or _ConfigPath().hirelight_config`, with the docstring updated.

### 5. A missing key is one line (`config.py`, `llm.py`)

- `LLMSettings.load()` turns a `ValidationError` into `ConfigError`:
  - missing variables: `missing in .env: LLM_API_KEY, LLM_MODEL (copy .env.example to .env)`;
  - other problems: `.env: <_validation_reason>`.
- `llm.get_chat_model` and `pinned_model` use `settings or LLMSettings.load()`.
- `doctor.py` keeps its own check (it reports instead of raising).

### 6. `eval --case NAME` (`evals/harness.py`)

- **`run_eval(spec, ..., cases=None)`:** after `load_dataset`, keep only examples whose `metadata.case` is in `cases`. An unknown name raises `EvalError("unknown case 'x'. Cases: a, b, ...")`, which the CLI already prints, then exits 1.
- **`add_eval_command`:** gets `--case` (repeatable, `list[str] | None`), passed to `_run_and_print`.
- **Change from the spec:** `--case` together with `--all` is refused ("--case runs one dataset; leave out --all"). This is simpler than filtering each dataset, and the live check needs only the default one. The spec's section 7 last bullet is updated to match.

### Docs

- `prd/01-profile-vault.md`: section 3 commands (`export`, `import`, `connect`); PV-11 met; V-009 row.
- `docs/vault-guide.md`: the command reference, the write-path check (the same-organisation pointer), `HIRELIGHT_CONFIG`, troubleshooting (a missing key), section 14 without the five gaps, and the backup advice.
- `.env.example`: the `HIRELIGHT_CONFIG` comment.
- Live note `research/notes/2026-12-06_v009_live.md` and `SESSION.md` at the end.

## Tests (written first)

### New `tests/components/vault/test_export_import.py`

Uses the fixture profile via `save_profile`.
- Export keeps every fact and status; `--confirmed-only` equals `ProfileReader(...).facts()`.
- Export with no contact raises `ExportError`.
- Import into an empty store:
  - every non-rejected fact is `proposed`, with new ids;
  - `part_of` and `proven_by` are remapped;
  - evidence and `proposed_by` are kept;
  - rejected facts are counted and skipped.
- Importing twice: the second count is 0 proposed and 0 evidence added, and the store is unchanged.
- A clash (stored entry with other dates) opens one question; the entry's bullets go under the stored entry.
- Contact: kept and reported as "differs" when one is stored. Preferences: set only when they are the defaults.
- A bad file (not JSON, broken links) stores nothing.
- Round trip: export, import into a fresh store, confirm all; the texts, kinds and links match the original.
- Import while the lock is held raises `VaultBusy`.

### `tests/components/vault/test_vault_cli.py`

- `vault export`:
  - prints its summary line;
  - refuses an existing file without `--force`;
  - writes with `--force`.
- `vault import` prints its summary and the review hint.
- `vault connect github --yes` saves the starting ticks (replayed listing) and reads no repo (the fake connector records no `fetch`). The interactive connect flips a tick and saves.
- `vault ingest github --yes` afterwards reads exactly the saved ticks.
- `connect github` with 0 repos saves nothing.

### `tests/components/vault/test_conflicts.py`

- A reworded role at the same org gets the pointer once.
- The repeat call stores it.
- `existing_fact_id` adds evidence.
- A different org gets no pointer.
- Two stored entries at the org give no pointer.
- Education with a reworded degree gets the pointer.
- The existing variant tests still pass after the rename.

### `tests/test_config.py`

- `HIRELIGHT_CONFIG` in `.env` (`isolated` fixture) picks the file.
- The shell value wins over `.env`.

### `tests/test_llm.py`

- `get_chat_model()` with no `LLM_MODEL` raises `ConfigError` naming `LLM_MODEL`.
- `pinned_model()` likewise.
- In `test_vault_cli.py`: `vault ingest <file>` with no keys prints one line and exits 1 (no `Traceback` in the output).

### `tests/evals/test_harness.py` and `test_eval_cli.py`

- `cases=["b"]` runs only the "b" examples.
- An unknown case raises `EvalError` listing the cases.
- The CLI `--case` exits 1 on an unknown case.
- `--case` together with `--all` is refused.

## Tasks (order for `tasks.md`)

1. Config and keys: `_ConfigPath` and `LLMSettings.load`, with their tests.
2. Harness `--case`, with its tests.
3. Same-organisation pointer, with its tests.
4. `backup.py`: export and import, with its tests (the `filing._conflict` `said=` refactor included).
5. CLI: `export`, `import` and `connect github`, with their tests.
6. Docs: PRD, guide (and the PDF build check) and `.env.example`; the spec's `--case`/`--all` line.
7. Offline verify: `uv run pytest`, `ruff check`, `ruff format --check`, `pre-commit run --all-files`. Then commit.
8. Live, in the background, with `LANGSMITH_*` unset and Ollama up:
   - `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval --case "tex then conflicts"` (3 runs, about 270K tokens);
   - one smoke ingest of `fixtures/master/resume.tex` into a scratch data folder, scored with `matcher.scores` against `cv_gold.json`.

   Then the live note, report and commit.
9. Handoff: `SESSION.md`.

## Verification

- Offline: the commands in task 7. Every spec acceptance check maps to a test above.
- Live: `conflicts_found` >= 0.9 over the 3 runs, `no_overwrite` 0, `no_duplicate_of_option` 0, no second experience or education entry in the saved outputs; the smoke ingest gives recall and precision of 1.00 as in V-008.
- Manual check: `vault export` then `vault import` on a scratch data folder, to see the CLI output once.

## Risks

- The same-organisation pointer costs one extra tool call when the CV itself has two roles at one organisation (your PUCIT TA roles). That is bounded: the repeat call goes through. The smoke ingest measures its token cost.
- An import puts the backup's entries through the duplicate and conflict rules, not the agent. A reworded entry in the file (different role wording) comes in as a new proposal, which review shows. This is acceptable because nothing is confirmed.

## Changes during implementation

- **Same-organisation pointer:** no pointer for an entry this run stored (one CV listing two roles at one organisation), and none for an exact repeat (`conflicts.same_entry` matches), which `_guard` lets through when no detail differs (found by `test_repeated_entry_adds_evidence_instead_of_facts`).
- **`propose_entry` needs `details.org` and `details.role`** (education: `org` and `degree`), checked in `_record` after the classify and quote checks (live run 2 stored a TA entry with only `dates`; bitbyte decided). `propose_fact` is not checked (a `shortcut:` comment).
- **Scorer fix:** `spec._planted` matches in two passes: questions citing the target itself first, then the entry-to-bullet match. The greedy single pass let an entry's dates conflict take a bullet's question asked before it, so 3 of 6 V-009 runs (and one V-008 run) showed a miss the agent did not make. Re-scored from saved outputs: 24/24 (bitbyte decided; no rerun).
- **`filing._conflict` and `_add_evidence`** became `conflict_question` (with `source=`) and `add_evidence`, since `backup.py` uses them.
