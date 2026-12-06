# Spec V-009: Vault gaps (export and import, connect, duplicate entries, config, missing keys)

| | |
|---|---|
| Status | Done (6 Dec 2026) |
| Component | vault (`prd/01-profile-vault.md`) |
| Spec ID | V-009 |
| PRD refs | Vault PRD section 3 (`vault export`, `vault connect github`), PV-11 (export and import), section 4 (conflict handling) |
| Contracts touched | None (`Profile` v1 is the export format) |
| Foundation touched | `config.py` (`HIRELIGHT_CONFIG` from `.env`; `LLMSettings.load`), `llm.py` (`get_chat_model` raises `ConfigError`), `evals/harness.py` (`--case` filter) |
| Decisions | D53 (this interview); D43 (contact never overwritten), D45 (same text adds evidence), D47 (clashes become questions), D49 (GitHub checklist), D52 part G (the variant-project pointer) |

## Goal

The five gaps that `docs/vault-guide.md` lists in section 14 are closed:
- you can back up and restore your vault (`vault export`, `vault import`);
- `vault connect github` chooses repos, as the PRD says;
- a reworded repeat of a stored job or degree no longer becomes a second entry silently;
- `HIRELIGHT_CONFIG` works from `.env`;
- a missing key gives a one-line error.

## User stories

- As the user, I want `vault export backup.json` to save everything the vault knows, and `vault import backup.json` to bring it back as proposals I review, so a lost `data/` folder is not a lost profile and no file can confirm facts for me.
- As the user, I want `vault connect github` to let me pick my repos once, so `vault ingest github` starts from my choice.
- As the user, I want a note that says "Programming Fundamentals Teacher at Al-Hadi" to be recognised as my stored Al-Hadi job, not stored as a second job.
- As the user, I want `HIRELIGHT_CONFIG` in `.env` to work like every other setting.
- As the user without a `.env`, I want "LLM_MODEL is not set: copy .env.example to .env" and not a traceback.

## Behaviour

### 1. `vault export <file> [--confirmed-only]`

- Writes one `Profile` (contract v1) as indented JSON:
  - `contact`;
  - `preferences`;
  - every fact (proposed, confirmed and rejected) with its status, evidence, `original_text` and `proposed_by`.
- `--confirmed-only` writes what other components see instead: `ProfileReader`'s facts (confirmed, under a confirmed parent, `proven_by` cut to confirmed ids).
- The file must not exist unless `--force`. Its parent folder is created.
- With no contact stored, export refuses: `Nothing to export: no contact is stored yet (ingest your CV or run "vault contact")`. `Profile.contact` is required.
- It prints: `Exported 57 facts (57 confirmed, 0 proposed, 0 rejected) to backup.json`.
- No model, no network.
- The file holds personal data. The command says so in one line, and the guide tells you to keep it out of git.

### 2. `vault import <file>`

Plain Python under the vault lock (wait 0, like the other vault runs), no model.

1. The file must parse as a `Profile` (contract v1). Otherwise it fails with a one-line reason (`ConfigError`-style; exit 1; nothing stored).
2. **Contact:** saved only when none is stored. A different stored contact is reported (`contact differs: email`), never overwritten (D43).
3. **Preferences:** saved only when the stored preferences are the defaults (`Preferences()`). Otherwise kept, and reported as `preferences kept`.
4. **Facts:** facts with status `rejected` are skipped and counted. The rest are taken in order: entries and skills first, then bullets.
   - Each gets a new id. `part_of` and `proven_by` are remapped to the new ids; a link to a skipped or unknown fact is dropped.
   - Status is always `proposed`, and `proposed_by` is kept. `original_text` is cleared and the text kept: the user's edited wording comes in as the proposal.
   - Evidence is kept as in the file.
   - The vault rules apply in code, the same ones `file_proposal` uses (D51):
     - the same text as a stored fact of the same kind and parent adds the file's evidence to it (D45);
     - an entry code sees as the same as a stored one, with a different detail, opens a conflict question (D47), and its bullets go under the stored entry;
     - otherwise the fact is stored as `proposed`.
5. **Summary:** `Imported from backup.json: 57 proposed, 0 evidence added, 0 questions, 0 rejected skipped; contact saved; preferences set`. Then it prints `run "vault review"` when something was proposed.

Importing the same file twice adds nothing the second time (every fact has the same text), except evidence that is already there and is not added again.

### 3. `vault connect github`

- Checks the login as today (`GitHub login: <name>`, token source).
- Lists the repos and shows the same checklist as `vault ingest github`, starting from the saved ticks (D49: at first, public non-forks are ticked; forks are never listed as tickable).
- Saves the confirmed ticks with `save_ticks`.
- It reads no repo content and calls no model. It prints `Saved N repos. Run "vault ingest github" to read them.`
- `--yes` keeps the starting ticks without prompting. This is for scripts and tests.
- `vault ingest github` is unchanged: it shows the checklist pre-ticked from the saved ticks, and `--yes` uses them as they are.

### 4. Reworded duplicate entries: a pointer (`tools.py`)

- In `_record`, for a new top-level `experience` or `education` entry with no `existing_fact_id`:
  - if exactly one stored, non-rejected entry of the same kind has the same organisation (`conflicts._same_org`, fuzzy >= 85, as today);
  - and `same_entry` did not match it (the role or degree wording differs);
  - then code refuses the entry once with:
    `Error: this looks like <id> ("<text 60>"), a stored <kind> at the same organisation. If it is the same <role|degree> worded differently, pass existing_fact_id=<id> to add evidence, or call ask_question if a detail differs. If it is a different <role|degree>, call propose_entry again unchanged.`
- The same call again goes through: the run remembers the pointer, as D52 part G does. So your two PUCIT TA roles can both be stored.
- An entry this run stored is never pointed at: one document listing two roles at one organisation (the PUCIT TA roles in the CV) is not a repeat, and pointing would only cost a tool call (found in implementation).
- Code never merges.

### 5. `HIRELIGHT_CONFIG` from `.env` (`config.py`)

- `AppSettings.load(path=None)` takes the path from the argument, else the shell's `HIRELIGHT_CONFIG`, else `HIRELIGHT_CONFIG` in `.env`, else `./hirelight.toml`.
- The `.env` value is read by a two-line pydantic-settings class with `env_file=".env"`, like `StorageSettings`.

### 6. A missing key is one line (`config.py`, `llm.py`)

- `LLMSettings.load()` turns a `ValidationError` into `ConfigError`. Example: `LLM_MODEL and LLM_API_KEY must be set in .env (copy .env.example to .env); missing: LLM_MODEL`.
- `get_chat_model` (when no settings are passed) and `pinned_model` use it.
- Every CLI command already catches `ConfigError` and prints it, so the traceback goes away everywhere a model is built.

### 7. `--case` filter on `eval` (`evals/harness.py`)

- `hirelight <component> eval --case NAME` runs only the dataset lines whose `metadata.case` is `NAME`. It may be given more than once.
- An unknown name lists the known ones and exits 1.
- `run_eval(spec, cases=...)` filters the examples after `load_dataset`.
- `--case` together with `--all` is refused ("--case runs one dataset; leave out --all"): the live check needs only the default dataset (plan, section 6).

## Edge cases and errors

- **Export to an existing file:** refused without `--force`.
- **Export to an unwritable path:** one-line error, exit 1.
- **Import of a file that is not a `Profile`:** for example JSON from another tool, or a `Profile` whose links are broken. One line, exit 1, nothing stored. The `Profile` validator already checks links.
- **Import while a run holds the lock:** `VaultBusy` message, exit 1.
- **Import of a fact whose `part_of` is a rejected entry in the file:** the entry is skipped, so the bullet comes in as top-level. Code keeps it rather than losing it. It is shown as an orphan in review, as today.
- **`connect github` with no token:** the existing `ConnectorError` message.
- **`connect github` with 0 repos:** prints `No repos found for <login>.` and saves nothing.
- **Pointer with two stored entries at the same organisation:** no pointer (code never guesses), as `same_entry` does.
- **`HIRELIGHT_CONFIG` in `.env` pointing at a missing file:** defaults, as for the shell variable today.

## Out of scope

- An `import` evidence source type (D53: no contract change).
- Importing other formats (LinkedIn export, JSON Resume): PV-12, a later spec.
- Merging duplicate entries automatically.
- Running the full CV, files or GitHub datasets again (D53 answer 6).

## Judgment criteria

No PRD threshold changes. PV-11 becomes met. The pointer must not lower conflict detection: the planted case still finds >= 0.9 of its conflicts over 3 runs, with no overwrite and no duplicate entries.

## Acceptance checks

Offline:

- [ ] `uv run pytest tests/components/vault/test_export_import.py`:
  - export writes a valid `Profile` with every fact and status, and `--confirmed-only` equals the `ProfileReader` view;
  - export refuses an existing file without `--force`, and refuses when no contact is stored;
  - import into an empty vault stores every non-rejected fact as `proposed`, with remapped `part_of` and `proven_by` and the evidence kept;
  - importing twice adds nothing new;
  - a clash opens a question;
  - the contact is never overwritten, and preferences are set only when they are the defaults;
  - a bad file stores nothing;
  - a round trip (export, then import into a fresh store, then confirm all) gives the same texts and links.
- [ ] `uv run pytest tests/components/vault/test_vault_cli.py`:
  - `vault export` and `vault import` print their summaries;
  - `vault connect github --yes` saves the ticks with a replayed listing and reads no repo;
  - `vault ingest github` then starts from them.
- [ ] `uv run pytest tests/components/vault/test_conflicts.py`:
  - a new experience at the same organisation with a reworded role gets the pointer once;
  - the repeated call stores it;
  - `existing_fact_id` adds evidence;
  - a different organisation gets no pointer;
  - two stored entries at the organisation give no pointer.
- [ ] `uv run pytest tests/test_config.py`:
  - `HIRELIGHT_CONFIG` in `.env` is used;
  - the shell value wins over `.env`.
- [ ] `uv run pytest tests/test_llm.py`:
  - `get_chat_model()` with no `LLM_MODEL` raises `ConfigError` naming the missing variable;
  - `vault ingest` without a `.env` prints one line and exits 1, with no traceback.
- [ ] `uv run pytest tests/evals/`:
  - `--case` runs only the named lines;
  - an unknown case lists the names and exits 1.
- [ ] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `pre-commit run --all-files`.
- [ ] `docs/vault-guide.md` and `prd/01-profile-vault.md` describe the new commands. Guide section 14 drops the five gaps, and the PDF still builds with the pandoc command in the guide.

Live (end of the spec only; `LANGSMITH_*` unset; Ollama up; pinned `cx/gpt-5.6-luna`):

- [ ] `uv run hirelight vault eval --case "tex then conflicts"` (3 runs): `conflicts_found` >= 0.9 over the runs, `no_overwrite` 0, `no_duplicate_of_option` 0. No duplicate experience or education entry: checked in the saved outputs, and the result written in the live note.
- [ ] One smoke ingest of `fixtures/master/resume.tex` into a scratch data folder: recall and precision as in V-008 (no regression from the pointer), and its token count.

## Open questions

- None.
