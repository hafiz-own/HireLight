# Plan V-008: the vault eval (second CV, repeated runs, meaning-based matching)

## Context

The spec (`specs/vault/V-008-eval/spec.md`, D52) was approved when bitbyte asked for this plan. V-008 makes PRD section 7 measurable as written:
- a second real CV (Abdullah's PDF, `abdullah_gold.json`);
- the CV cases run 3 times;
- an embedding pass for reworded bullets;
- one `vault eval --all` command that decides whether the vault component is done.

After plan approval, this file is copied to `specs/vault/V-008-eval/plan.md`, `tasks.md` is written, and the spec status changes to Approved.

## Checked before planning

- **`langsmith` 0.16.6:** `evaluate()` has `num_repetitions: int = 1` (from `inspect.signature`). Each row carries `row["example"]` and `row["run"]`, whose `.outputs` hold the target outputs. The harness uses it and does not loop itself.
- **`_collect`:** `harness._collect` keys rows by example id, so repeats would overwrite each other. It is rewritten to group rows per example in arrival order (arrival order gives the run number).
- **Ollama in unit tests:** the autouse `no_ollama` fixture patches `hirelight.components.vault.store.get_embeddings` only. So `spec.py` calls `vault_store.get_embeddings()` through the module, not `from hirelight.llm import get_embeddings`, and unit tests stay offline.
- **`KeywordEmbeddings` (tests):** it gives every keyword-less text the same vector, so the second pass would pair any leftover bullets. Spec tests that expect a miss pass their own `embed` fake. Matcher tests always pass an explicit fake.
- **No new dependencies.** Cosine is computed in plain Python; one line uses `math.fsum`/`math.sqrt` (no numpy).

## Files and changes

### Foundation: `src/hirelight/evals/harness.py`

- `EvalSpec`: add `repetitions: int = 1` and `preflight: Callable[[], None] | None = None`.
- `run_eval`:
  - calls `spec.preflight()` first, after pinning and before `evaluate`;
  - passes `num_repetitions=spec.repetitions`;
  - saves each row's `run.outputs` raw to `<data>/evals/<component>/<ts>/<example>-<run>.json`. Rows whose run has an error are skipped.
- `_collect`: returns `list[CaseScores]`. `CaseScores(BaseModel)` holds `example` (1-based), `run` (1-based), `case` (`metadata.case` or `""`), `scores: dict[str, float]`, `comments: dict[str, str]` and `error`. A missing row stays a failure, as now.
- `_judge`:
  - **hard gates:** the score is the number of failing (example, run) pairs;
  - **means:** over all pairs;
  - **new `worst`:** the lowest per-run mean, or the highest for `<=`.
- `ExampleFailure` gets `run: int = 1`.
- `MetricResult` gets `worst: float | None = None`.
- `EvalReport` gets:
  - `repetitions`;
  - `cases: list[CaseScores]`, with comments masked like failures, so `--all` summaries can group by case;
  - `outputs_dir: str | None`.
- `format_report`:
  - adds a `worst` column when repetitions > 1;
  - shows `example 5 run 2` in failure lines;
  - prints the outputs folder.
- `add_eval_command(app, spec, extra=None, summary=None)`:
  - **`--all`** runs `spec` and then every `extra` spec. A dataset that raises `EvalError`, `ModelNotPinnedError` or `ConfigError` is printed as failed and the rest still run.
  - **Output:** it prints each table, then `summary(reports)` when given.
  - **Exit code:** 0 only if every dataset and the summary pass.
  - `--all` together with `--dataset` is refused.
  - `summary: Callable[[dict[str, EvalReport | None]], tuple[str, bool]]`.
- `src/hirelight/evals/__init__.py`: export `CaseScores`.

### `src/hirelight/components/vault/evals/matcher.py`

- **`_assign`:** gets `score: Callable[[GoldFact, Fact], float]` and `threshold` parameters, so the rapidfuzz pass and the embedding pass share it. Taking the highest pair first is the same as repeated mutual-best pairing, and it keeps pairs one-to-one.
- **`EMBED_THRESHOLD = 0.82`**, with a comment pointing to the research note.
- **`match_details(gold, proposed, embed=None) -> tuple[dict[str, str], dict[str, float]]`:**
  - runs the rapidfuzz pass exactly as today;
  - then, if `embed` is given, for each matched gold entry, runs `_assign` with cosine over its unmatched gold bullets and the unmatched proposed bullets under the matched entry, same kind;
  - all candidate texts are embedded in one `embed(texts)` call;
  - returns `(matched, embed_pairs)`, where `embed_pairs` maps gold key to cosine.
- **`match(gold, proposed, embed=None)`** is `match_details(...)[0]`, so existing callers keep working.
- **`scores(gold, proposed, embed=None)`** passes `embed` through.
- **`Embed = Callable[[list[str]], list[list[float]]]`** type alias.

### `src/hirelight/components/vault/evals/spec.py`

- **`gold(name="cv_gold.json")`:** cached per name. A `_gold(reference_outputs)` helper reads `reference_outputs["gold"]`.
- **`_embed(texts)`:** `vault_store.get_embeddings().embed_documents(texts)`.
- **Evaluators use the case's gold list and `_embed`:** `recall`, `precision`, `skill_links`, `case_passes`, `_planted`, `conflicts_found` and `unneeded_questions`. Each gains `reference_outputs` where it lacks it.
- **Comments:**
  - `case_passes` and `recall` list `embed: <key> ~ "<text 50>" 0.87`;
  - the recall comment always shows the pairs, even on a pass, so bitbyte can audit them.
- **`_preflight()`:**
  1. checks that every dataset line has a `gold` that exists in `HERE`, otherwise `EvalError("dataset line N: ...")`;
  2. embeds `"ping"` and turns any exception into the spec's Ollama `EvalError`.
- **`SPEC`:** `repetitions=3`, `preflight=_preflight`.
- **Token budgets:** `TOKEN_BUDGET_PER_RUN = 360_000` is used by the summary.

### New `src/hirelight/components/vault/evals/summary.py`

- `section7(reports) -> tuple[str, bool]` builds the spec's section-7 table from the three reports.
- **Unit-test row:** prints the three test ids. It does not run them, and it needs no score.
- **CV rows:**
  - group `report.cases` by `case` ("second cv pdf" vs the bitbyte cases tex, pdf, tex then pdf);
  - mean and worst per-run recall and precision for each group;
  - pass when both hold on every run (that is, `case_passes` failures in that group are 0).
- **Conflicts row:** `conflicts_found` and `no_overwrite` metrics (hard failures 0).
- **GitHub row:** the `judge` metric of the github report.
- **Questions row:** `questions_ok` and `unneeded_questions` (vault) and `unneeded_questions` (files) at 0.
- **Tokens row:** each report's token sum against its budget: vault 360K × repetitions, files `files_spec.TOTAL_BUDGET`, github `github_spec`'s budget constant (reuse the existing names).
- A missing report (the dataset raised) fails its rows with "did not run".

### `src/hirelight/components/vault/evals/dataset.jsonl`

- The 4 lines get `"gold": "cv_gold.json"`.
- A new 5th line holds the second CV, exactly as in spec section 1.

### `src/hirelight/components/vault/cli.py`

- `add_eval_command(app, SPEC, extra={...}, summary=section7)`.

### Docs

- `prd/01-profile-vault.md`: section 4 limits (the vault eval at most 360K per run, 3 runs) and section 6 row (second CV named, `--all`). The final numbers are filled in after the live run.
- `research/notes/2026-12-0X_v008_live_eval.md` and the `SESSION.md` handoff come at the end.

## Contracts

None. `EvalReport` is a harness model, not a shared contract.

## Tests (written first)

### `tests/components/vault/test_eval_matcher.py`

Uses a fake `embed` that returns fixed vectors per text.
- A reworded bullet at cosine 0.9 under a matched parent pairs and appears in `embed_pairs`.
- At 0.8 it does not pair.
- A bullet under a different entry never pairs.
- Entries, skills and certificates never pair by embedding, even at 1.0.
- One proposed bullet near two gold bullets pairs once (one-to-one, best first).
- `embed=None` keeps today's results: the existing tests are unchanged.
- `embed` is called once per `match_details` call.

### `abdullah_gold.json`

In `test_eval_matcher.py`:
- every `parent` and `proven_by` key exists, and every kind is a `Fact` kind;
- the gold list matched against itself gives recall, precision and skill_links of 1.0;
- every bullet, skill, certificate and achievement text passes `find_quote` against the PDF's extracted text (`FilesConnector`, offline).

### `tests/components/vault/test_eval_spec.py`

- `recall` and `case_passes` score against the gold list named in `reference_outputs`.
- `case_passes` fails the second CV at recall below 0.9.
- `contact_ok` accepts the second CV's contact with empty links.
- `_preflight` raises the Ollama `EvalError` when embeddings raise (monkeypatched).
- `_preflight` raises for a line with no gold or an unknown gold.
- The `embed` pairs appear in the recall comment.

### `tests/evals/test_harness.py`

Uses the toy spec.
- With `repetitions=3` the target runs 3 times per example.
- One failing run makes a hard gate fail with score 1, and its failure says run N.
- `worst` is the lowest per-run mean.
- Outputs files `1-1.json` … `3-3.json` exist and the report has `outputs_dir`.
- A crashing target writes no file and the gate fails.
- `preflight` runs before the target, and its `EvalError` stops the run before any target call.
- `cases` carries `metadata.case`.

### `tests/evals/test_eval_cli.py`

Uses the dummy component.
- `--all` runs both specs and prints the summary.
- It exits 1 when one dataset fails or raises, and still runs the other.
- `--all` together with `--dataset` is refused.

### `tests/components/vault/test_summary.py`

Built from hand-made `EvalReport`s.
- Every row passes on good reports.
- A second-CV run with `case_passes` failing fails only that row.
- Missing github report means its row says "did not run" and fails.
- Tokens over budget fail the tokens row.

## Order of tasks (for `tasks.md`)

1. Harness: repetitions, `CaseScores`, `worst`, run in failures (tests first).
2. Harness: preflight and per-case outputs (tests first).
3. Harness: `--all` and `summary=` in `add_eval_command` (tests first).
4. Matcher: parametrised `_assign`, `match_details`, embed pass (tests first).
5. Gold-list tests for `abdullah_gold.json`.
6. Vault spec: per-case gold, `_embed`, comments, preflight, `repetitions=3`; the dataset gets gold names plus the 5th line.
7. `summary.py` and the CLI wiring.
8. Full offline verify (`uv run pytest`, `ruff check`, `ruff format --check`, `pre-commit`), then commit.
9. Live: `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval --all` with `LANGSMITH_*` unset and Ollama up; write the live note, update the PRD numbers, report the eval table, commit.
10. Handoff: `research/SESSION.md`.

## Verification

- Offline: `uv run pytest` (whole suite, Ollama never reached), `uv run ruff check .`, `uv run ruff format --check .`, `pre-commit run --all-files`.
- Live (end only): `vault eval --all`. Every section-7 row passes, the `embed` pairs are audited by hand in the note, and the totals stay within 1.08M (vault) + 235K + 350K.

## Risks

- **Abdullah's CV:** this live case may fail precision if the agent splits the ZAP & Haiku project or makes facts from link labels. That would be a finding to report, not a reason to loosen the gold list without bitbyte.
- **Run cost:** the full live run is about 1.6M tokens on the free tier, so it runs once and is rerun only after a fix.

## Changes during implementation

- **The missing-gold check** is in the vault preflight (`spec._preflight`), not in the shared `load_dataset`. The `gold` key is a vault concern, so the harness stays generic. A missing or unknown gold list still stops the run before any model call.
- **`--all` CLI tests** live in `tests/evals/test_eval_cli.py`, on the dummy component, and in `tests/components/vault/test_summary.py`. `vault eval --help` lists `--all`. No vault-specific CLI test was added: the wiring is one line in `vault/cli.py`.
- **Evaluators default to `cv_gold.json`** when `reference_outputs` has no `gold`. Existing hand-made tests keep working; the preflight still requires every dataset line to name its gold list.
- **The gold list has 41 quoted texts, not 40.** The 40 in the spec draft was a miscount.
- **Live smoke check of the second CV** (about 41K tokens; bitbyte chose "smoke first"). The first run scored recall 0.77, precision 0.71, and `contact_ok` failed. bitbyte decided the fixes (D52, part B):
  - **Gold list:** project entries are written as bare names, because the agent writes `<name> project built with <tech>` and puts the dates in details. Arch Linux Dotfiles is kind `other`.
  - **read-cv skill:** a sub-heading inside an entry is not a bullet. A link label with no URL is not a fact. A bare handle is not a contact link.
  - **`propose_contact`** refuses a link whose host has no dot (`links.<key> (not a URL)`), with a test.

  After the fixes: recall 1.00, precision 1.00, all gates pass, 41,846 tokens.
- **After the first live `--all`** (D52 part C; `research/notes/2026-12-06_v008_live_eval.md`):
  - `propose_skills` refuses an interests or hobbies line (`_INTERESTS` in `tools.py`), with a test.
  - `case_passes` passes a planted case with "judged by the conflict gates".
  - `conflicts_found` scores the share found. Its threshold is a mean (>= 0.9) over the planted case's runs, through the new generic `Threshold.cases` (harness, with a test).
  - The summary's conflicts row shows the share and the worst run.
- **After the rerun** (D52 part D): `VaultRun._withdraw_repeats` runs when `ask_question` files a new question. It removes this run's own proposed facts that repeat an option's text, using the new `storage.delete_fact`. Two tests: it withdraws within the run, and never touches an earlier document's fact.
- **Budgets** (D52 part E): `.pdf` 78K and CV dataset 380K per run, set from 18 PDF runs and 3 dataset runs.
- **Eval store** (D52 part F): `spec.eval_store()`, an in-memory `SqliteStore` (locked), replaces `InMemoryStore` in the CV, files and GitHub targets, after a parallel tool-call race crashed a live GitHub batch.
- **Variant-project pointer** (D52 part G): `VaultRun._variant_of` in `_record`, with three tests (pointer, override by repeating the call, no pointer for one-word names).
