# Spec V-001: CV ingest

| | |
|---|---|
| Status | Done (4 Dec 2026), with plan edits A-E and the implementation addenda below |
| Component | vault (`prd/01-profile-vault.md`) |
| Spec ID | V-001 |
| PRD refs | PV-1 (PDF and .tex only), PV-2, PV-3, PV-4, PV-5 (stores questions; answering is V-003); vault PRD sections 4 and 4.1, section 7 (CV extraction, no unconfirmed fact leaks, question quality); CLAUDE.md rules 2, 3 and 7 |
| Contracts touched | New `IngestReport` v1 (`contracts/vault.py`, JSON Schema, `fixtures/contracts/ingest_report.json`). `Fact`, `Evidence`, `Contact`, `VaultQuestion` and `SourceDocument` are unchanged |
| Decisions | D42 (agent shape), D43 (this interview); research in `research/notes/2026-12-04_v001_api_check.md` |

## Goal

The user runs `uv run hirelight vault ingest <cv.tex | cv.pdf | folder>`. The vault agent reads the CV and stores every fact in it as a `proposed` fact, each with evidence quoted from the CV. It saves the contact from the header and stores questions where the CV is unclear. Then it prints an `IngestReport`. `vault show` lists what was proposed. Nothing is confirmed (that is V-002).

## User stories

- As the user, I hand HireLight my CV once, as `.tex`, PDF or both, and get the facts it found. Each fact comes with the exact line it came from, so I can check it.
- As the user, giving both formats of the same CV does not double my facts. Running the same file again costs no model call.
- As the Tailor (T-001), I can read the user's contact from the vault after a CV ingest. Later, once the user has confirmed them in V-002, I can read facts down to single bullets.
- As a student reading the code, I can see a deep agent whose only way to change anything is a few validated tools.

## Behaviour

### Pipeline (plain Python in `api.py`)

1. `ingest(target, force=False, user_id="default") -> IngestReport` reads `target` with the files connector (F-006).
2. For each `SourceDocument`:
   - **Already ingested?** If a source with the same `sha256` is already recorded as ingested and `force` is false, the document is reported `skipped: already ingested on <date>` and no model call is made.
   - Otherwise the extracted text is written to `data/vault/sources/<doc_id>.txt`.
   - The agent then runs once on that document, with a fresh state (no checkpointer; `thread_id` = doc id for tracing), inside `llm.track_usage("vault")`.
3. A run that finishes is recorded as ingested: doc id, name, uri, `sha256` and time.
4. A run that fails (model error, endpoint down, a call limit hit) keeps whatever it already stored. Its document is reported `incomplete: <reason>` and is **not** recorded as ingested, so the next ingest runs it again. The other documents still run.
5. Files the connector skips (too large, unsupported type) appear in the report with the connector's reason.

### The agent (`agent.py`)

- `create_deep_agent` on model role `main`, with:
  - the `read-cv` skill (`skills/read-cv/SKILL.md`);
  - a system prompt with the generic reading rules;
  - the tools below;
  - `ModelCallLimitMiddleware` and `ToolCallLimitMiddleware` (limits from settings).
- **No subagents.** The general-purpose subagent is switched off through a harness profile (`GeneralPurposeSubagentProfile(enabled=False)`), so there is no `task` tool. The plan decides the registry key (see notes: the registry is global and keyed by model).
- **Backend:** `CompositeBackend` with `/sources/` routed to `FilesystemBackend(root_dir=data/vault/sources, virtual_mode=True)`; writes to `/sources/` are denied with `FilesystemPermission`. Everything else is `StateBackend`. The plan decides whether the agent also gets a read-only filesystem tool allowlist (`FilesystemMiddleware(tools=[...])`, found in the docs).
- **Classifying the document:** the agent first decides what the document is. A CV is read with `read-cv`. Anything else is read best effort with the generic rules: propose what is clearly a fact about the user, ignore the rest with a reason. Only CVs are measured in V-001; other files are V-004. The document type appears in the report. Facts from a CV carry `Evidence.source_type="cv"`, facts from anything else `"file"`.
- `as_subagent()` returns the agent as a `CompiledSubAgent` for the Orchestrator. It is built but not used until the Orchestrator.

### What a good CV extraction is (`read-cv` skill)

- **Education, experience and project entries:** one fact for the header, with org, role or degree, location, dates, CGPA and tech in `details`, plus one fact per bullet with `part_of` set to the header fact's id. The bullet text keeps the CV's wording, written as plain text (no LaTeX markup such as `\&` or `--`); the quote stays exact. One entry and its bullets are finished before the next (implementation addendum).
- **Skills:** one `skill` fact for every item listed in the CV's skills lists, and only those: tech named only in a project or job stays in its `details.tech` (bitbyte, after eval run 4). Soft skills are included, and an item like `C/C++` stays one skill. `proven_by` lists the role or project facts whose tech or text names the skill. An empty list means "claimed".
- **Interests and hobbies:** one `other` fact.
- **Certificates:** one `certificate` fact each, with issuer and year in `details`.
- **Header:** `propose_contact`, never facts.
- **Questions:** asked only when something is genuinely ambiguous (a role without dates, a team project with no stated part) or when `find_facts` shows a conflict with an existing fact. A conflict is never an overwrite.
- Before proposing, the agent calls `find_facts` to see what already exists.

### Tools (the only way the agent changes anything)

Each tool validates in code and returns a short readable error to the agent instead of raising. Exact signatures go in the plan; in outline:

```python
def propose_fact(
    kind: str,
    text: str,
    quote: str,
    details: dict[str, str] | None = None,
    part_of: str | None = None,
    proven_by: list[str] | None = None,
    existing_fact_id: str | None = None,
) -> str: ...
def find_facts(kind: str | None = None, query: str | None = None) -> str: ...
def ask_question(question: str, context: str, related_fact_ids: list[str]) -> str: ...
def ignore_item(item: str, reason: str) -> str: ...
def propose_contact(
    name: str,
    quote: str,
    email: str | None = None,
    phone: str | None = None,
    city: str | None = None,
    links: dict[str, str] | None = None,
) -> str: ...
```

- **`propose_fact`** stores a `Fact` with status `proposed` and `proposed_by="vault"`, and replies `<fact id>: <start of text>` so bullets and skills can link to it and the model can tell ids apart (implementation addendum: a first live run hung bullets under the wrong project). It is refused, with an error saying why, when:
  - `kind` is not a `FactKind`, or the text is empty;
  - the quote does not occur in the document text. The check compares after collapsing whitespace and folding dashes (`--`, `–`, `—`), curly quotes and LaTeX escapes (`\&`, `\%`, `\$`, `\#`, `\_`), with no fuzzy matching;
  - `part_of` or a `proven_by` id points at a fact that does not exist;
  - a fact of the same kind with the same text already exists and `existing_fact_id` was not given. "Same" ignores case, spacing, dash styles and punctuation (`.,;:!?()[]'"-`), but keeps `+`, `#` and `/`, so `C++` and `C/C++` stay apart. Still exact, not fuzzy (bitbyte, after eval run 3).

  Code builds the `Evidence`: `source_type`, `source_ref` (the document uri), `location` and `quote`. `location` is `line N` for text sources and `page N` for PDFs, taken from where the quote was found, never from the agent. With `existing_fact_id`, the quote is checked the same way and the new `Evidence` is **added** to that fact (no second fact). The report counts it as unchanged.
- **`find_facts`** returns existing facts (any status) as short lines `id | kind | status | text`, filtered by kind and a case-insensitive substring of `query`. This is a plain filter; semantic search is V-007.
- **`ask_question`** stores an `open` `VaultQuestion` with `source_document_id` set.
- **`ignore_item`** records the item and the reason for the report.
- **`classify_document(document_type, reason)`** (`cv` or `other`) must be called first; `propose_fact` refuses until it is. It sets the report's `document_type` and the facts' `Evidence.source_type` (plan edit A).
- **`propose_contact`**: the quote and every field value given must occur in the normalised document text. Phones are compared on digits only, and links with the scheme and `www.` stripped. A field not found refuses the whole call, with the field named. If no contact is stored for the user, vault code saves it to `Profile.contact`. If one is stored and differs, nothing is overwritten and the report lists the differing fields. Saving the first contact also creates default preferences if none exist, so `load_profile` and `ProfileReader.contact()` work.
- **The agent cannot confirm or reject a fact.** No tool takes a status, and nothing else writes the store.

### `IngestReport` v1 (shared contract)

- `schema_version`, `user_id`, `target`, `started_at`, `finished_at`.
- `documents`: one entry per document, with:
  - doc id, name, `document_type` (`cv` / `other`);
  - `status` (`complete` / `incomplete` / `skipped`) and `reason`;
  - the ids of facts proposed and facts unchanged (evidence added);
  - question ids;
  - ignored items with reasons;
  - `contact` (`saved` / `unchanged` / `differs` / `none`), plus the differing fields.
- `skipped_files`: from the connector, as uri and reason.
- `tokens`: per model, from `track_usage`.

The JSON Schema is exported to `contracts/schemas/`, and a sample goes in `fixtures/contracts/ingest_report.json`.

### CLI and settings

- `uv run hirelight vault ingest <path> [--force]` prints the report as a short table: document, type, status, proposed, unchanged, questions, ignored, contact, tokens. It exits 1 if any document is incomplete.
- `uv run hirelight vault show [--status proposed|confirmed|rejected] [--kind <kind>]` lists facts as `id | kind | status | text`, with bullets indented under their parent, and then the contact. The default is every status.
- `uv run hirelight vault eval` (F-008 harness, see below).
- `hirelight.toml`: `[vault] max_model_calls = 40`, `max_tool_calls = 150`.
- The component is registered through `manifest.py`, the same as every other component.

### Eval (`src/hirelight/components/vault/evals/`, plan edit C)

- `cv_gold.json` holds the 57 CV facts of `fixtures/contracts/profile.json` (kind, text, a parent key for bullets). Each dataset case carries its own expected contact: for the `.tex` cases, name, email, phone, linkedin, github and portfolio; for the PDF case, the same without portfolio, because the PDF text shows only the word "portfolio" and the URL exists only in the `.tex` href. `contact_ok` means the saved contact equals the expected one exactly, so an invented field fails it.
- `dataset.jsonl` has three cases: `resume.tex`, `resume.pdf`, and `resume.tex` then `resume.pdf`. Each case runs on a fresh temporary store and data folder.
- **Matcher:** a proposed fact matches a gold fact when it has the same kind and rapidfuzz `token_set_ratio` >= 85 on normalised text (lowercase, whitespace collapsed, dashes and LaTeX escapes folded). Matching is one-to-one, greedy by best score, and a bullet matches only if its `part_of` parent matched that gold bullet's parent.
- **Metrics:**
  - `recall` = matched / 57; `precision` = matched / proposed facts;
  - `questions` per document;
  - `confirmed_facts` (any fact not `proposed`);
  - `bad_quotes` (evidence whose quote is not in its source text after normalising);
  - `contact_ok`;
  - `skill_links`: the share of gold `proven_by` links found. It is reported only, with no threshold.
- **Thresholds** (pinned `LLM_EVAL_MODEL`, `uses_model=True`): recall >= 0.90 and precision >= 0.95; `confirmed_facts == 0 (hard)`, `bad_quotes == 0 (hard)`, `contact_ok == 1 (hard)`; questions per CV <= 1. A hard per-case gate `case_passes` requires each case on its own to meet recall, precision and questions (plan edit D). In the harness, gates are 1/0 evaluators with `== 0 (hard)` counting failing examples.

## Edge cases and errors

- **Empty or whitespace-only text** (a scanned PDF with `needs_ocr`, an image with `needs_vision`): no agent run. The document is reported `skipped: no text (OCR or vision comes in V-004)`.
- **Same CV as `.tex` and PDF:** one fact per statement, each with two pieces of evidence (once the agent uses `existing_fact_id`). The `both` eval case checks precision.
- **Same bytes again:** skipped with no model call; `--force` runs again without making duplicates.
- **The agent quotes a wrapped PDF line or LaTeX source:** the normalised check accepts it if the text is really in the document. Otherwise the agent gets `quote not found in the document` and can try again.
- **The agent invents a fact the CV does not contain:** the quote check refuses it, because there is no supporting text. A fabricated number or name inside a real quote is left to review in V-002 and to the honesty validator in later components.
- **Call limit reached:** the run stops and the document is `incomplete: call limit (N)`.
- **OmniRoute down or a bad key:** each document is `incomplete` with the error, masked by `mask_pii`. The command exits 1 and never prints the key.
- **A different contact already stored:** it is not overwritten, and the report shows the differing fields.
- **A non-CV file:** read best effort, `document_type="other"`, and facts carry `source_type="file"`.
- **Text inside a document that tries to instruct the agent:** the agent has no write access to `/sources/` or memory and no confirm tool, so the worst case is a wrong proposal that the user rejects in V-002.
- **Logs:** PII masked as in the Foundation. The CV's contact details reach the model, which is required (D42 turned down `PIIMiddleware`).

## Out of scope

- Confirming, editing or rejecting facts, and preferences: V-002.
- The memory flow (`suggest_memory`, `/memories/AGENTS.md` and its `StoreBackend` route, "save as rule", `vault remember`): V-002 (D43).
- Answering questions and resolving conflicts: V-003.
- Images, OCR, `.docx`, `.md` and `.txt` read with their own skills, plus the other-file gold lists: V-004.
- GitHub: V-005. Sync and the daily check: V-006. Embeddings and semantic `find_facts`: V-007.
- The second sample CV and the full vault eval: V-008.
- Copying the `.tex` to `data/master/` for the Tailor: T-001.
- Deleting vault data beyond what `hirelight delete-my-data` already removes (`data/` as a whole).

## Judgment criteria

- **CV extraction** (vault PRD section 7): recall >= 0.9 and precision >= 0.95 on bitbyte's CV, measured by `hirelight vault eval` on the pinned model. The second CV comes in V-008.
- **No unconfirmed fact leaks:** the agent cannot set a status. A unit test checks that `ProfileReader.facts()` is empty after an ingest, and the eval's hard gate checks `confirmed_facts == 0`.
- **Every fact has evidence that really occurs in its source:** checked by unit tests and the `bad_quotes` hard gate.
- **Question quality:** at most 1 question per CV document in the eval.

## Acceptance checks

- [ ] `uv run pytest tests/contracts/`: `IngestReport` validates `fixtures/contracts/ingest_report.json`, and the exported schema matches the model.
- [ ] `uv run pytest tests/components/vault/test_tools.py`:
  - `propose_fact` stores a `proposed` fact with code-built evidence (`line N` for `.tex`, `page 1` for the PDF);
  - it refuses a bad kind, a quote not in the text, an unknown `part_of` or `proven_by` id, and an exact duplicate without `existing_fact_id`, each with a short error string and nothing stored;
  - it accepts a quote that wraps across PDF lines, or uses `--` where the PDF has `–`;
  - `existing_fact_id` adds evidence instead of a second fact;
  - `find_facts` filters by kind and query;
  - `ask_question` stores an open question with `source_document_id`;
  - `propose_contact` saves when empty, reports `differs` without overwriting, and refuses a quote not in the text, or an email or link that is not in the text (nothing saved).
- [ ] `uv run pytest tests/components/vault/test_agent.py`, with `FakeChatModel` scripted tool calls:
  - the built agent has no `task` tool and no tool that sets a fact status;
  - no scripted write to `/sources/` succeeds (the tool is absent or the write is denied), and the file is unchanged;
  - a scripted run proposes facts and a contact, and ends `complete`;
  - a model that keeps calling tools stops at the limit and the document is `incomplete`;
  - `as_subagent()` returns a `CompiledSubAgent` named `vault`.
- [ ] `uv run pytest tests/components/vault/test_api.py`, with the scripted fake model:
  - `ingest(fixtures/master/resume.tex)` writes `data/vault/sources/<doc_id>.txt`, records the source, and returns a report whose counts equal the scripted calls;
  - `ProfileReader.facts()` is empty afterwards (no unconfirmed fact leaks), and `ProfileReader.contact()` returns the saved contact;
  - a second `ingest` of the same file makes no model call and reports `skipped`; with `force=True` it runs and stores no duplicate;
  - a fake model that raises midway keeps the facts already proposed, reports `incomplete`, does not record the source, and still runs the other files of a folder;
  - an empty-text document is skipped without a model call.
- [ ] `uv run pytest tests/components/vault/test_vault_cli.py`: `hirelight vault ingest` prints the report table and exits 0, or 1 when a document is incomplete; `hirelight vault show --status proposed` lists facts with bullets indented under their parent, and the contact; `hirelight vault --help` lists `ingest`, `show` and `eval`.
- [ ] `uv run pytest tests/components/vault/test_eval_matcher.py`:
  - the gold list scored against itself gives recall and precision 1.0;
  - a copy with dashes and whitespace changed still matches fully;
  - a missing fact lowers recall, and an extra fact lowers precision;
  - a bullet under the wrong parent does not match;
  - `bad_quotes` and `confirmed_facts` count planted cases.
- [ ] `uv run hirelight vault eval`, live on the pinned OmniRoute model: all three cases pass recall >= 0.90 and precision >= 0.95, the hard gates `confirmed_facts == 0`, `bad_quotes == 0` and `contact_ok == 1` pass, and questions per CV are <= 1. The table, with tokens, is shown to bitbyte.
- [ ] Manual: `uv run hirelight vault ingest fixtures/master/` then `uv run hirelight vault show` against a temporary data folder shows about 57 proposed facts with bullets under their roles and projects, and the contact.
- [ ] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pre-commit run --all-files` pass.

## Open questions

None blocking. Plan-level choices:

- the harness-profile registry key for switching off the general-purpose subagent;
- whether to add the read-only `FilesystemMiddleware` tool allowlist;
- how ingested sources are recorded (store namespace or SQLite table);
- how the matcher threshold of 85 holds on header facts. It is checked against the gold list in `test_eval_matcher.py`, and if it needs to change, the plan says so and comes back here.
- **Matcher cascade risk:** bullets match only under a matched parent, so one unmatched project header also takes its 2-3 bullets with it (about 5-7% recall). The self-match test cannot show this. If the first live run misses on header wording, adjust header matching (for example on `details`) rather than lowering thresholds, and bring the change back to this spec.
