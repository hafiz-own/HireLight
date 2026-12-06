# Spec V-008: The vault eval (second CV, repeated runs, meaning-based matching)

| | |
|---|---|
| Status | Done (6 Dec 2026). Every PRD section 7 row passes on `cx/gpt-5.6-luna` (`research/notes/2026-12-06_v008_live_eval.md`). Fixes found by the live runs are D52 parts B to E, listed in `plan.md`. Approved by bitbyte 6 Dec 2026 |
| Component | vault (`prd/01-profile-vault.md`) |
| Spec ID | V-008 |
| PRD refs | Vault PRD sections 6 (`V-008-eval`) and 7 (all rows); main PRD section 11 (evals pin one model) |
| Contracts touched | None |
| Foundation touched | `evals/harness.py`: repeated runs, worst-run scores, a preflight hook, per-case outputs saved next to the report |
| Decisions | D52 (this interview); D43 (gold list and matcher), D45 (token budgets), D47 (planted conflicts), D48 (files eval), D49 (GitHub eval), D51 (nomic embeddings), D32 (real fixtures) |

## Goal

One command, `uv run hirelight vault eval --all`, tells bitbyte whether the vault component is done: it runs every vault dataset, repeats the CV cases 3 times, scores a second real CV from someone else in another layout, forgives reworded bullets through a measured embedding match, and prints one table of the PRD section 7 rows.

## User stories

- As bitbyte, I want the vault judged on a CV that is not mine and not in Jake's template, so a pass means it generalises.
- As bitbyte, I want each CV case run 3 times with every hard gate holding on every run, so one lucky run cannot pass the component.
- As bitbyte, I want a bullet the agent reworded (same meaning, different words) to count as found, with every such pair shown so I can audit it.
- As bitbyte, I want each case's outputs saved, so I can open what the agent proposed when a run fails.

## Behaviour

### 1. The second CV case

- Fixture: `fixtures/master/Abdullah-Zulfiqar-resume.pdf` (committed, D52; a classmate's real CV, used with his consent).
- Gold list: `src/hirelight/components/vault/evals/abdullah_gold.json`, 48 facts in `cv_gold.json`'s format (`key`, `kind`, `text`, `parent`, `proven_by`). Its shape follows D52 answer 2: 1 education entry plus a coursework bullet; the Freelance role as one experience entry with 5 bullets; 5 projects (Arch Linux Dotfiles with no bullets); 1 achievement; 3 certificates; 25 skills. Link-label lines are not facts.
- New `dataset.jsonl` line:

```json
{"inputs": {"files": ["fixtures/master/Abdullah-Zulfiqar-resume.pdf"]}, "outputs": {"gold": "abdullah_gold.json", "contact": {"name": "Abdullah Zulfiqar", "email": "abdullahzulfiqar580@gmail.com", "phone": "(+92) 3211227229", "links": {}}}, "metadata": {"case": "second cv pdf"}}
```

- The expected contact has no links. The PDF text has only the labels ("LinkedIn: AbdullahZulfiqar"), and `propose_contact` drops a link whose URL is not in the text.
- Each case names its gold list in `outputs.gold`. The four existing lines get `"gold": "cv_gold.json"`. `recall`, `precision`, `skill_links`, `case_passes` and the conflict gates read the case's own list through `reference_outputs`; the global `gold()` becomes `gold(name)`.
- The `.pdf` token budget (60K, `tokens_ok`) applies unchanged.

### 2. Repeated runs (`evals/harness.py`)

- `EvalSpec` gets `repetitions: int = 1`. The vault CV spec sets 3; files and GitHub keep 1.
- Every example runs `repetitions` times, each in a fresh store (as now).
- **Hard gates** count failing (example, run) pairs, so `== 0 (hard)` means no case fails on any run.
- **Mean metrics** (recall, precision, skill_links, judge) are the mean over all examples and runs. The report adds a `worst` column: the lowest per-run mean (for a `<=` metric, the highest).
- A failure line names its run: `example 5 run 2: case_passes ...`.
- `case_passes` stays hard and per case, so each CV must reach recall >= 0.9 and precision >= 0.95 against its own gold list on every run (D52 answer 3).
- Whether `langsmith.evaluate(num_repetitions=...)` does this is checked in the plan. If it does not, the harness loops.

### 3. Second matching pass: reworded bullets (`evals/matcher.py`)

Runs after the rapidfuzz pass (unchanged) inside `match()`, so every score that uses `match()` sees it.

- **Candidates.** For each matched gold entry: its gold bullets still unmatched, and the proposed bullets under the matched entry still unmatched, of the same kind.
- **Pairing.** Code embeds both sides with `llm.get_embeddings()` (nomic, `search_document:` on both sides, D51) and pairs a gold bullet with a proposed bullet when each is the other's best candidate and the cosine is at least `EMBED_THRESHOLD = 0.82`. Pairing is one-to-one.
- **Scope.** Bullets only. Entries, skills and certificates stay rapidfuzz-only, because near-twins there score 0.85 to 0.96 (D52 answer 4).
- **Shown.** `match()` also returns which pairs came from this pass. `case_passes` and `recall` comments list them as `embed: <gold key> ~ "<proposed text, 50 chars>" 0.87`, so bitbyte can audit each one.
- The cut-off comes from measurement (`research/notes/2026-12-06_v008_eval_interview.md`): distinct bullets under one parent score at most 0.773; real paraphrases score 0.845 and 0.898.

### 4. Ollama preflight

- `EvalSpec` gets `preflight: Callable[[], None] | None`. `run_eval` calls it before the first example and before any model call.
- The vault CV spec's preflight embeds one short string. On any error it raises `EvalError("The vault eval needs Ollama for its second matching pass: start Ollama (nomic-embed-text) and run it again.")`. The CLI prints it and exits 1, as for the other `EvalError`s (D52 answer 5).

### 5. Per-case outputs saved (`evals/harness.py`)

- The harness saves each target's outputs as `<data>/evals/<component>/<UTC timestamp>/<example>-<run>.json`, next to the summary report (now `<timestamp>.json` in the same parent folder, as before). The report gets `outputs_dir`.
- They are stored raw: contact details included, in git-ignored `data/`. They are never uploaded; `--upload` sends what it sends today.
- A target that crashes saves no file. The failure is reported as today: a missing score fails.
- This applies to every component's eval.

### 6. `vault eval --all` and the section 7 table

- `add_eval_command` gets `--all`, which runs the default spec and every `extra` spec in order (vault, files, github). It prints each dataset's table, then a summary table, and exits 0 only if all three pass.
- The vault passes its own section 7 summary function to `add_eval_command` (`summary=`). Each row comes from the three reports:

| PRD section 7 row | Threshold | From |
|---|---|---|
| No unconfirmed fact leaks | 100% | Unit tests, named in the row: `tests/storage/test_profile.py::test_reader_returns_only_confirmed_facts`, `tests/storage/test_search.py::test_search_never_returns_unconfirmed_facts`, `tests/storage/test_search.py::test_facts_for_skill_hides_unconfirmed`. Also the `no_confirmed_facts` gate (vault, files) |
| CV extraction, bitbyte | recall >= 0.9, precision >= 0.95 | vault: mean and worst over the tex, pdf and tex+pdf cases |
| CV extraction, second CV | recall >= 0.9, precision >= 0.95 | vault: mean and worst over the second-CV case |
| Conflict detection | >= 0.9 found; no silent overwrite 100% | vault: `conflicts_found`, `no_overwrite` |
| GitHub summaries | judge >= 4/5 over 10+ repos | github: `judge` |
| Question quality | <= 1 unnecessary question per source | vault: `questions_ok`, `unneeded_questions`; files: `unneeded_questions` |

- The per-CV rows need per-case metrics. The vault spec adds `recall_<case>`/`precision_<case>` style metrics only if the harness cannot group by `metadata.case`. The plan decides which; the table above is the contract.
- `--all` runs the three datasets in one process, one after another. A dataset that raises (for example `EvalError`) is reported as failed and the rest still run.

### 7. Budgets

- Tokens per CV run: the four existing cases measured 281,680. With the second CV (PDF <= 60K) the budget is **<= 360,000 per run**, so **<= 1,080,000** for the 3 runs. The files budget (<= 235,000) and the GitHub budget (<= 350,000) are unchanged. A full `--all` run is at most about 1,665,000 tokens.
- The summary prints each dataset's total against its budget. Over budget fails the summary row `Tokens`. The per-document `tokens_ok` gate stays.
- The PRD's "the vault eval <= 300K" changes to 360K per run (measured at the end of the spec, D52).

## Edge cases and errors

- **Ollama down:** the preflight refuses (section 4). Nothing runs and no tokens are spent.
- **An embedding call fails mid-run:** the evaluator raises, its score is missing, and the harness counts that as a failure. A run never silently falls back to rapidfuzz-only.
- **A case with no gold name:** `load_dataset` validation fails before the run with the line number (`EvalError`).
- **A gold entry the agent split in two** (for example ZAP and Haiku as two projects): the entry matches one of them by rapidfuzz or not at all. Its bullets match only under the matched one, and the other entry and its bullets count as extras. This is accepted. The gold list follows the CV's own shape, which bitbyte checked.
- **A proposed bullet near two gold bullets:** mutual best and one-to-one keep it to one pair at most.
- **`--all` with `--dataset`:** refused with a short message.
- **`--all --upload`:** each dataset is uploaded as today.
- **Repeated runs and the token tracker:** tokens are summed over all runs. The report says `3 runs`.

## Out of scope

- PDF link annotations (the second CV's GitHub and LinkedIn URLs). Reading them changes the file connector, so it would be its own spec.
- More planted conflicts, or conflicts against the second CV (D52 answer 7).
- Repeating the files and GitHub datasets.
- An LLM judge for matching, and cosine for entries, skills and certificates.
- Carried-over items that are not eval work. Each would be a new spec:
  - `TOKENS_PER_REPO` understating small batches.
  - The weak GitHub bullet.
  - The daily `ConfigError` with no saved report.
  - The thread-local `vault_lock`.
  - Skill-boost breadth.

## Judgment criteria

This spec adds no new criterion. It makes PRD section 7 measurable as written: recall and precision for two CVs, each on every run; conflicts; the GitHub judge; question quality. The live `vault eval --all` at the end of the spec decides whether the vault component is done.

## Acceptance checks

Offline (fake models; the autouse fake-embeddings fixture from V-007; `no_ollama` stays on):

- [ ] `uv run pytest tests/components/vault/test_eval_matcher.py`:
  - a reworded bullet above the cut-off pairs under its matched parent, and the pair is reported as `embed`;
  - one below 0.82 does not;
  - a bullet under another entry never pairs;
  - entries, skills and certificates never pair by embedding;
  - pairing is mutual best and one-to-one;
  - the rapidfuzz matches are unchanged.
- [ ] `uv run pytest tests/components/vault/test_eval_spec.py`:
  - each case is scored against the gold list it names;
  - `case_passes` fails a run of the second CV below recall 0.9;
  - the contact check accepts the second CV's contact with no links;
  - the preflight raises `EvalError` with the Ollama message when embeddings fail.
- [ ] `uv run pytest tests/evals/`:
  - with `repetitions=3`, the target runs 3 times per example;
  - one failing run fails a hard gate;
  - the mean and the worst run are reported;
  - failure lines name the run;
  - per-case outputs are saved as `<example>-<run>.json` and the report names the folder;
  - `preflight` runs before the first target call, and its `EvalError` stops the run;
  - a crashing target saves no outputs file and still fails.
- [ ] `uv run pytest tests/evals/test_eval_cli.py tests/components/vault/test_summary.py` (moved from `test_vault_cli.py`, see `plan.md`):
  - `vault eval --all` runs the three specs (fake targets) and prints the section 7 table;
  - it exits 1 when any dataset fails;
  - `--all` with `--dataset` is refused.
- [ ] `abdullah_gold.json`: a test loads it and checks every `parent` and `proven_by` key exists and every `kind` is a `Fact` kind.
- [ ] Gold-list sanity: every gold bullet, skill, certificate and achievement occurs in the extracted PDF text (`find_quote`; checked by hand on 6 Dec, all 41 found). Entry texts are composed from the header line, so they are not checked this way. A test runs `match()` of the gold list against facts built from its own texts and gets recall and precision 1.0.
- [ ] `uv run pytest` (whole suite), `uv run ruff check .`, `uv run ruff format --check .`, `pre-commit run --all-files`.

Live (at the end of the spec only; `LANGSMITH_*` unset; Ollama up; pinned model):

- [ ] `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval --all`. Every row of the section 7 table passes:
  - each CV reaches recall >= 0.9 and precision >= 0.95 on every run;
  - conflicts 4/4 on every run;
  - GitHub judge >= 4.0;
  - question gates at 0 failures;
  - tokens within budget.
  The table, the `embed` pairs and the totals go into `research/notes/2026-12-0X_v008_live_eval.md`, and the eval table is reported to bitbyte (component done, CLAUDE.md section 2).

## Open questions

- None blocking. bitbyte checks `abdullah_gold.json` line by line before approving the spec.
