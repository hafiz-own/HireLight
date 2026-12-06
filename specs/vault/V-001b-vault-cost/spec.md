# Spec V-001b: Vault cost

| | |
|---|---|
| Status | Done (4 Dec 2026); live results in `research/notes/2026-12-04_v001b_live_eval.md` |
| Component | vault (`prd/01-profile-vault.md`) |
| Spec ID | V-001b |
| PRD refs | Vault PRD section 4.1 (tools, limits, token logging), section 6 (`V-001b-vault-cost`), section 7 (CV extraction thresholds stay); CLAUDE.md section 6 ("send only what a step needs", tokens per run) |
| Contracts touched | `IngestReport` v1 -> v2 (`contracts/vault.py`: `DocumentResult` gains call and token counts; JSON Schema regenerated; `fixtures/contracts/ingest_report.json` updated). `Fact`, `Evidence`, `Contact`, `VaultQuestion` and `SourceDocument` are unchanged |
| Decisions | D44 (this spec exists), D45 (this interview); baseline in `research/notes/2026-12-04_v001b_baseline.md` |

## Goal

A CV ingest costs at most 80K tokens (`.tex`) or 60K (PDF), and the whole vault eval at most 300K (was 728K), while V-001's recall, precision and hard gates still pass. The report shows how many calls and tokens each document took.

## User stories

- As the user, ingesting my CV is cheap enough to rerun, and the report tells me what each document cost.
- As a later vault spec (V-002 to V-008) and the Orchestrator, I reuse an agent whose cost is gated, so a regression fails the eval instead of going unnoticed.
- As a student, I see why turns, not one large prompt, drive an agent's cost, and how tool design (one call per entry) cuts them.

## Baseline (measured offline, see the notes)

| Resent on every model turn | Tokens |
|---|---|
| System prompt (text of its blocks) | 682 |
| 7 harness tool schemas (`ls`, `read_file`, `write_file`, `edit_file`, `delete`, `glob`, `grep`) | 2,066 |
| 6 vault tool schemas | 1,327 |
| **Fixed prompt** | **4,075** |
| CV as a `read_file` result: `.tex` / PDF | 2,307 / 673 |

A `.tex` turn costs about 7.2K tokens before any proposal is in the history, and V-001 took 15 to 29 turns per CV. Fewer turns is the main lever.

## Behaviour

### 1. `propose_entry`: one entry and its bullets in one call

```python
class Bullet(BaseModel):
    text: str  # the bullet, the document's wording, plain text
    quote: str  # exact words of the bullet in the document


def propose_entry(
    kind: Literal["education", "experience", "project"],
    text: str,
    quote: str,
    bullets: list[Bullet] | None = None,
    details: dict[str, str] | None = None,
    existing_fact_id: str | None = None,
) -> str: ...
```

- **The entry (header)** is checked like `propose_fact`: the document must be classified, the text non-empty, and the quote found in the document.
  - If the header is refused, **nothing is stored**: no header and no bullets. The reply says why.
  - With `existing_fact_id`, the quote is added as evidence to that fact (unknown id: refused).
  - Without it, a stored fact of the same kind with the same text (the V-001 check: case, spacing, dashes and punctuation folded, `+ # /` kept) gets the quote as **new evidence** and is counted as unchanged.
  - Otherwise a new `proposed` fact is stored.
- **Each bullet** is a fact of the entry's kind with `part_of` set **by code** to the entry's id, whether that id is new or existing. The model never passes a parent id, so a bullet under the wrong entry is impossible.
  - A bullet whose quote is not found is refused **on its own**. The others are stored, and the reply names it by position and text: `bullet 3 refused: quote not found ...`. The model can fix it with `propose_fact(..., part_of=<entry id>)`.
  - A bullet with the same text as a stored bullet **under the same parent** gets the quote as new evidence and counts as unchanged.
- **Reply:** one line per fact, `<id>: <start of text>` (the V-001 format), marked `(evidence added)` where it applies, followed by any refusal lines.
- Evidence is built by code as in V-001: `source_type`, `source_ref`, `location` from where the quote was found, and `quote`.

### 2. `propose_skills`: one skills line in one call

```python
class SkillItem(BaseModel):
    text: str  # one item, exactly as listed
    proven_by: list[str] = []  # ids of entries whose tech or bullets name it


def propose_skills(category: str, quote: str, items: list[SkillItem]) -> str: ...
```

- The `quote` (the whole skills line) must be found in the document, or the call is refused and nothing is stored.
- Each item must occur in the quote (normalised as for quotes). An item that does not is refused on its own and named in the reply.
- Each `proven_by` id must exist, or that item is refused and named.
- Each stored skill gets `details.category = category` and evidence with the line's quote.
- A skill with the same text as a stored skill gets the quote as new evidence and counts as unchanged.
- Adding evidence to a stored skill does not change its `proven_by` links (as `existing_fact_id` in V-001); new links are reviewed in V-002.
- Reply: `<id>: <skill>` per item, marked `(evidence added)` where it applies, plus any refusal lines.

### 3. `propose_fact` stays

It is used for single facts: certificates, interests (`other`), achievements, and non-CV files (V-004). One change (bitbyte, on approval): a fact of the same kind and text as a stored one no longer gets refused with a pointer to `existing_fact_id`. Code adds the quote as new evidence and counts it unchanged, the same rule as the new tools. For a bullet (`part_of` given) "same" also needs the same parent. `existing_fact_id` stays for a match the model makes itself.

### 4. Tools the model sees

- The harness profile that `agent.py` already registers under the model's key (to switch off the general-purpose subagent) also sets `excluded_tools = {"ls", "write_file", "edit_file", "delete", "glob"}`.
- The model therefore sees `read_file` (to load skills), `grep` (for V-003 conflict checks across past sources) and the eight vault tools: `classify_document`, `propose_entry`, `propose_skills`, `propose_fact`, `find_facts`, `ask_question`, `ignore_item` and `propose_contact`.
- `excluded_tools` only filters what the model is offered and rejects those tool names when called (deepagents source). It is not a security measure, so the `FilesystemPermission` write deny on `/sources/**` and `/skills/**` stays unchanged.

### 5. The document text is in the first message

- `task_message(document)` names the document (`/sources/<id>.txt`, name, media type) and says its full text follows, so the model need not read it. The full extracted text comes after that header.
- The file is still written to `data/vault/sources/<id>.txt` for `grep` and for the user.
- The system prompt drops "Read the whole document with read_file".
- The `read-cv` skill is still loaded with `read_file` (progressive disclosure, so V-004 can add skills without every document paying for them).

### 6. Prompt and skill changes

- System prompt: steps say to classify, load the skill, call `find_facts`, then propose. Independent calls go in the same turn (for example all entries at once).
- `read-cv`:
  - Entries go through `propose_entry` with all their bullets, and every entry may be sent in the same turn. The "finish one entry before the next" rule goes, because code now sets `part_of`.
  - Skills go through `propose_skills`, one call per skills line, after the entries (so the `proven_by` ids exist).
  - Certificates and interests go through `propose_fact`.
  - On a second document, the agent first calls `find_facts`. For an entry already stored under different wording, it passes `existing_fact_id`, so it does not create a second header.
  - The plain-text rule, the skills-only-from-skills-lists rule, the contact rule and the question rule stay as in V-001.

### 7. Calls and tokens per document (`IngestReport` v2)

`DocumentResult` gains four fields, all 0 for a skipped document:

```python
model_calls: int = 0
tool_calls: int = 0
input_tokens: int = 0
output_tokens: int = 0
```

- They are counted for **every** run that started, including one that ends `incomplete` (a model error or a call limit), from what happened before it stopped.
- `IngestReport.tokens` (model name -> total tokens) stays, and equals the sum over the documents.
- `schema_version` becomes 2. The JSON Schema is regenerated and the fixture updated.
- The plan decides how counts are taken (for example one `track_usage("vault")` block per document plus a callback that counts model and tool calls), provided `track_usage` still logs per component.
- `vault ingest` prints `calls` (model/tool) and `tokens` (in/out) per document instead of the single tokens column.

### 8. Cost gates

- **Eval gate `tokens_ok`** (hard, per case, `== 0 (hard)` like the other gates): every document in the case used at most its budget of `input_tokens + output_tokens`. The budget is 80,000 for a `.tex` document and 60,000 for a PDF, chosen by the document name's extension. When it fails, the comment names the document and its tokens.
- **Eval total:** the vault eval's total tokens (the harness's tokens line) is at most 300,000. Checked from the eval table in the acceptance run, not a gate, because the harness reports one total per run.
- **Offline fixed-prompt ceiling:** the system prompt plus the tool schemas the vault model is bound with total at most **3,800 tokens**. Method: the text of the system message's content blocks, plus `json.dumps(convert_to_openai_tool(tool))` for each tool the model is bound with, counted with `tiktoken` `o200k_base`; no messages, because the first message now holds the document. The same method gives 4,075 on V-001's code, and a prototype of the new system prompt and the two new tools gives 3,689, about 110 tokens of headroom.
- The call limits stay at 40 model calls and 150 tool calls.

## Edge cases and errors

- **Header quote not found:** the whole `propose_entry` call is refused and nothing is stored.
- **Some bullet quotes not found:** the good bullets are stored, the bad ones are named, and the run can retry them with `propose_fact` and `part_of`.
- **Empty `bullets`:** allowed (for example an education entry with no bullets).
- **Header text drifts between `.tex` and PDF** ("X project built with ..." worded differently): the exact check misses, so the agent must use `existing_fact_id` after `find_facts`. If it does not, a second header (and its bullets) is created and precision drops. The `.tex`-then-PDF eval case measures this.
- **Same bullet text under a different parent:** it is a new fact (a bullet's identity includes its parent).
- **A skills item that is not in the line's quote:** that item is refused and named; the rest are stored.
- **The model calls a hidden tool:** the call is rejected with an error message, and nothing is written.
- **The model calls `read_file` on the document anyway:** this still works (the file exists). It costs a turn, and the cost gate catches it if it becomes a habit.
- **A run fails midway:** the facts already stored are kept (V-001), and its calls and tokens so far appear in the report.
- **A document that is not a CV:** still read best effort with `propose_fact`. It has no budget gate (no budget is defined for other files until V-004).

## Out of scope

- Prompt caching on OmniRoute, `SummarizationMiddleware` or context editing, a cheaper model role, and shorter docstrings for the V-001 tools (D45).
- Lowering `max_model_calls` or `max_tool_calls` (bitbyte kept 40 / 150).
- Repeated eval runs and variance: V-008.
- The memory flow and review: V-002. Conflicts and `grep` use: V-003. Other files and their budgets: V-004.

## Judgment criteria

- **Cost** (new for this spec, D45): `.tex` ingest <= 80K tokens, PDF ingest <= 60K, vault eval <= 300K on the pinned model. Measured by the `tokens_ok` gate and the eval total.
- **CV extraction stays** (vault PRD section 7): recall >= 0.90 and precision >= 0.95 on every case, and the hard gates `no_confirmed_facts`, `quotes_ok`, `contact_ok`, `questions_ok` and `case_passes` pass.
- **No wrong bullet parents:** code sets `part_of` (unit test).

## Acceptance checks

- [x] `uv run pytest tests/contracts/`: `IngestReport` v2 validates the updated `fixtures/contracts/ingest_report.json`, and the exported schema matches the model with `schema_version` 2.
- [x] `uv run pytest tests/components/vault/test_tools.py`, the V-001 tests kept except the duplicate refusal, which becomes: `propose_fact` with the text of a stored fact adds evidence (no second fact, counted unchanged); plus:
  - `propose_entry` stores a header and its bullets with `part_of` = the header id and code-built evidence;
  - a bad header quote stores nothing;
  - one bad bullet quote stores the others and names `bullet N` in the reply;
  - a repeat of the same entry (same texts) adds evidence to the header and the bullets, with no new fact, and counts them unchanged;
  - `existing_fact_id` on the header hangs new bullets under the existing header;
  - `propose_skills` stores one skill per item with `details.category` and the line's quote, refuses an item not in the quote and an unknown `proven_by` id (by name, the others stored), refuses a line quote not in the text (nothing stored), and adds evidence for a skill already stored;
  - both new tools refuse before `classify_document`.
- [x] `uv run pytest tests/components/vault/test_agent.py`, the V-001 tests updated, plus:
  - the tool names the model is bound with (captured by a fake model's `bind_tools`) are exactly `read_file`, `grep` and the eight vault tools, with no `task`;
  - a scripted `write_file` or `edit_file` on `/sources/<id>.txt` is rejected (hidden tool) or denied, and the file is unchanged;
  - `task_message` contains the document's full text;
  - a scripted run with `propose_entry` and `propose_skills` stores the expected facts and ends `complete`;
  - **fixed-prompt ceiling:** the system prompt plus the bound tool schemas is <= 3,800 tokens, by the method in Behaviour section 8.
- [x] `uv run pytest tests/components/vault/test_api.py`, the V-001 tests updated, plus:
  - with scripted AI messages that carry `usage_metadata`, each `DocumentResult` reports the scripted `model_calls`, `tool_calls`, `input_tokens` and `output_tokens`, and `IngestReport.tokens` equals their sum;
  - a run that raises midway still reports the calls and tokens made before the error;
  - a skipped document reports zeros.
- [x] `uv run pytest tests/components/vault/test_vault_cli.py`: the `vault ingest` table shows calls and tokens per document.
- [x] `uv run pytest tests/components/vault/test_eval_matcher.py`: `tokens_ok` passes within budget, fails a `.tex` document over 80,000 and a PDF over 60,000, and names the document in its comment; the V-001 matcher tests still pass.
- [x] `uv run hirelight vault eval`, live on the pinned OmniRoute model (`LLM_EVAL_MODEL=cx/gpt-5.6-luna`), run once at the end:
  - all three cases pass recall >= 0.90 and precision >= 0.95;
  - the hard gates `no_confirmed_facts`, `quotes_ok`, `contact_ok`, `questions_ok`, `case_passes` and `tokens_ok` pass;
  - the eval's total tokens are <= 300,000.

  The table, with per-document calls and tokens, is shown to bitbyte and saved in a research note next to the V-001 baseline.
- [x] Manual: `uv run hirelight vault ingest fixtures/master/` against a temporary data folder shows about 57 proposed facts on the first document and per-document calls and tokens within budget; `vault show` lists bullets under their entries.
- [x] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pre-commit run --all-files` pass.

## Open questions

None blocking. Settled by bitbyte on approval (D45 addendum): `propose_fact` also adds evidence to a same-text fact instead of refusing, and `tiktoken` is added as a dev dependency for the ceiling test.

Plan-level: how calls and tokens are counted per document; the exact docstrings (within the 3,800 ceiling); where `Bullet` and `SkillItem` live (tool arguments, not shared contracts).
