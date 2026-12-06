# Plan V-004: Any file

Spec: `specs/vault/V-004-any-file/spec.md` (approved 4 Dec 2026). Decision: D48 with its addendum. After approval, this plan is copied to `specs/vault/V-004-any-file/plan.md`, and `tasks.md` is written next to it.

## Context

The vault reads CVs and plain notes today. An image is skipped ("no text"), every document is typed only `cv` or `other`, and nothing checks whose document it is. V-004 lets the user hand in certificates (PDF or photo), transcripts, project write-ups and notes. Each file gets a type, the kinds of facts it holds with checked evidence, and "ignored, because..." lines for the rest. That includes whole documents issued to someone else.

**Branch:** `feat/vault-v004-any-file`, cut from `feat/vault-v003-questions` (V-003 is not merged; V-004 builds on its guard). It gets one commit series, starting with the spec docs (spec, plan, tasks, D48, notes, RESOURCES, PRD).

## Contracts (version bumps)

- `IngestReport` v3 -> v4 (`contracts/vault.py`):
  - `DocumentResult.document_type: DocumentType | None` with `DocumentType = Literal["cv", "certificate", "transcript", "project_doc", "notes", "other"]`, defined once in `contracts/vault.py`. `tools.py` imports it from there, so no private copy exists (CLAUDE.md section 8).
  - `SchemaVersion4` goes in `contracts/base.py`.
  - A `model_validator(mode="before")` `_upgrade_v3` reads v3 as v4, the same pattern as `Fact._upgrade_v1` in `contracts/profile.py`.
- Regenerate `contracts/schemas/ingest_report.schema.json` (`write_schemas`), and set `schema_version: 4` in `fixtures/contracts/ingest_report.json`.
- Unchanged: `Fact` v2, `Evidence` v1, `SourceDocument` v1 (new metadata keys only), `VaultQuestion` v2, `Contact` v1.

## Files and functions

### Foundation

- `config.py` `LLMSettings`: add `llm_model_vision: str | None = None`.
- `llm.py`:
  - `Role` gains `"vision"`;
  - `model_name_for` adds one branch: for `vision`, `eval or llm_model_vision or llm_model_main or llm_model`;
  - the docstrings name the role.
- `.env.example`: `# LLM_MODEL_VISION=cx/gpt-5.6-luna` under the per-role lines, with the comment "(default: the main model)".
- `doctor.py` `check_env_keys`: the ok detail becomes `LLM_MODEL and LLM_API_KEY set; vision model: <model_name_for("vision", settings)>`.
- `evals/harness.py` `add_eval_command(app, spec, extra: dict[str, EvalSpec] | None = None)`:
  - adds a `--dataset` option (default `None` = `spec`);
  - an unknown name prints `Unknown dataset 'x'. Choose from: files` to stderr and exits 1;
  - no other harness change.
- `connectors/files.py`: `_read_text`, `_read_pdf` and `_read_docx` return text with `"\x00"` removed. This is one helper `_clean(text)` applied in `FilesConnector._document` after extraction.
- `CLAUDE.md` section 6: the roles become `main`, `cheap`, `judge`, `vision`.

### Quote check: `components/vault/text.py`

- `find_quote`: after the normal search fails, run a second search over the folded haystack with spaces removed. Build an index list of the non-space characters from the existing `_normalise_with_map` output, so the result maps back through `origin`. The needle has its spaces removed too. If the needle is empty after that, return `None`.
- `location`: `vision transcript, line N` when `document.metadata.get("transcribed_by")`, else the current behaviour.

### Guard: `components/vault/conflicts.py`

- `same_cgpa(a, b)`: compares the first number of each value with `re.findall(r"\d+(?:\.\d+)?")`, and also the second numbers when both give one (the scale). It is registered in `_EQUAL["cgpa"]`.

### Images: `components/vault/vision.py` (new)

- `TRANSCRIBE_PROMPT`: every printed word, line by line, in reading order; nothing added, inferred or corrected; `[unreadable]` for illegible parts; exactly `NO TEXT` when there is none.
- `transcribe(data, media_type, model, callbacks=None) -> str | None`:
  - one `model.invoke([HumanMessage(content_blocks=[{"type": "text", ...}, {"type": "image", "base64": ..., "mime_type": media_type}])], config={"callbacks": callbacks})`;
  - returns `reply.text.strip()`, or `None` when that is empty, is `NO TEXT`, or holds only `[unreadable]` markers and whitespace.

### Pipeline: `components/vault/api.py`

- `ingest(..., vision_model: BaseChatModel | None = None)`. The vision model is built lazily: `_ingest_one` gets a `vision: Callable[[], BaseChatModel]` that caches `vision_model or get_chat_model("vision")`, so a folder without images never builds one.
- `_ingest_one` order:
  1. already ingested (sha256), unless `force`;
  2. `needs_vision`: `_transcribed(document, folder, vision, counter)` returns the new document or a skip or incomplete `DocumentResult`;
  3. empty text with `needs_ocr`: skip with the new scanned-PDF reason; any other empty text: skip with "no text";
  4. write `<doc_id>.txt`; start the `VaultRun`;
  5. `empty_pages` in the metadata adds the `pages ...` `IgnoredItem` to `run.result`;
  6. the agent invoke, as now.
- `_transcribed`:
  - re-reads `Path(document.uri).read_bytes()` and compares its sha256 with the metadata ("file changed since it was read; ingest it again");
  - calls `vision.transcribe` with the run's `RunCounter` in `callbacks`; an exception gives an incomplete result with the masked first error line;
  - `None` skips with "no readable text in the image";
  - otherwise copies the image to `folder / f"{doc_id}{suffix}"` and returns `document.model_copy(update={"text": transcript, "metadata": {..., "transcribed_by": getattr(model, "model_name", "")}})`.
- The `RunCounter` is created before the transcription, so the vision call counts in `_count`. `_record_source` is unchanged; it runs only when complete.

### Agent: `components/vault/agent.py`

- `SYSTEM_PROMPT` step 1 as in spec section 6.
- `task_message`: for a document with `transcribed_by`, the first sentence reads "Below is the text a vision model transcribed from the image /sources/<id><suffix> (<name>); /sources/<id>.txt holds the same text." The rest is unchanged.

### Tools: `components/vault/tools.py`

- `DocumentType` is imported from contracts.
- `VaultRun` gains `not_users: bool = False`.
- `VaultRun.classify(document_type, reason, holder_name=None)`:
  - type check;
  - for `certificate` and `transcript`, `holder_name` is required;
  - `_holder_match(holder, stored)` returns `"user" | "partial" | "other" | "unknown"`. It compares word sets: casefold, split on `[\s.,-]+`, drop single letters and `mr ms mrs dr`; "user" when one set is a subset of the other;
  - the replies follow the spec table. `"other"` sets `not_users`, appends the whole-document `IgnoredItem`, and replies "finish now".
- `_record`, `propose_skills` and `propose_contact` start with `if self.not_users: return NOT_USERS`. `propose_entry` goes through `_record`, so it is refused too.
- The `classify_document` tool gains `holder_name: str | None = None`, with one docstring line per type and one for `holder_name`.

### Skills

- `skills/read-certificate/SKILL.md` and `skills/read-document/SKILL.md`, as in spec section 6. Front matter is `name` plus `description`, as in `read-cv`, kept short because descriptions are resent every turn. The certificate example is "Introduction to Cloud Computing - IBM/edX (2024)", not the gold text.

### Eval: `components/vault/evals/`

- `files_dataset.jsonl`: 7 cases (spec section 9), with `inputs.file` and `outputs.expect`.
- `files_spec.py`:
  - `seed(store)`: `save_profile(store, Profile)` from `fixtures/contracts/profile.json`, with every fact's status set to `proposed` (reuses `storage.save_profile`);
  - `target(inputs)`: seed, snapshot, one `ingest`. It returns facts, snapshot, questions, documents and sources (`<doc_id>.txt` read back from the temp sources folder, so quotes are checked against the transcript), plus `new_fact_ids`;
  - evaluators `type_ok`, `kinds_ok`, `key_facts`, `unchanged_ok`, `no_trap`, `ignored_ok`, `unneeded_questions`, `tokens_ok`, and `case_tokens`. `case_tokens` scores each case's tokens (in + out). The harness averages normal thresholds over the cases, so the dataset total is enforced as `case_tokens <= total / 7` on that mean. There is no harness change;
  - it reuses `no_confirmed_facts`, `quotes_ok` and `no_overwrite` from `spec.py`;
  - `FILES_SPEC = EvalSpec(component="vault-files", ...)`, so reports and LangSmith datasets do not collide with the CV eval;
  - `TOKEN_BUDGETS` has placeholders until bitbyte approves the measured numbers.
- `cli.py`: `add_eval_command(app, SPEC, extra={"files": FILES_SPEC})`.
- `samples/` (new): `README.md` (written by Claude; which details are made up), `notes.md`, `lecture_notes.md`, `project_doc.docx` (made with python-docx by a scratch script; the script is not committed).
- `planted/other_certificate.txt`, plus a new row in `planted/README.md`.
- `fixtures/master/certificate_linux_sql.png`, rendered with `magick -density 150 ... -flatten` (spec section 8).

### PRD

- After the live runs: the budgets and the fixed-prompt measurement go in section 4.1 Limits, and the spec status and outcome in D48.

## Changes during implementation

- The PNG was rendered at density 120 with 64 colours (413 KB), because density 150 gave 593 KB, over pre-commit's 500 KB limit.
- `unchanged_ok` accepts this file's evidence on the entry or on a bullet under it: the agent adds restated bullets as evidence to the bullets.
- A gold fact may require `part_of` (the project write-up's new bullets go under `fact_proj02`).
- New gates: `transcript_ok` (an image's quotes cite the vision transcript) and `ignored_contains` (the "issued to Ayesha Khan" line).
- `key_facts` scores 1.0 for a case with no key facts.
- The fixed prompt measured 4,499 tokens, so the ceiling is 4,600.
- Skill wording fixed after the manual runs (see the live-eval note).
- Budgets were raised after the first eval run (bitbyte; D48 outcome).

## Dependencies

None new. python-docx, pypdf and rapidfuzz are already installed. ImageMagick and Ghostscript are used once on the host to make a fixture, and are not project dependencies.

## Tests (fake models, `InMemoryStore`, no network, conftest fixtures only)

- `tests/contracts/test_models.py`: v3 report loads as v4; a bad `document_type` is rejected. `test_fixtures.py` and `test_schemas.py` pass after the regeneration.
- `tests/test_llm.py`:
  - the vision resolution order (4 cases);
  - `get_chat_model("vision")` builds;
  - the unknown-role message now lists `main, cheap, judge, vision` (update line 57).
- `tests/test_config.py`: `LLM_MODEL_VISION` read from the environment.
- `tests/test_doctor.py`: the env check detail names the vision model and not the key value.
- `tests/connectors/test_files.py`: NUL removed from text, PDF and `.docx`; images unchanged.
- `tests/components/vault/test_text.py`:
  - the fallback cases ("J un  12,  2025", "C ou r ser a"), with the right line;
  - a wrong character is refused; an all-space quote is refused;
  - `location` for a transcribed document.
- `tests/components/vault/test_conflicts.py`: `same_cgpa` cases; a transcript entry with `existing_fact_id` and `cgpa` "3.71" adds evidence and asks nothing.
- `tests/components/vault/test_vision.py` (new): the cases in the spec's acceptance list. It uses a `RecordingModel`-style fake (new fixture `vision_model` in the vault conftest) that records the message it got and returns scripted text; images come from `tmp_path` files with fixed bytes.
- `tests/components/vault/test_api.py`: scanned and partly scanned PDFs (a `SourceDocument` built by hand through a patched connector fetch, or a fixture helper).
- `tests/components/vault/test_tools.py`: the `classify` table, the refusals after `"other"`, no contact stored, and the `source_type` rule.
- `tests/components/vault/test_agent.py`:
  - skill listing (4 names);
  - `classify_document` schema;
  - the task message for a transcribed document;
  - someone else's certificate end to end;
  - fixed-prompt ceiling re-measured and re-set (`FIXED_PROMPT_CEILING`).
- `tests/evals/test_eval_cli.py`: `--dataset files` runs the extra spec (dummy manifest with two specs), no flag runs the main one, an unknown name exits 1.
- `tests/components/vault/test_files_eval_spec.py` (new): every gate passes and fails on hand-made outputs; `seed` stores 57 proposed facts with their ids and the contact.

## Verification

1. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files`.
2. Manual live runs, each in a seeded temp data folder (a scratch script calling `files_spec.seed` and then `api.ingest`; the LANGSMITH_* variables unset; `LLM_MODEL_MAIN=cx/gpt-5.6-luna`):
   - one ingest of each of the 7 files;
   - per file: tokens, calls, type, facts, questions and ignore lines go to `research/notes/2026-12-04_v004_live_eval.md`;
   - **stop:** the budget numbers go to bitbyte for approval.
3. `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval --dataset files`, then `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval`. Both tables go to bitbyte and are saved in the note.
4. Commit series on `feat/vault-v004-any-file` (no `.env`, no `data/`), then the handoff (overwrite `research/SESSION.md`) and the prompt to clear the session.

## Risks

- **The fixed prompt grows.** That is accepted by the reset rule. If it grows a lot (over about 300 tokens), the skill descriptions get shortened first.
- **The vision model rewords the text.** Quotes are checked against the transcript, not the image, so a mistranscribed word becomes a wrong fact the user must catch in review. The evidence location and the kept image make that visible.
- **The rendered PNG is clean.** It is easier than a phone photo, so the image case measures the path, not hard vision.
- **The agent passes the session years as dates anyway.** The guard then files one dates question. That counts against `unneeded_questions` (<= 1), so the case still passes; repeated runs are V-008.
- **`token_set_ratio` on short gold texts.** The skill traps are typed by kind. Key facts with short texts ("Figma") match any skill containing that word, which is acceptable for skills.
