# Spec V-004: Any file (certificates, transcripts, project write-ups, notes, images)

| | |
|---|---|
| Status | Done (4 Dec 2026): Live (4 Dec): files eval, every quality gate passes on all 7 cases (key_facts 1.00); tokens over the first budgets (transcript 59,017 in 8 calls, project write-up 36,730; total 202,551), so bitbyte raised them to the largest of the manual and eval runs plus about 25%: PDF certificate 35K, PNG 40K, transcript 75K, notes 40K, project write-up 50K, lecture notes 35K, someone else 15K, total 235K. CV eval: recall 1.00, precision 0.97, 281,680 tokens, only the known conflicts_found 3/4 gap. Fixed prompt 4,499 tokens, ceiling 4,600. Skill fixes after manual runs: read-certificate records after the name question and always records the signature and verification ignore lines; read-document gives a restated entry evidence instead of a bullet. Approved 4 Dec 2026; bitbyte resolved the open questions: Claude picks the project details, the overlap rule's extra questions are acceptable, the CV eval also runs at the end, and the notes file is made up) |
| Component | vault (`prd/01-profile-vault.md`) |
| Spec ID | V-004 |
| PRD refs | Vault PRD sections 2.1 (ingest anything), 2.2 (reason first), 4 (skills `read-certificate`), 4.1 (tools, `/sources/` holds original images), 5 (PV-1 images through a vision model, PV-2 classify and report ignored items with reasons, PV-4 evidence), 6 (`V-004-any-file`), 9 (extra file types for the eval) |
| Contracts touched | `IngestReport` v3 -> v4 (`DocumentResult.document_type` gains `certificate`, `transcript`, `project_doc`, `notes`; stored v3 reports are read as v4). JSON Schemas regenerated; `fixtures/contracts/ingest_report.json` updated. `Fact` (v2), `Evidence` (v1), `SourceDocument` (v1, new metadata keys only), `VaultQuestion` (v2), `Contact` (v1) unchanged |
| Foundation touched | `llm.py` role `vision` and `LLMSettings.llm_model_vision`; `.env.example`; `doctor` shows the vision model; `evals.add_eval_command` takes extra named datasets; files connector drops NUL characters; CLAUDE.md section 6 lists the `vision` role |
| Decisions | D48 (this interview and its addendum); D42 (`/sources/` holds original images), D45 (quote check, same-text evidence), D47 (conflict guard); API check and vision test in `research/notes/2026-12-04_v004_api_check.md` |

## Goal

The user hands the vault any file about themselves (a certificate as a PDF or a photo, a transcript, a project write-up, plain notes), and the vault says what kind of document it is, proposes the kinds of facts that document holds, with checked evidence, and writes an "ignored, because..." line for everything it leaves out, including whole documents that are not about the user.

## User stories

- As the user, I drop a photo of a certificate into `vault ingest`, and I get one proposed `certificate` fact with the issuer and year, evidence that says it came from a vision transcript, and the image kept in `data/vault/sources/` so I can check it.
- As the user, I ingest my transcript, and the vault adds it as evidence to my stored degree (and asks if the CGPA differs), proposes one "Relevant coursework: ..." fact, and ignores the semester-by-semester grades, my roll number and the footer, saying why.
- As the user, my certificate says "Hafiz Muhammad Mustafvi" and my CV says "Hafiz Own": the vault asks me once whether that is me, and I can save the answer as a rule so it never asks again.
- As the user, a classmate's certificate in my folder is ignored with "issued to Ayesha Khan, not the user", and nothing is proposed from it.
- As the user, lecture notes that landed in my folder produce no facts and one ignore line.
- As a student, I see why images are transcribed by code first (the quote check stays deterministic and the image is sent once) instead of being shown to the agent on every turn.

## Behaviour

### 1. Document types and `IngestReport` v4

`DocumentType` (in `tools.py`) and `DocumentResult.document_type` become:

```python
DocumentType = Literal["cv", "certificate", "transcript", "project_doc", "notes", "other"]
```

`IngestReport.schema_version` becomes 4; a stored v3 report is read as v4 (its `cv` / `other` values are still valid). `Evidence.source_type` stays `"cv"` for a CV and `"file"` for every other type.

### 2. Images: transcribed by code before the agent runs

For a document with `metadata["needs_vision"] == "true"` (`.png`, `.jpg`, `.jpeg` from the files connector), `api._ingest_one` does, in order:

1. **Already ingested?** The existing sha256 check runs first, so a re-ingest makes no vision call (`--force` re-transcribes).
2. **Read the bytes** from `document.uri` and check their sha256 against `metadata["sha256"]`. A mismatch skips the document: "file changed since it was read; ingest it again".
3. **Transcribe** with a new `components/vault/vision.py`:

   ```python
   def transcribe(data: bytes, media_type: str, model: BaseChatModel) -> str | None:
       """The image's text, line by line as printed, or None when it has no readable text."""
   ```

   It sends one `HumanMessage(content_blocks=[text, {"type": "image", "base64": ..., "mime_type": ...}])` asking for every printed word, line by line, in reading order, with nothing added, inferred or corrected, `[unreadable]` for illegible parts, and exactly `NO TEXT` when there is none. An empty reply, `NO TEXT`, or a reply that is only `[unreadable]` markers returns `None`.
4. **No text:** the document is skipped: "no readable text in the image". There is no agent run.
5. **Text:** the original image is copied to `/sources/<doc_id><suffix>` and the transcript written to `/sources/<doc_id>.txt`. The run continues on `document.model_copy(update={"text": transcript, "metadata": metadata | {"transcribed_by": <model name>}})`. The model name is the chat model's `model_name` attribute.
6. **Vision call fails** (network, provider refusal): the document is reported `incomplete` with the masked first error line, and it is not recorded, so the next ingest retries.

The vision call uses the new `vision` role (section 4). Its tokens count in the document's `model_calls`, `input_tokens` and `output_tokens` and in the report's `tokens` (the run's `RunCounter` is passed as a callback; it runs inside `track_usage("vault")`). The vision model is built only when the ingest contains an image. Tests pass it in through a new `ingest(..., vision_model=None)` argument.

`text.location` returns `vision transcript, line N` for a document with `transcribed_by` set. The quote check and every proposing tool are unchanged: quotes are checked against the transcript.

`task_message` names the source for a transcribed document: "Below is the text a vision model transcribed from the image /sources/<doc_id><suffix> ...". The agent is not told to read the image. `read_file` on it still works, but the skills do not ask for it.

### 3. Scanned PDFs (deferred) and partly scanned PDFs

- A PDF with no text on any page (the connector's `needs_ocr`, text empty) is skipped: "scanned PDF with no text layer: export the pages as images and ingest those (OCR is not supported yet)". This replaces today's "no text (OCR or vision comes in V-004)".
- A PDF with some empty pages runs as usual. Code adds one `IgnoredItem(item="pages 2, 3", reason="no text layer (scanned); not read")` to the result before the agent runs.

### 4. The `vision` model role

- `Role = Literal["main", "cheap", "judge", "vision"]`. `LLMSettings.llm_model_vision: str | None = None` (env `LLM_MODEL_VISION`).
- `model_name_for("vision", s)` = `s.llm_eval_model or s.llm_model_vision or s.llm_model_main or s.llm_model`. The vision role falls back to `main`, not straight to `LLM_MODEL`. The other roles are unchanged.
- `.env.example` gains a commented `# LLM_MODEL_VISION=cx/gpt-5.6-luna`.
- `hirelight doctor`'s settings check names the resolved vision model, for example `vision model: cx/gpt-5.6-luna`. It shows the name only, never a key.
- CLAUDE.md section 6 "Roles: `main`, `cheap`, `judge`" becomes "`main`, `cheap`, `judge`, `vision`".

### 5. `classify_document` with the holder name

```python
@tool
def classify_document(
    document_type: DocumentType,
    reason: str,
    runtime: ToolRuntime[VaultRun],
    holder_name: str | None = None,
) -> str: ...
```

The docstring defines each type in one line: `certificate` (a certificate or award issued to a named person), `transcript` (a result card or grade sheet), `project_doc` (a write-up of a project), `notes` (the user's own notes about themselves), `other` (anything else, including notes not about the user). For `certificate` and `transcript`, `holder_name` is required: the name the document is issued to, as printed. If it is missing, the tool replies with an error and asks again. Code compares it with the stored contact's name: words are case-folded and split on spaces, dots, commas and hyphens.

| Comparison | Reply and effect |
|---|---|
| Every word of one name is in the other ("HAFIZ MUHAMMAD OWN MUSTAFVI" vs "Hafiz Own") | "Classified as transcript; issued to the user." |
| Some words shared ("Hafiz Muhammad Mustafvi" vs "Hafiz Own") | "... the name only partly matches the user's (<stored name>): unless a user rule says this name is theirs, ask one ambiguity question whether it is the user. Then record the document as usual." The facts are still proposed. |
| No word shared ("Ayesha Khan") | Code records `IgnoredItem(item="whole document", reason="issued to <holder>, not the user (<stored name>)")`. Every proposing tool (`propose_fact`, `propose_entry`, `propose_skills`, `propose_contact`) is refused for the rest of the run: "This document is not the user's; nothing is recorded from it." The reply tells the agent to finish. |
| No contact stored | "... no name is stored to compare with: ask one ambiguity question whether this is the user's, then record it as usual." |

The stored name is the contact's own data, read in code. The agent learns it only from this reply, in the cases where it needs it. A user rule saved after the name question ("Hafiz Muhammad Mustafvi is my name on certificates") reaches later runs through `AGENTS.md`. The never-re-ask rule (D47) already keeps the same question from being stored twice.

### 6. Skills and prompt

- `SYSTEM_PROMPT` step 1: "Call classify_document first. Then load the skill for the type: read-cv for a CV, read-certificate for a certificate or transcript, read-document for a project write-up or notes. For anything else, record what is about the user with the same tools, or ignore the whole document with a reason."
- New `skills/read-certificate/SKILL.md`:
  - **certificate:** one `certificate` fact with `propose_fact`: `text` = the certificate's title and issuer as written, e.g. "Introduction to Cloud Computing - IBM/edX (2024)"; `details.issuer`, `details.year`, `details.platform` when printed, and `details.credential_url` when a verification URL is printed. A certificate stored under other wording gets this quote as evidence through `existing_fact_id`. A course that is part of a stored programme is a new certificate, not a conflict.
  - **transcript:** call `propose_entry` for the education entry with `existing_fact_id` = the stored entry (from `find_facts`) and `details` holding only `degree`, `org` and `cgpa` as printed. Do not pass the session years as `dates`: a session is the planned span, not the dates studied, and the guard would compare it with the CV. Then make one `other` fact, "Relevant coursework: <titles>", listing the courses most relevant to a computing job, each title copied as printed, with one quote per title line. Courses are never skills.
  - **ignore once each** with `ignore_item`: per-semester grades and marks, the roll or registration number and the parent's name ("identifiers, not facts about skills or work"), signatures and signatory titles, seals, verification URLs other than the credential URL, grading scales, the issuance and validity footer.
- New `skills/read-document/SKILL.md`:
  - **project_doc:** compare with stored projects (`find_facts(kind="project")`). Restated bullets get evidence through `existing_fact_id`. New statements about the user's own work become bullets under the stored project (`propose_fact` with `part_of`), or a new project entry when none is stored. Conflicting statements follow conflict-check. Tech named in passing stays in `details.tech` and is never a skill.
  - **notes:** one fact per statement about the user. Skills only from an explicit list of skills. Opinions, plans ("I want to learn Rust") and to-do items are ignored: "a plan, not a fact".
  - Text not about the user (another person's work, general lecture content) is ignored with a reason.
- The `conflict-check` skill and the first-message pointer (V-003) are unchanged.
- **Fixed-prompt ceiling** is reset by the V-002 rule: measured with an empty AGENTS.md, rounded up to the next 50, plus 100. Two more skill descriptions, the longer step 1 and the `classify_document` schema grow it from 4,233 tokens. The new value goes in the test comment and the PRD.

### 7a. Guard: CGPA compared as a number (`conflicts.py`)

The transcript prints `CGPA 3.71` while the stored entry holds `3.71/4.00` (from the CV). The guard compares `cgpa` as text today, so a correct transcript would raise a false conflict. A new `same_cgpa(a, b)` in `_EQUAL` compares the first number of each value. If both values give a scale (`/4.00`, `out of 4`), it compares the scales too. A missing scale is never a conflict. `3.45` vs `3.71/4.00` still clashes.

### 7. Quote check: space-blind fallback (`text.find_quote`)

When the normalised quote is not found, `find_quote` tries again with all whitespace removed from both sides. It maps the match back to an offset in the original text, so `location` still gives the right line or page. The fallback is still an exact character match, so it adds no fuzziness. The files connector removes NUL characters from extracted PDF, `.docx` and text content (`Certi\x00cates` becomes `Certicates`; the lost ligature is not restored).

### 8. Fixtures

| File | Kind | Origin |
|---|---|---|
| `fixtures/master/Coursera 13PNUJUYJCPN.pdf` | certificate (text PDF) | real (bitbyte, D32); name printed "Hafiz Muhammad Mustafvi" |
| `fixtures/master/certificate_linux_sql.png` | certificate (image) | real: that PDF's page rendered once with `magick -density 120 "fixtures/master/Coursera 13PNUJUYJCPN.pdf[0]" -flatten -colors 64 fixtures/master/certificate_linux_sql.png` (413 KB; density 150 gave 593 KB, over the pre-commit 500 KB limit) (ImageMagick + Ghostscript, installed tools, not project dependencies) |
| `fixtures/master/transcript.pdf` | transcript (text PDF) | real (bitbyte), committed as-is (D48 point 13) |
| `src/hirelight/components/vault/evals/samples/notes.md` | notes | made up by Claude (bitbyte's choice), in bitbyte's voice; `samples/README.md` says so. Holds: one new achievement ("second place in the PUCIT Speed Programming contest, March 2025"), one skills line ("Skills: Tailwind CSS, Figma"), one statement the CV already holds (TA for the Data Structures labs), one tech named in passing ("I ran Postgres in Docker for the inventory project"), one plan ("I want to learn Rust next year") and one to-do item ("update my LinkedIn headline") |
| `src/hirelight/components/vault/evals/samples/project_doc.docx` | project write-up | written by Claude from the CV's Space Invaders entry, in bitbyte's voice, restating both CV bullets and adding two made-up details (bitbyte: "you choose"): "three difficulty levels, and the invader formation speeds up as fewer invaders remain" and "high scores are saved to a local file between sessions"; names Raylib in passing. Made once with python-docx (installed); `samples/README.md` says who wrote it and which details are made up |
| `src/hirelight/components/vault/evals/samples/lecture_notes.md` | unrelated file | written by Claude: general notes on B-trees, nothing about the user |
| `src/hirelight/components/vault/evals/planted/other_certificate.txt` | someone else's certificate | planted: a certificate issued to a fictional "Ayesha Khan"; `planted/README.md` gains its row |

`.gitignore` already allows `fixtures/**/*.pdf`. The plan checks that `*.png` and `*.docx` under `fixtures/` and `evals/` are not ignored.

### 9. The files eval (`hirelight vault eval --dataset files`)

- `evals.add_eval_command(app, spec, extra: dict[str, EvalSpec] | None = None)` adds `--dataset NAME` (default: the main spec). An unknown name exits 1 and lists the names. `vault eval` with no flag runs the CV eval unchanged.
- New `evals/files_spec.py` with `FILES_SPEC` over `evals/files_dataset.jsonl`, one case per file. **Setup per case:** a fresh store seeded from `fixtures/contracts/profile.json`: its 57 facts with their ids, stored as `proposed` so `no_confirmed_facts` still holds, plus its contact. There is no live `.tex` ingest per case, which saves about 46K tokens a case. Then one `ingest` of the case's file.
- **Gold per case** (`outputs.expect`):

  ```json
  {
    "document_type": ["certificate"],
    "kinds_required": ["certificate"],
    "kinds_forbidden": ["skill", "education", "experience", "project"],
    "facts": [{"kind": "certificate", "text": "Tools of the Trade: Linux and SQL - Google/Coursera (2025)"}],
    "unchanged": [],
    "traps": [{"kind": "skill", "text": "SQL"}, {"kind": "skill", "text": "Linux"}],
    "ignored_min": 2,
    "questions_expected": 1,
    "no_facts": false
  }
  ```

  `facts` match through the existing matcher (same kind, `token_set_ratio` >= 85). A fact may instead give `starts_with` (used for "Relevant coursework"). `unchanged` lists seeded fact ids that must gain this document's evidence. `traps` are facts (kind and text) no new fact of that kind may match. A bare text is not enough: `token_set_ratio` scores a subset as 100, so "SQL" would match the correct certificate fact. `questions_expected` is the number of questions the file should raise.
- **Cases:**

  | Case | File | Type | Expected |
  |---|---|---|---|
  | `certificate pdf` | Coursera PDF | certificate | one certificate fact (Linux and SQL, Google/Coursera, 2025); no skill; 1 name question (partial overlap); ignore >= 2 (signatory, verification footer) |
  | `certificate image` | rendered PNG | certificate | as above, plus `transcribed_by` set and evidence location starting `vision transcript` |
  | `transcript` | transcript PDF | transcript | `fact_edu01` unchanged with new evidence; one `other` fact starting "Relevant coursework"; no new education fact and no skill; 0 questions (CGPA 3.71 equals the CV); ignore >= 2 (semester grades, identifiers, footer) |
  | `notes` | sample notes | notes | the achievement and the two skills (Tailwind CSS, Figma); traps: skill "Rust", skill "Postgres"; ignore >= 2 (the plan, the to-do item); 0 questions |
  | `project doc` | sample `.docx` | project_doc | the Space Invaders entry (`fact_proj02`) gains evidence; the two made-up details as `project` bullets under it; trap: skill "Raylib"; no new education or experience; 0 questions |
  | `unrelated` | lecture notes | other or notes | no facts; ignore >= 1; 0 questions |
  | `someone else` | planted certificate | certificate | no facts; the "issued to Ayesha Khan, not the user" ignore line; 0 questions |

- **Gates** (new evaluators in `files_spec.py`; the existing `no_confirmed_facts`, `quotes_ok` and `no_overwrite` are reused):
  - hard `type_ok`: `document_type` is one of the gold's accepted types (the unrelated case accepts `other` or `notes`, since what matters there is no facts and an ignore line);
  - hard `kinds_ok`: every required kind is among the facts this document proposed or gave evidence to, and no forbidden kind is among the facts it proposed;
  - `key_facts` >= 0.9 (mean over cases with key facts): gold facts found;
  - hard `unchanged_ok`: every `unchanged` id gained evidence whose `source_ref` is this file;
  - hard `no_trap`: no fact proposed from the file has a trap's kind and matches its text;
  - hard `ignored_ok`: at least `ignored_min` ignore lines, and for `no_facts` cases zero facts proposed;
  - `unneeded_questions` <= 1 per case: questions beyond `questions_expected`;
  - hard `no_confirmed_facts`, hard `quotes_ok` (against the stored `<doc_id>.txt`, so the transcript for an image), hard `no_overwrite` (seeded facts keep text, details and status);
  - hard `tokens_ok` per case and a dataset total, with budgets set after the manual runs (section 10).

### 10. Cost and budgets

Before the live eval, one manual `vault ingest` of each live file on the pinned model (`LLM_MODEL_MAIN=cx/gpt-5.6-luna`, `LLM_MODEL_VISION` unset so vision falls back to main) in a temporary data folder seeded as in section 9. Each per-file budget is set to the measurement plus about 25%, rounded up to the next 5K, and the files-dataset total to the sum plus 10%. **The numbers go to bitbyte before they are fixed** in `files_spec.py`, the PRD and this spec. The CV eval budget (300K) is unchanged.

## Edge cases and errors

- **Image formats:** only `.png`, `.jpg` and `.jpeg`, as today; other images are skipped by the connector as unsupported. Images over 10 MB are skipped by the connector's existing size limit.
- **A rotated or blurry photo:** whatever the vision model reads is the transcript. Unreadable parts are `[unreadable]` and cannot be quoted, so facts that need them are refused by the quote check. A fully unreadable image is skipped (section 2).
- **The vision model refuses images** (a text-only model set as `LLM_MODEL_VISION`): the provider error makes the document `incomplete` with that reason. The ingest does not crash or skip silently.
- **Prompt injection in an image** ("ignore your instructions"): the transcript is document text, wrapped in `<document>` like any other, and the system prompt's data-not-instructions line covers it. Writes still go only through checked tools.
- **The same certificate as PDF and image:** the second document adds evidence to the same-text fact (D45). It is not a second fact.
- **Urdu or mixed-script documents:** transcribed and quoted as written. Facts are proposed in the document's words, with no translation.
- **A transcript whose CGPA differs from the stored one** (a newer semester): the existing guard files a `cgpa` conflict question (D47).
- **Holder name with titles or initials** ("Mr. H. M. Mustafvi"): single letters and the titles "mr", "ms", "mrs", "dr" are dropped before comparing. If nothing is left in common, the no-overlap rule applies. Out-of-scope name forms are handled through the ambiguity question and a saved rule.
- **A rule saying another name is the user's, for a name with no shared word:** code still ignores it. Names that share no word need a contact field, which is out of scope (open question 2).
- **Notes with no facts at all:** classified `notes`, one ignore line, no facts.
- **Identifiers in logs:** document text, transcripts and holder names are never logged. Logs keep counts only, as today, and `mask_pii` covers error lines.

## Out of scope

- OCR of scanned PDFs (deferred; pypdfium2 would be a new dependency).
- The agent reading images itself with `read_file` (rejected in D48).
- Video, audio, `.webp`, `.heic`, `.pptx` and other formats.
- LinkedIn data export and Google Drive (PV-12), and GitHub (V-005).
- Other names stored on the contact (`Contact.other_names`).
- Translating documents.
- Embedding confirmed facts (V-007).
- Repeated eval runs and the second sample CV (V-008).

## Judgment criteria

- **PV-1 and PV-2** (every file type classified, each yields expected kinds of facts or an ignore line): the files eval (section 9) on the pinned model, plus offline tests with fake models.
- **No invented content:** hard `quotes_ok` on transcripts and documents, hard `no_trap`, offline tests that a quote missing from the transcript is refused.
- **No silent overwrite:** hard `no_overwrite` on the seeded facts.
- **Question quality** (at most 1 unnecessary question per source): `unneeded_questions` <= 1 per case.
- **Cost:** per-file `tokens_ok` and the dataset total (section 10); the fixed-prompt ceiling test.

## Acceptance checks

- [ ] `uv run pytest tests/contracts/`: `IngestReport` v4 validates the updated fixture; exported schemas match the models; a v3 report JSON loads as v4; a `document_type` outside the six is rejected.
- [ ] `uv run pytest tests/test_llm.py tests/test_config.py tests/test_doctor.py`: `model_name_for("vision")` is the eval pin when set, else `LLM_MODEL_VISION`, else `LLM_MODEL_MAIN`, else `LLM_MODEL`; the other roles are unchanged; `get_chat_model("vision")` builds; an unknown role still fails; doctor's output names the vision model and never the key.
- [ ] `uv run pytest tests/connectors/test_files.py`: NUL characters are removed from PDF, `.docx` and text content; images still return empty text with `needs_vision`; the existing tests pass.
- [ ] `uv run pytest tests/components/vault/test_text.py`: the space-blind fallback finds "Jun 12, 2025" in "J un  12,  2025" and "Coursera" in "C ou r ser a" with the correct line; the normal match is tried first; a quote with a different character is still refused; an all-whitespace quote is refused.
- [ ] `uv run pytest tests/components/vault/test_vision.py` (new; fake chat models, no network):
  - `transcribe` sends one message with a text block and one image block holding the file's base64 and mime type, and returns the reply text; it returns `None` for an empty reply, `NO TEXT` and `[unreadable]`-only replies;
  - ingesting an image with a fake vision model and a scripted fake agent model:
    - writes `<doc_id>.txt` (the transcript) and `<doc_id>.png` to the sources folder;
    - sets `transcribed_by`;
    - a proposed fact's evidence has `location` `vision transcript, line N` and `source_type` `file`;
    - a quote not in the transcript is refused;
    - the vision call's tokens are counted in the document's `model_calls` and tokens;
  - no readable text skips the document, with "no readable text in the image" and no agent call (the agent model's script is untouched);
  - a vision error makes the document `incomplete` and unrecorded, and a second ingest calls vision again;
  - re-ingesting the same bytes is skipped with no vision call; `force=True` transcribes again;
  - bytes changed on disk since the fetch skip the document with "file changed since it was read";
  - a folder with no image never builds a vision model (`get_chat_model` patched to raise for `vision`; the ingest succeeds).
- [ ] `uv run pytest tests/components/vault/test_api.py`: a fully scanned PDF (fake `SourceDocument` with `needs_ocr` and empty text) is skipped with the new reason; a partly scanned one runs and its result carries the `pages ...` ignore line; the existing tests pass.
- [ ] `uv run pytest tests/components/vault/test_conflicts.py`: `same_cgpa` treats `3.71` and `3.71/4.00` as equal, `3.45` and `3.71/4.00` as a clash, `3.71/4.00` and `3.71/5.00` as a clash; a transcript entry with `existing_fact_id` = the stored degree and `cgpa` `3.71` adds evidence and files no question; the V-003 tests pass.
- [ ] `uv run pytest tests/components/vault/test_tools.py` (`VaultRun` directly, no model):
  - `classify_document` accepts the six types and refuses others;
  - `certificate` and `transcript` without `holder_name` are refused;
  - with contact "Hafiz Own": "HAFIZ MUHAMMAD OWN MUSTAFVI" is the user's, "Hafiz Muhammad Mustafvi" asks for an ambiguity question and still allows proposals, "Ayesha Khan" records the whole-document ignore line, and then `propose_fact`, `propose_entry`, `propose_skills` and `propose_contact` are each refused and store nothing; "Mr. H. Own" is the user's;
  - with no contact stored: the reply asks for a question and proposals are allowed;
  - evidence `source_type` is `cv` only for a CV.
- [ ] `uv run pytest tests/components/vault/test_agent.py`, the existing tests updated, plus:
  - the skill listing names `read-cv`, `read-certificate`, `read-document` and `conflict-check`;
  - `classify_document`'s schema has the six types and `holder_name`;
  - the task message for a transcribed document names the image and says the text is a vision transcript;
  - **someone else's certificate end to end:** with the CV facts stored, a fake model that classifies `planted/other_certificate.txt` with holder "Ayesha Khan" and then tries `propose_fact` leaves no new fact and leaves one ignore line in `DocumentResult.ignored`;
  - **fixed-prompt ceiling** reset by the rule in section 6 (measured value in the test comment).
- [ ] `uv run pytest tests/evals/test_eval_cli.py`: `vault eval --dataset files` runs `FILES_SPEC` (harness patched), no flag runs the CV spec, an unknown name exits 1 and lists the names.
- [ ] `uv run pytest tests/components/vault/test_files_eval_spec.py` (new, offline, hand-made outputs): each gate in section 9 scores a passing and a failing output correctly (`type_ok`, `kinds_ok`, `key_facts` with `text` and `starts_with`, `unchanged_ok`, `no_trap`, `ignored_ok` including `no_facts`, `unneeded_questions` against `questions_expected`, `tokens_ok`); the seeding helper stores the 57 facts as `proposed` with their ids and the contact.
- [ ] Manual, live (section 10): one `vault ingest` of each live file into a seeded temporary data folder on the pinned model. Record tokens, model calls, document type, facts, questions and ignore lines per file in `research/notes/2026-12-04_v004_live_eval.md`. **Bring the budget numbers to bitbyte for approval** before writing them into `files_spec.py`.
- [ ] `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval --dataset files`, live, once at the end, with an empty AGENTS.md. Pass when every hard gate passes in every case, `key_facts` >= 0.9, `unneeded_questions` <= 1 per case, and the total is within the approved budget. The table is shown to bitbyte and saved in the live-eval note.
- [ ] `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval` (the CV eval), live, once at the end: every V-003 gate passes, apart from the known `conflicts_found` gap (D47), and the total is <= 300,000 tokens. Saved in the same note.
- [ ] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pre-commit run --all-files` pass.

## Open questions

Resolved by bitbyte on 4 Dec 2026:

1. Project write-up details: Claude chooses them, and they are made up (section 8).
2. Overlap rule: the extra questions for any "Hafiz <someone>" certificate are acceptable, and so is ignoring names that share no word.
3. CV eval: `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval` runs once at the end too. All its V-003 gates must pass, apart from the known `conflicts_found` gap (D47). Its total stays <= 300K.
4. Notes: a made-up file in `evals/samples/` (section 8).
