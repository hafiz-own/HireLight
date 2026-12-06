# Spec V-003: Conflicts, questions and answers

| | |
|---|---|
| Status | Done with one known gap (4 Dec 2026): the live eval found 3 of 4 planted conflicts (`conflicts_found` failed once; manual run 4 of 4), see `research/notes/2026-12-04_v003_live_eval.md` and the addendum below |
| Component | vault (`prd/01-profile-vault.md`) |
| Spec ID | V-003 |
| PRD refs | Vault PRD sections 2.3 (ask questions), 3 (`vault questions`; API `open_questions`, `answer`), 4 (conflict handling: "a question, never an overwrite"; `conflict-check` skill), 4.1 (Memory: "save as rule" after an answer), 5 (PV-2, PV-5), 6 (`V-003-questions`), 7 (conflict detection >= 0.9, no silent overwrite 100%, at most 1 unnecessary question per source) |
| Contracts touched | `VaultQuestion` v1 -> v2 (adds `kind`, `field`, `options`, `chosen_option`, `dismiss_reason`; new nested `QuestionOption`; stored v1 questions are read as v2). JSON Schemas regenerated; `fixtures/contracts/vault_question.json` updated. `IngestReport` (v3), `Fact` (v2), `Profile` (v1) and `MemorySuggestion` (v1) unchanged |
| Decisions | D47 (this interview); D42 (questions in the store, no `interrupt_on`), D46 (save as rule moved here); API check and measurements in `research/notes/2026-12-04_v003_api_check.md` |

## Goal

When a document disagrees with what the vault holds, or leaves something unclear, the vault asks the user instead of guessing or overwriting. The user answers in `vault questions`, and the answer changes the facts: a picked option edits the fact, a typed answer can edit a fact or add one. After an answer the user can save a standing rule.

## User stories

- As the user, I hand the vault a second document that gives different dates for a job, and I get one question with both values and where each came from, not a silently changed fact or a second copy of the job.
- As the user, I pick the right value with one key, and the fact changes, keeping the document's old wording as `original_text` and both sources as evidence.
- As the user, I answer "what was your part in this team project?" in my own words, and choose whether it edits the project, becomes a new fact, or stays as an answer.
- As the user, re-ingesting the same files never asks me the same question again.
- As the user, after dismissing "which month?" with "stop asking about months", I save that as a rule, and future ingests follow it.
- As a student, I see that a contradiction is caught by code where it can be checked (dates on the same job) and by the agent where only meaning tells (a team project vs a solo one), and that neither can overwrite a fact.

## Behaviour

### 1. `VaultQuestion` v2

```python
class QuestionOption(ContractModel):
    """One possible answer to a conflict: the related fact as it would read after it."""

    label: str  # what the user reads, e.g. "Jan 2026 - Present (stored, resume.tex line 140)"
    fact_id: str  # the fact this option sets
    text: str = Field(min_length=1)  # the fact's whole text after choosing this option
    details: dict[str, str] = Field(default_factory=dict)  # the fact's whole details after it
    evidence: Evidence | None = None  # where this value comes from; None for "keep stored"


class VaultQuestion(ContractModel):
    schema_version: SchemaVersion2 = 2
    id: str = Field(default_factory=partial(new_id, "q"))
    kind: Literal["conflict", "ambiguity"] = "ambiguity"
    question: str = Field(min_length=1)
    context: str
    related_fact_ids: list[str] = Field(default_factory=list)
    field: str | None = None  # for a code-found conflict, the detail that differs, e.g. "dates"
    options: list[QuestionOption] = Field(default_factory=list)  # empty for ambiguity questions
    source_document_id: str | None = None
    status: Literal["open", "answered", "dismissed"] = "open"
    answer: str | None = None  # the typed answer, or the chosen option's label
    chosen_option: int | None = None  # index into options when the user picked one
    dismiss_reason: str | None = None
    created_at: AwareDatetime = Field(default_factory=utc_now)
    answered_at: AwareDatetime | None = None  # when it was answered or dismissed
```

- **Validation:** `answered` needs `answer` and `answered_at`; `chosen_option`, when set, is a valid index; `dismissed` needs `answered_at` and has no `answer`; `open` has none of `answer`, `chosen_option`, `answered_at`, `dismiss_reason`. A `conflict` question has at least two options, and option 0 is always "keep stored" (below).
- **Stored v1 questions** are read as v2 by a before-validator (as `Fact._upgrade_v1`): `schema_version` 1 -> 2, `kind="ambiguity"`, no options. Nothing is rewritten until the question is next stored.
- **Option 0 is "keep stored":** code (never the agent) builds it from the related fact as stored when the question is filed: its `text` and `details` are the fact's current ones, `evidence=None`. Choosing it changes nothing. It also serves as the snapshot for staleness (section 6).
- An option holds the fact's **whole** text and details, not just the changed value: read-cv writes the dates inside an entry's text too ("..., Jan 2026 - Present"), so changing only `details.dates` would leave the text saying the old date.

### 2. Questions from the agent: `ask_question`

The tool gains `kind` and `options`:

```python
class NewValue(BaseModel):
    """What the document says instead, for one related fact (an option of a conflict)."""

    fact_id: str
    text: str
    quote: str
    details: dict[str, str] | None = None


@tool
def ask_question(
    question: str,
    context: str,
    runtime: ToolRuntime[VaultRun],
    kind: Literal["conflict", "ambiguity"] = "ambiguity",
    related_fact_ids: list[str] | None = None,
    options: list[NewValue] | None = None,
) -> str: ...
```

Code checks every call, and refuses with an `Error: ...` reply, storing nothing, when:

- the question is empty;
- `kind="conflict"` and there is no option, or an option's `fact_id` is unknown or rejected;
- an option's `quote` does not occur in the document (the same `find_quote` check as `_record`), so the agent can never put a value in front of the user that the document does not say (CLAUDE.md rule 2);
- an option's `text` is empty.

For a conflict, code builds option 0 ("keep stored") for the option's fact, then one option per `NewValue` with `Evidence` built by code from the quote (as `_evidence`), and `details` defaulting to the stored fact's details. Labels are built by code: `<text> (stored, <first evidence location>)` and `<text> (<document name>, <location>)`.

**Never re-ask.** Before storing, code compares the question with every stored question of any status (open, answered, dismissed). It is a **repeat**, and is not stored, when it has the same related facts (as a set) and either:

- the same text (`same_text`), or
- `kind="conflict"`, the same `field` (both `None` for agent-filed ones) and the same set of new-option texts (`same_text`).

A conflict with a **different** new value (a third document with yet another date) is not a repeat. The reply to a repeat is `Already asked (<id>, <status>); nothing stored.`

### 3. Questions from code: the conflict guard

When a proposing tool (`propose_entry`, or `propose_fact` with an entry kind and no `part_of`) stores an **entry**, `_record` first looks for the same entry among stored entries that are not rejected:

| Kind | Same entry when | Details compared |
|---|---|---|
| `experience` | `details.org` matches (`same_text` or `similarity` >= 85) **and** `details.role` matches (`same_text`) | `dates` |
| `education` | `details.org` matches (as above) **and** `details.degree` matches (`same_text`) | `dates`, `cgpa` |
| `project` | the name matches (`same_text`): `details.name`, else the text before " project" | `dates`, `link` |

- Role, degree and name use the loose-exact rule, not fuzzy: bitbyte's two TA roles at PUCIT ("Data Structures" vs "Discrete Structures") score 92 fuzzy and would be taken for one job (measured, API check note). Org keeps the fuzzy rule.
- When the agent passes `existing_fact_id`, that entry is the match (the agent named it); the details are still compared.
- **No match, or more than one match:** no guard; the entry is stored as today.
- **A compared detail differs** (both sides have it, and they differ after the date rule below): **code stores no new entry** and files a `conflict` question with `field=<detail>`, `related_fact_ids=[stored id]`, option 0 "keep stored" and option 1 = the stored fact with the document's text and that detail replaced (other details kept), with the document evidence. Several differing details on one entry make one question per detail.
- **Date rule:** two dates are equal when they are `same_text` after cutting month names to three letters ("March" -> "mar", "Sept" -> "sep") and reading "present", "current", "now" and "ongoing" as one word. A missing value on either side is never a conflict.
- **Its bullets are not lost** (D46): they go through the normal path under the **stored** entry (a same-text bullet adds evidence, a new one is proposed under it).
- The guard's reply tells the agent what happened: `Conflict: <stored id> has <field> "<stored>", the document says "<new>". Question <qid> filed for the user; bullets go under <stored id>.` A repeat (section 2) replies as there.
- An entry with the same text as a stored one (today's evidence path) whose details differ is guarded the same way: the evidence is not added to a fact the document contradicts.
- The question goes into `DocumentResult.questions`, and is counted like any other.

### 4. No second copy of a value in a question

`propose_entry`, `propose_skills` and `propose_fact` refuse (`Error: already in question <qid>; the user will choose.`) a fact whose text is `same_text` as a non-zero option of an **open** question filed in the **same run**. So the new value of a conflict lives only in the question and review never shows two versions. An entry's other bullets are not affected.

### 5. The `conflict-check` skill and the prompt

- New `skills/conflict-check/SKILL.md` (front matter as `read-cv`). It says when to load it (`find_facts` shows stored facts that the document also talks about) and how to work:
  - compare what the document says with stored facts of any status that is not rejected, by meaning (team vs solo, a different number, a different language or tool for the same project), using `find_facts` and `grep` over `/sources/` when the wording differs;
  - for a contradiction: `ask_question(kind="conflict", options=[...])` with the document's wording and quote, and **do not** also propose the new value;
  - dates, CGPA and links on the same entry are checked by code: just propose the entry and read the reply;
  - a statement that only adds detail, or says the same thing in other words, is not a conflict: add evidence (`existing_fact_id`) and ask nothing;
  - for real ambiguity (no dates at all, a team project with no stated part): `kind="ambiguity"`, no options;
  - at most one question per real problem; never ask what the document already answers.
- `read-cv`'s "Questions" section points to the skill for conflicts. The system prompt's step 4 says: if the document repeats or contradicts stored facts, load the conflict-check skill.

### 6. Answering (`components/vault/questions.py`, plain Python)

```python
def open_questions(
    *, user_id: str = "default", store: BaseStore | None = None
) -> list[VaultQuestion]: ...


def answer(
    question_id: str,
    *,
    option: int | None = None,
    text: str | None = None,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> VaultQuestion: ...


def dismiss(
    question_id: str,
    reason: str | None = None,
    *,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> VaultQuestion: ...


def add_user_fact(
    kind: FactKind,
    text: str,
    *,
    part_of: str | None = None,
    question_id: str | None = None,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> Fact: ...


def is_stale(question: VaultQuestion, facts: dict[str, Fact]) -> bool: ...
```

All re-exported from `api.py`. `answer(question_id, option=, text=)` extends the PRD's `answer(question_id, text)`: exactly one of the two is given, otherwise `QuestionError` (a vault exception whose message is shown to the user).

- `open_questions` returns open questions, oldest first.
- **`answer(option=n)`** (conflict only): marks the question `answered`, `chosen_option=n`, `answer=<label>`. For `n > 0` it sets the fact's text and details through `review.edit` (so `original_text` keeps the document's first wording and one `Evidence(source_type="user", source_ref="vault review")` is added, as in V-002), then appends the option's document evidence. The fact keeps its status: a confirmed fact the user just chose a value for stays confirmed; a proposed one is still confirmed in `vault review`. `n = 0` changes no fact.
- **`answer(text=...)`**: stores the typed answer only (`answered`, `answer=<text>`). Editing a fact or adding one is a separate user step (`review.edit` or `add_user_fact`), so scripts never open an editor.
- **`dismiss`**: `dismissed`, with the optional reason; no fact changes.
- **`add_user_fact`**: stores a fact from the user's own words: `text` as typed, `Evidence(source_type="user", source_ref="vault questions", location=<question id or None>, quote=<text>)`, `proposed_by="vault"`. Its status is `confirmed` (the user's own typing, PV-3), **except** a bullet whose parent is not confirmed, which is `proposed` (V-002: no confirmed bullet under an unconfirmed entry). `part_of` must be a live entry of the same kind; unknown or rejected parents are refused.
- **Refusals** (`QuestionError`, nothing changed): unknown question id; a question that is not open; an option index out of range; an option on an ambiguity question; empty text.
- **Stale questions:** `is_stale` is true when a related fact is rejected or missing, or, for a conflict, its current text or details differ from option 0's. Stale questions are still listed and answerable by text or dismiss. Picking an option `n > 0` on a stale question is refused (`the fact changed since this was asked; type an answer or dismiss`), so an old snapshot never overwrites a later user edit. Nothing closes a question automatically.

### 7. `vault questions` (CLI)

Needs a terminal (the `_is_interactive()` check): without one it prints `Not a terminal: nothing was answered. Use vault questions --list, vault answer or vault dismiss.` and exits 1. With nothing open it prints `No open questions.`

Each open question, oldest first:

```
q_1a2b3c4d | conflict | dates | fact_exp01
Your notes say Sep 2025 - Present for the Data Structures TA role; the CV says Jan 2026 - Present.
  context: notes.md line 3
  1. Teaching Assistant, Data Structures at PUCIT, Lahore, Jan 2026 - Present (stored, resume.tex line 140)
  2. Teaching Assistant, Data Structures at PUCIT, Lahore, Sep 2025 - Present (notes.md, line 3)
[1-2] pick, [t]ype an answer, [d]ismiss, [s]kip, [q]uit
```

- A stale question shows `(fact changed since asked)` after its header, and its numbers other than 1 are refused with the message from section 6.
- An ambiguity question has no numbers: `[t]ype an answer, [d]ismiss, [s]kip, [q]uit`.
- **Number:** `answer(option=n-1)` (the menu counts from 1).
- **`t`:** prompts for the answer, stores it, then asks `[e]dit <fact id>, [a]dd as a new fact, [k]eep as an answer only`:
  - `e` (only when the question has a related fact that is not rejected) opens the V-002 edit form for that fact with the answer as a `# your answer: ...` comment line at the end; the parser drops lines starting with `#`; an unchanged or unreadable form changes nothing;
  - `a` asks the kind (default: the related fact's kind, else `other`) and, for an entry kind, the parent entry (default: the related fact if it is an entry, else none), then calls `add_user_fact` and prints the new fact and its status;
  - `k` keeps it as an answer only.
- **`d`:** asks `Reason (optional)`, then dismisses.
- **Save as rule** (D46, moved here): after every answer or dismiss, `Save a rule for future ingests? [y/N/e]`, Enter meaning no:
  - after a dismiss with a reason, the reason is the draft: `y` saves it, `e` edits it in `$EDITOR`;
  - otherwise there is no draft: `y` and `e` both open `$EDITOR` with an empty draft and the question as a `#` comment line;
  - the rule goes through `memory.add_rule` with the new origin `"questions"` (so the 300-character, PII and 4,000-character checks apply); a refusal prints `Not saved: <reason>.` and the walk goes on.
- **`s`** leaves it open; **`q`** stops (what was decided is already stored).
- At the end: `answered N, dismissed N, left N, rules saved N`.

### 8. Script commands and pointers

- `vault questions --list` (no terminal needed): one block per open question as above, without the menu line, or `No open questions.`
- `vault answer <qid> --option N` (counted from 1, as listed) or `vault answer <qid> --text "..."`: prints the question's new status and any fact changed; exactly one of the two flags, otherwise exit 1; a refusal prints the reason and exits 1. Scripts never offer a rule.
- `vault dismiss <qid> [--reason TEXT]`: as `dismiss`; exit 1 on a refusal.
- `vault review` and `vault show` end with `N open questions (see vault questions)` when there are any. `vault ingest` keeps its `questions N` column. Review does not walk questions, and ingest does not ask them.

### 9. Memory origin

`memory.Origin` gains `"questions"`: `Literal["ingest", "review", "remember", "questions"]`. AGENTS.md lines from this path read `- <rule> <!-- questions 2026-12-04 -->`.

### 10. Cost

- `ask_question`'s schema grows (`kind`, `options`) and the skill listing gains `conflict-check`. The fixed prompt is re-measured with the V-001b method (empty AGENTS.md), and the ceiling test is set by the V-002 rule: **the measured value rounded up to the next 50, plus 100**. Before V-003: 3,922 measured, ceiling 4,050; after: 4,233 and 4,350 (section 11).
- A second document now loads `conflict-check` with one `read_file` turn when it repeats stored facts (the PDF after the `.tex`). The per-ingest budgets (`.tex` <= 80K, PDF <= 60K) stay. The new eval case's note gets its own budget, **`.md` <= 40K** (first guess, a hard `tokens_ok` gate; set to 70K after the live measurement, section 11).
- The eval total stays **<= 300K**. Projected about 260K: today's 173K to 185K, plus one more `.tex` ingest (about 46K) and the note. If the live run measures over 300K, stop and ask; do not raise the budget silently.

### 11. Addendum after the live runs (bitbyte, 4 Dec)

- **Restated bullets (code hint):** a new bullet whose text is >= 85 similar (`similarity`) to a live bullet of the same kind under the same entry is refused with `Error: this looks like <id> ("..."). If it is the same fact, pass existing_fact_id=<id>; if it states a different value, call ask_question instead.` Code never merges on a fuzzy match (D46). Distinct bullets of the CV score at most 54 against each other; the note's restatements 87 to 88 (one 70, not caught).
- **First message:** when facts are already stored, the run's first message tells the agent to load the conflict-check skill first (`task_message(document, facts_stored=True)`); this costs one message per run, not the fixed prompt.
- **Every option of an agent conflict names the same fact** (option 0 is built for one fact).
- **Org matching** compares bare words (punctuation removed) before the fuzzy score: "PUCIT" against "... Technology (PUCIT)" did not match with the brackets.
- **Planted note** at `evals/planted/notes.md`, marked by its folder and README, not inside the file (section Acceptance checks).
- **Cost:** fixed prompt measured **4,233** tokens, ceiling **4,350** (rule of section 10); `NewValue` has no field descriptions (the tool docstring explains them). The `.md` budget is **70K** (measured 56,757 in manual run 3; bitbyte).
- **`conflicts_found` matching:** a question counts for a planted conflict when its related facts include the matched fact (for a gold entry, also one of its bullets, never the parent of a gold bullet), and its `field` matches or is empty (an agent question counts for a guard conflict: the user is asked either way).
- **Known limits found live:** an agent conflict asked twice in different words is not caught by the repeat rule (same text or same option values only); when one entry has two differing details, answering the first question's new value makes the second question stale (its option carries the old value of the other field), so it can only be typed or dismissed.

## Edge cases and errors

- **The `.tex` then PDF of the same CV** (format drift, D45): no conflict questions. The date rule, the loose-exact role and name match and "missing is never a conflict" make the real pair agree. Tested offline on the real fixture pair (Acceptance checks).
- **Two different roles at the same org** (the two TA roles): not the same entry (role is loose-exact), so no guard and no question.
- **Two stored entries match** one new entry: no guard (code does not guess); the agent may still ask.
- **A conflict with a rejected fact:** rejected facts never match and never raise questions.
- **The document repeats a stored fact in other words:** not a conflict; evidence is added (`existing_fact_id`); no question. Counted as an unneeded question in the eval if the agent asks.
- **The agent asks a conflict and also proposes the new value:** refused by section 4.
- **Option quote not in the document, or an unknown fact id:** refused; nothing stored; the model can retry.
- **Re-ingest with `--force` after answering "keep stored":** the guard finds the same conflict, which is a repeat (same field, same new value), so no new question. After answering "new value", the stored value now equals the document, so there is no conflict.
- **A third document with yet another value:** a new question (the new value differs).
- **The related fact is edited or rejected before the answer:** stale (section 6); options other than "keep stored" are refused; typing and dismissing still work.
- **`add_user_fact` under a proposed entry:** stored `proposed`; it comes up in `vault review` with its entry.
- **A typed answer with an email or phone number:** stored as the answer and as fact text if the user adds it (the user's own words, like `vault contact`); refused as a rule by `add_rule` (PII).
- **`vault answer` with both or neither of `--option` and `--text`:** exit 1, nothing changed.
- **Old v1 questions in the store** (from V-001 and V-002 ingests): read as v2 `ambiguity` questions with no options; answerable by text or dismiss.
- **Ctrl-C in `vault questions`:** each answer is one store write per question and fact, so nothing is half-written.
- **A question the agent files about the document alone** (no related facts, e.g. "which year is this certificate?"): allowed, `ambiguity`; `e` is not offered after a typed answer, `a` and `k` are.

## Out of scope

- A model turning a typed answer into edits or new facts (D47: no model call in the answer path).
- Asking questions inside `vault ingest` or walking them in `vault review` (D47: one place, `vault questions`).
- Closing questions automatically when a fact changes (D47: marked stale instead).
- Comparing tech lists or locations in the guard (they legitimately differ between documents); org, role and degree clashes on otherwise matching entries (left to the agent and the skill).
- Conflicts from GitHub repos (V-005) and from the daily check (V-006); embeddings (V-007); the second sample CV and repeated eval runs (V-008).
- Un-dismissing or re-opening a question; editing a stored answer.
- Any UI (the Orchestrator).

## Judgment criteria

- **Conflict detection** (PRD section 7: >= 0.9, every planted contradiction produces a question): offline with a fake model and the guard on planted conflicts; live through the new eval case (`conflicts_found`).
- **No silent overwrite: 100%** (PRD section 7, hard): no fact stored before the conflicting document changes text, details or status during its ingest. Offline tests and the hard eval gate `no_overwrite`.
- **Question quality** (PRD section 7: at most 1 unnecessary question per source): the eval's `unneeded_questions` on the note and the existing `questions_ok` on the CV documents.
- **No invented values in questions:** option quotes checked in code (offline test).
- **Extraction and cost stay** (V-001, V-001b, V-002): recall >= 0.90, precision >= 0.95 on every case, every hard gate including `tokens_ok`, eval total <= 300K. One live eval at the end.

## Acceptance checks

- [x] `uv run pytest tests/contracts/`: `VaultQuestion` v2 and `QuestionOption` validate the updated fixture; the exported schemas match the models; a v1 question JSON loads as v2 (`kind="ambiguity"`, no options); the status rules (open / answered / dismissed, `chosen_option` index, a conflict needs two or more options) reject bad instances.
- [x] `uv run pytest tests/components/vault/test_conflicts.py` (new; `VaultRun` directly, no model):
  - **guard, experience:** a stored entry "Teaching Assistant, Data Structures at PUCIT ... Jan 2026 - Present", then `propose_entry` with the same org and role and "Sep 2025 - Present" stores no new entry, files one `conflict` question with `field="dates"`, option 0 equal to the stored text and details and option 1 with the new text, dates and evidence, and the stored fact is unchanged (text, details, status, evidence);
  - **guard, education** (`cgpa` differs) and **project** (`link` differs, name with punctuation drift such as "Text-to-Scene Generator") each file one question; two differing details make two;
  - the refused entry's bullets go under the stored entry: a same-text bullet adds evidence, a new one is proposed with `part_of` = the stored id;
  - **no false alarm:** the two TA roles (same org, different role) are two entries with no question; "March 2025" vs "Mar 2025" and "Present" vs "Current" are equal; a missing date on one side raises nothing; two matching stored entries mean no guard;
  - **real CV pair:** proposing every entry of `fixtures/contracts/profile.json` with its stored details, then each again with `dates` and `cgpa` exactly as the text of `fixtures/master/resume.pdf` prints them (for example `Sep, 2023 – Present`, en dash and comma included), raises zero questions;
  - **existing_fact_id** with differing dates raises the question and adds no evidence;
  - `ask_question(kind="conflict")` builds option 0 from the stored fact and option 1 with code-built evidence; refuses a quote not in the document, an unknown or rejected `fact_id`, a conflict with no options, and an empty question;
  - **never re-ask:** the same guard conflict raised twice (and after the first is answered, and after it is dismissed) stores one question; a third value stores a second one; an agent question with the same text and related facts is a repeat;
  - **no second copy:** after a conflict question in a run, `propose_fact`, `propose_entry` and `propose_skills` refuse a fact with an option's text and accept others.
- [x] `uv run pytest tests/components/vault/test_questions.py` (new, API level):
  - `open_questions` returns only open questions, oldest first;
  - `answer(option=1)` sets the fact's text and details, keeps `original_text` as the document's first wording, adds one user evidence item and the option's document evidence, keeps the fact's status (confirmed stays confirmed, proposed stays proposed), and marks the question answered with `chosen_option` and `answer`; `answer(option=0)` changes no fact;
  - `answer(text=...)` stores the answer and changes no fact; `dismiss` stores the reason and changes no fact;
  - refuses: unknown id, a question not open, an option out of range, an option on an ambiguity question, both or neither of `option` and `text`, empty text;
  - **stale:** after the related fact is edited or rejected, `is_stale` is true, `answer(option=1)` is refused and the fact is unchanged, `answer(text=...)` and `dismiss` work;
  - `add_user_fact` stores a confirmed fact with user evidence; under a proposed entry it is proposed; a rejected or other-kind parent is refused;
  - a v1 question stored as raw JSON is listed and answerable by text.
- [x] `uv run pytest tests/components/vault/test_memory.py`: `add_rule(..., "questions")` writes the line with the `questions` origin; the V-002 tests still pass.
- [x] `uv run pytest tests/components/vault/test_agent.py`, the V-002 tests updated, plus:
  - the model is bound with `read_file`, `grep` and the nine vault tools, and `ask_question` has `kind` and `options` in its schema;
  - the skill listing names `read-cv` and `conflict-check`;
  - **planted contradiction, end to end:** with facts from the CV stored, a fake model that proposes the conflicting entry from a planted note leaves every stored fact unchanged and leaves one open conflict question in the store and in `DocumentResult.questions`;
  - **fixed-prompt ceiling** set by the rule in section 10 (measured value recorded in the test's comment).
- [x] `uv run pytest tests/components/vault/test_vault_cli.py`, the V-002 tests kept, plus (CliRunner with scripted input, `_is_interactive` patched):
  - `vault questions` picks option 2 on a conflict (fact changed), types an answer and edits the fact through a patched editor (the `#` answer line is dropped), types an answer and adds it as a new fact, keeps an answer only, dismisses with a reason and saves it as a rule on `y`, skips, quits; prints the counts;
  - Enter at the rule prompt saves nothing; a refused rule (PII) prints `Not saved` and the walk goes on;
  - a stale question shows `(fact changed since asked)` and refuses option 2;
  - without a terminal `vault questions` exits 1 and changes nothing; `--list` works without one;
  - `vault answer --option`, `vault answer --text`, `vault dismiss --reason` as in section 8, including exit 1 on a refusal and on both or neither flag;
  - `vault review` and `vault show` print `N open questions (see vault questions)`.
- [x] `uv run pytest tests/components/vault/test_eval_spec.py` (new, offline, with hand-made outputs): the new gates score a hand-made output correctly: `conflicts_found` counts a planted conflict found only when a question's `related_fact_ids` holds the stored fact matched to its gold fact (or one of that fact's bullets); `unneeded_questions` counts the note's other questions; `no_overwrite` fails when a fact from the first file changed text, details or status; `no_duplicate_of_option` fails when a fact repeats an option's text.
- [ ] `uv run hirelight vault eval`, live on the pinned model (`LLM_EVAL_MODEL=cx/gpt-5.6-luna`), once at the end, with an empty AGENTS.md. The dataset gains a fourth case, **`tex then conflicts`**: `fixtures/master/resume.tex`, then `src/hirelight/components/vault/evals/planted/notes.md`. That is a short note in bitbyte's voice. It is marked as planted test data, not real, by its folder and the `planted/README.md` beside it, not inside the file: a line in the document saying "not real" would rightly make the agent ignore it (D32 fixtures are real data). It holds four planted contradictions and three consistent statements:
  1. the Data Structures TA role "since Sep 2025" (CV: Jan 2026 - Present; code guard, `dates`);
  2. BS Computer Science CGPA 3.45/4.00 (CV: 3.71/4.00; code guard, `cgpa`);
  3. "mentored about 40 students" in the Data Structures labs (CV: 100+; agent);
  4. Space Invaders "written in Python with pygame" (CV: C++ and Raylib; agent);
  5. to 7: the Al-Hadi instructor role (2024 - 2025, matric students), Dots and Boxes packaged as a Linux executable, and the Inventory Management schema, as on the CV.

  Pass when:
  - every case meets recall >= 0.90 and precision >= 0.95;
  - the existing hard gates pass (`no_confirmed_facts`, `quotes_ok`, `contact_ok`, `case_passes`, `tokens_ok` with `.md` <= 70K), with `questions_ok` applied to CV documents only;
  - in the new case:
    - `conflicts_found` >= 0.9 (with four planted, all four);
    - `no_overwrite` = 1 (hard): the facts stored after the `.tex` have the same text, details and status after the note, and evidence may only grow;
    - `no_duplicate_of_option` = 1 (hard);
    - `unneeded_questions` <= 1;
  - the eval total is <= 300,000 tokens.

  The table is shown to bitbyte and saved in `research/notes/2026-12-04_v003_live_eval.md`.

  **Result (one run, 280,083 tokens):** every gate passed except `conflicts_found` (3 of 4 on case 4: the agent asked the dates itself and missed "about 40 students"). bitbyte accepted it as a known gap; repeated runs are V-008 (D43).
- [x] (partly) Manual, live, in a temporary data folder: `vault ingest fixtures/master/resume.tex`, then `vault ingest src/hirelight/components/vault/evals/planted/notes.md`, then `vault questions --list` shows the conflicts. Then `vault answer <dates q> --option 2` changes the TA role's dates (`vault show`), `vault dismiss <other q> --reason "..."` works, and `vault ingest ... --force` of the note asks nothing new. The session has no terminal, so the interactive walk is covered by the CliRunner tests, as in V-002. **Done:** three ingests of the note (the third found all four conflicts), `vault answer --option 2` changed the TA role (shown `(edited)`), `vault dismiss --reason` worked, a second answer exited 1. **Not run:** the `--force` re-ingest (bitbyte: no more live spend); the repeat rule is covered offline.
- [x] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pre-commit run --all-files` pass.

## Open questions

None blocking. Plan-level:

- whether the guard lives in `tools.py` or a new `conflicts.py` (`tools.py` is 22K already);
- the exact skill, docstring and prompt wording, within the measured ceiling;
- how the eval maps planted conflicts to stored facts (through the existing gold matcher);
- whether `review.edit` gains an evidence argument or `answer` appends the option's evidence in a second write.
