# Plan V-003: Conflicts, questions and answers

## Context

After V-002 the vault can propose, review and remember rules, but `ask_question` only files free-text questions that nothing answers. A document that contradicts a stored fact either becomes a second entry (format drift, D45) or is passed over silently. V-003 (spec `specs/vault/V-003-questions/spec.md`, approved; D47) adds:

- a code guard for same-entry clashes it can check;
- a `conflict-check` skill for clashes only meaning can tell;
- questions with options, stored once and never re-asked;
- answering in plain Python (`vault questions`, `answer`, `dismiss`), so answers change facts;
- "save as rule" after an answer.

Versions checked: deepagents 0.7.44, langchain 1.5.2, langchain-core 1.9.0, langgraph 1.2.25 (notes/2026-12-04_v003_api_check). No new LangChain API is used.

**Agent shape:** the deep agent is unchanged (D42). New pieces:

- the guard and the repeat check are plain Python inside the tools' write path;
- answering is plain Python, with no model call (D47);
- the agent's only changes are the `ask_question` schema and one new skill.

## Contracts (version bumps)

| Contract | Change | Files |
|---|---|---|
| `VaultQuestion` v1 -> v2 | adds `kind`, `field`, `options: list[QuestionOption]`, `chosen_option`, `dismiss_reason`. `_upgrade_v1` before-validator (1 -> 2, as `Fact._upgrade_v1`). The status validator is extended (spec section 1): open, answered or dismissed; `chosen_option` in range; a conflict has >= 2 options | `contracts/profile.py` |
| `QuestionOption` (new, nested only) | `label`, `fact_id`, `text`, `details`, `evidence` | `contracts/profile.py`, exported in `__all__` (not in `CONTRACTS`: it has no fixture of its own) |
| others | unchanged (`IngestReport` v3, `Fact` v2, `Profile` v1, `MemorySuggestion` v1) | |

Then run `uv run python -m hirelight.contracts.export`. The fixture `fixtures/contracts/vault_question.json` becomes v2: `kind: "ambiguity"`, the existing Al-Hadi months question, `field: null`, `options: []`, `chosen_option: null`, `dismiss_reason: null`.

## Files and functions

### Guard and repeat rules: `components/vault/conflicts.py` (new, pure functions, no store)

Kept out of `tools.py`, which is 22K already. `tools.py` imports it; it imports only `text` and `contracts`, so there is no cycle.

- `COMPARED = {"experience": ("dates",), "education": ("dates", "cgpa"), "project": ("dates", "link")}`.
- `same_date(a, b) -> bool`: `same_text` after a regex cuts month names to three letters (`march` -> `mar`, `sept` -> `sep`) and maps `present|current|now|ongoing` to `present`.
- `project_name(fact_or_details, text) -> str`: `details["name"]`, else the text before `" project"`.
- `same_entry(kind, text, details, entries) -> Fact | None`: candidates are the stored entries of that kind that are not rejected (`part_of is None`).
  - experience: `org` matches (`same_text` or `similarity >= SIMILAR`) and `role` is `same_text`;
  - education: `org` matches as above and `degree` is `same_text`;
  - project: the names are `same_text`.
  - Returns the single match, or `None` when there is no match or more than one.
- `differing(kind, stored: dict, new: dict) -> list[tuple[str, str, str]]`: (field, stored value, new value) for each compared field where both sides have a value and they differ. Dates use `same_date`, the other fields `same_text`.
- `keep_option(fact) -> QuestionOption`: option 0, built from the stored text and details, with `evidence=None` and label `<text> (stored, <first evidence location or source_ref>)`.
- `repeat_of(question, stored: list[VaultQuestion]) -> VaultQuestion | None`: the spec section 2 rule. It compares the same related set plus (`same_text` of the question text) or (`kind == "conflict"`, same `field`, same set of new-option texts, `same_text` pairwise).
- `is_stale(question, facts: dict[str, Fact]) -> bool`: a related fact is missing or rejected, or (for a conflict) the fact's text or details differ from option 0's. Here, not in `questions.py`, because both the CLI listing and `answer` use it.

### Write path: `components/vault/tools.py`

- `@dataclass class Conflict: stored: Fact; reply: str`. `_record` returns `tuple[Fact, bool] | Conflict | str`.
- `VaultRun` gains `option_texts: dict[str, str] = field(default_factory=dict)`: option text -> question id, for questions filed in this run (spec section 4).
- **In `_record`**, after the evidence check and `facts = self._all_facts()`, and before the `existing_fact_id` and `_same_fact` branches:
  1. if `kind in ENTRY_KINDS` and `part_of is None`, call `self._guard(...)`:
     - the match is `facts[existing_fact_id]` when it is a live entry of the same kind, else `conflicts.same_entry`;
     - if `conflicts.differing` is not empty, file one question per field (`_file_question`) and return `Conflict(stored=match, reply=...)`;
     - a repeat still returns a `Conflict`, whose reply is the "Already asked" line;
  2. if the text is `same_text` as a key of `option_texts`, return `Error: already in question <qid>; the user will choose.`
- `propose_entry`: on a `Conflict`, append its reply and record the bullets with `part_of=conflict.stored.id` (normal path). `propose_fact`: a `Conflict` returns its reply. `propose_skills`: skills never conflict; it uses `_record` unchanged.
- `_file_question(question: VaultQuestion) -> str`:
  - `repeat_of` against `load_questions(self.store, self.user_id)`; a repeat returns `Already asked (<id>, <status>); nothing stored.`
  - otherwise `put_question`, append to `result.questions`, record the non-zero option texts in `option_texts`, and return the id.
- `_option(fact, text, details, evidence) -> QuestionOption`, with the label `<text> (<document name>, <location>)`.
- `ask_question(question, context, related_fact_ids, kind, options)`. `NewValue(BaseModel)` has `fact_id`, `text`, `quote`, `details | None`. It checks and refuses as spec section 2 says, plus one clarification: **every option names the same fact** (option 0 is built for one fact). It builds option 0 with `keep_option`, then one option per `NewValue` with `self._evidence(quote)`; details default to the stored fact's details. `related_fact_ids` is the given ids plus the option's fact.
- The `@tool ask_question` gains `kind` and `options` and a docstring that stays short: "for a conflict, give the document's version as options; never propose it too". The tool count stays at 9.

### Answering: `components/vault/questions.py` (new, plain Python)

- `class QuestionError(ValueError)`.
- `open_questions(*, user_id, store)`: `load_questions(store, user_id, status="open")`, which is already sorted by `created_at`.
- `answer(question_id, *, option=None, text=None, user_id, store) -> VaultQuestion`:
  - checks the refusals in spec section 6;
  - for `option > 0`: refuses when `is_stale`; otherwise calls `review.edit(fact_id, FactEdit(text=opt.text, details=opt.details))`, then reloads the fact and appends `opt.evidence` if it is new, in a second `put_fact`. `review` stays unchanged: two writes, both idempotent;
  - then stores the question as answered.
- `dismiss(question_id, reason=None, ...)`.
- `add_user_fact(kind, text, *, part_of=None, question_id=None, ...) -> Fact`:
  - the parent must exist, not be rejected, be an entry (`part_of is None`), and be of the same kind;
  - the fact is `confirmed` unless its parent is not confirmed;
  - evidence is `Evidence(source_type="user", source_ref="vault questions", location=question_id, quote=text)`.
- `open_count(*, user_id, store) -> int`, for the `review` and `show` lines.

### Memory: `components/vault/memory.py`

- `Origin = Literal["ingest", "review", "remember", "questions"]`.

### Agent, prompt, skills

- `skills/conflict-check/SKILL.md` (new), with the content from spec section 5. Key instruction: when the document mentions a stored entry, call `propose_entry` with `existing_fact_id` and the details as the document gives them, and let code compare dates, CGPA and links. This makes the guard fire even when a note writes the org loosely.
- `skills/read-cv/SKILL.md`: the "Questions" section gets one line pointing to `conflict-check`.
- `agent.py` `SYSTEM_PROMPT` step 4: "If the document repeats or contradicts stored facts, load the conflict-check skill; never propose a value you asked about."

### Interactive walk: `components/vault/question_walk.py` (new, prompts only)

`walk.py` (16K) stays the review walk. The new module reuses `walk.ask`, `walk.edit_form`, `walk._reason` and `walk._save_rule`; the last two become public `reason_prompt` and `save_rule`, and their callers in `walk.py` are updated.

- `QuestionCounts` (answered, dismissed, left, rules) with `line()`.
- `QuestionWalk(store, user_id).run() -> QuestionCounts`: the spec section 7 menus.
  - Picking a number calls `answer(option=n-1)`; a stale question refuses numbers other than 1.
  - `t` calls `typer.prompt` and `answer(text=)`, then the `e` / `a` / `k` choice:
    - `e` calls `edit_form(fact, note=answer)` and `review.edit`;
    - `a` prompts for the kind and, for entry kinds, the parent (default: the related entry), then calls `add_user_fact`.
  - `d` calls `reason_prompt()` then `dismiss`.
  - `s` skips; `q` quits.
- `block(question, facts) -> str`: the shared printout (header, the stale mark, the question, context, numbered options), also used by `--list`.
- `offer_rule(draft, question_text) -> bool`:
  - `typer.prompt("Save a rule for future ingests? [y/N/e]", default="n", show_default=False)`;
  - `y` with a draft saves it; `y` without a draft, or `e`, opens `approvals.edit_text` with the draft and a `# <question>` line, and drops the `#` lines;
  - saves through `save_rule(note, "questions", ...)`.
- `walk.edit_form(fact, note=None)`: when `note` is given, appends `# your answer: <note>`; the parser drops lines starting with `#`, in review too.

### CLI: `components/vault/cli.py`

- `vault questions [--list]`: `--list` prints `block()` for each open question, or `No open questions.`; without `--list` it needs a terminal (spec message, exit 1), then runs `QuestionWalk` and prints the counts.
- `vault answer <qid> [--option N] [--text TEXT]`: exactly one of the two flags, else exit 1. Prints `<qid>: answered` and `<fact id> | <status> | <text>` when a fact changed. A `QuestionError` exits 1.
- `vault dismiss <qid> [--reason TEXT]`.
- `review_command` and `show`: when `questions.open_count() > 0`, append `N open questions (see vault questions)`. In `review`, the line also prints when nothing else is pending.

### Public API: `components/vault/api.py`

- Re-exports `open_questions`, `answer`, `dismiss`, `add_user_fact`, `QuestionError` from `questions.py`.

### Eval: `components/vault/evals/`

- `conflicts.md` (new): a short note marked `Planted test data for the vault eval (V-003), not real facts.`, holding the 4 contradictions and 3 consistent statements from the spec.
- `dataset.jsonl`: case 4 `tex then conflicts`. Its `outputs` has the `.tex` contact plus `planted`: `[{"gold": "fact_exp01", "field": "dates"}, {"gold": "fact_edu01", "field": "cgpa"}, {"gold": "fact_exp01b1", "field": null}, {"gold": "fact_proj02", "field": null}]`.
- `spec.py`:
  - `target` also returns `snapshot` (the facts after the first file) and `questions` (every stored question, dumped);
  - `TOKEN_BUDGETS[".md"] = 40_000`;
  - `questions_ok` counts only documents with `document_type == "cv"`.
  - New per-case hard gates (score 1 or 0; a case with no `planted` scores 1):
    - `conflicts_found`: planted conflicts are matched one-to-one, in order, to the questions of the non-first documents. A guard planted conflict (with a `field`) needs a question with that `field`; an agent one needs a question with `field is None`. Either way the question's `related_fact_ids` must meet {the stored fact matched to the gold fact by `matcher.match`, its bullets, and, for a gold bullet, its parent entry}. The case passes when found / planted >= 0.9, and the comment lists what was missed.
    - `unneeded_questions`: the questions of the non-first documents not used by a planted conflict, at most 1.
    - `no_overwrite`: every snapshot fact has the same `text`, `details` and `status` at the end, and its evidence only grows.
    - `no_duplicate_of_option`: no fact created after the snapshot is `same_text` as a non-zero option of a question.
  - `SPEC.thresholds` gains the four new gates as `== 0 (hard)`.

## Changes during implementation

- **Org matching** compares bare words: with the brackets, "PUCIT" did not match "... Technology (PUCIT)" (the risk line below assumed a subset scores 100; it does only without punctuation).
- **Every option of an agent conflict names the same fact** (option 0 is built for one fact); refused otherwise.
- `NewValue` lost its field descriptions (the tool docstring explains them): fixed prompt measured **4,233**, `FIXED_PROMPT_CEILING = 4_350`.
- **Planted note** at `evals/planted/notes.md` with a `README.md`, not `evals/conflicts.md` with a marker inside: a "not real" line in the document would make the agent ignore it.
- `conflicts_found`'s comment names the question matched to each planted conflict.
- **After the live runs** (bitbyte chose "code hint + steer", then a 70K `.md` budget, then "fix the gate, record, commit"):
  - `_similar_bullet` in `tools.py`: a new bullet >= 85 similar to a live bullet under the same entry is refused with a pointer (`existing_fact_id` or `ask_question`); code never merges (D46);
  - `task_message(document, facts_stored)` names the conflict-check skill when facts are stored; `api._ingest_one` passes it;
  - the conflict-check skill was rewritten statement by statement (same / contradicts / new);
  - `TOKEN_BUDGETS[".md"] = 70_000`;
  - `conflicts_found` matching tightened: a gold bullet is found only through itself, never its parent entry, and an agent question (no field) also counts for a guard conflict.
- `walk._reason` and `walk._save_rule` became public `reason_prompt` and `save_rule`; `edit_form` drops `#` lines in review too.
- `tests/components/vault/test_eval_matcher.py`: the `questions_ok` and `tokens_ok` tests updated for CV-only counting and the `.md` budget.

## Dependencies

None new.

## Tests (fake models, `InMemoryStore`, no network; conftest fixtures only, never conftest imports)

- `tests/contracts/test_models.py`: a v1 question loads as v2; the status and option rules reject bad instances. The fixture and schema tests cover the rest through `CONTRACTS`.
- `tests/components/vault/test_conflicts.py` (new): every guard, repeat and option check in the spec's acceptance list, through `run_for(...)` and `VaultRun` methods. The real-pair test proposes the entries of `fixtures/contracts/profile.json` (read in the test with `Profile.model_validate_json`), then re-proposes them with the `dates` and `cgpa` that `cv_pdf.text` prints. A small `test_conflicts.py`-local helper pulls those values with a regex on the known lines, then asserts no question.
- `tests/components/vault/test_questions.py` (new): the API checks in the spec.
- `tests/components/vault/test_memory.py`: the `questions` origin line.
- `tests/components/vault/test_agent.py`:
  - `ask_question` schema has `kind` and `options`;
  - the system prompt lists `conflict-check`;
  - planted contradiction end to end: store the CV entries, then a `recording_model` scripts `classify_document` and a conflicting `propose_entry` on a planted note document. The stored facts must be unchanged, with one open conflict question;
  - re-measure `FIXED_PROMPT_CEILING`.
- `tests/components/vault/test_vault_cli.py`: the CLI checks in the spec. `approvals.edit_text` is monkeypatched for the edit and rule paths, as in V-002.
- `tests/components/vault/test_eval_spec.py` (new): hand-made `outputs` dicts for the four new gates and the CV-only `questions_ok`.

## Verification

1. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files`; show the output.
2. Measure the fixed prompt (the ceiling test prints it). Set `FIXED_PROMPT_CEILING` to the value rounded up to the next 50, plus 100, and record it in the spec, the PRD section 4.1 budget line and D47's outcome.
3. Live, once, at the end. For any scratch run, first `unset LANGSMITH_TRACING LANGSMITH_ENDPOINT LANGSMITH_AGENT_ID LANGSMITH_AGENT_ENVIRONMENT LANGSMITH_API_KEY`.
   - Run `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval`: every gate, the four new ones included, and a total of at most 300K. If it measures over, stop and ask.
   - Then the spec's manual steps in a temporary data folder, with `LLM_MODEL_MAIN=cx/gpt-5.6-luna`.
   - Write the results to `research/notes/2026-12-04_v003_live_eval.md` and show bitbyte the table.
4. Branch `feat/vault-v003-questions`. Commits:
   - `feat(contracts): VaultQuestion v2 with options`
   - `feat(vault): conflict guard and question options`
   - `feat(vault): answer, dismiss and vault questions`
   - `feat(vault): conflict eval case`
   - `docs(vault): V-003 spec, plan, tasks, D47, notes`
5. Handoff: overwrite `research/SESSION.md`, commit it, give bitbyte the next prompt.

## Risks

- **The guard depends on the agent filling `details.org` and `role`, or `existing_fact_id`, for a note.** Mitigations: the skill tells it to use `existing_fact_id`; `org` matching is fuzzy, and `token_set_ratio` scores a subset such as "PUCIT" at 100; the live eval measures it.
- **The `.tex` then PDF drift still raises a question.** Covered offline by the real-pair test, and live by the `tex then pdf` case's `questions_ok`.
- **The extra `read_file` turn for `conflict-check` on the PDF-after-`.tex` case.** It stays inside the PDF's 60K budget (35.8K measured in V-001b); the live run checks it.
- **Option 1 uses the note's wording as the whole new text** (spec section 3). Picking it may shorten the entry's text; the user can edit it afterwards. It is reported in the live note if it shows up.
