# Spec F-008: Eval harness

| | |
|---|---|
| Status | Approved (4 Dec 2026) |
| Component | foundation (`prd/00-foundation.md`) |
| Spec ID | F-008 |
| PRD refs | Main PRD section 11 (evals and judgment); Foundation section 2 (eval harness, test helpers), section 3 item 5 (`evals/`), section 5 (F-008 acceptance); CLAUDE.md sections 6 (pinning, tokens, tracing), 10 (fake model), 11 (`hirelight <component> eval`); D35 (trace masking deferred here) |
| Contracts touched | None. `EvalSpec`, `Threshold` and `EvalReport` are harness types in `evals/`, not data exchanged between components |
| Decisions | D39; research in `research/notes/2026-12-04_langsmith_evals.md` |

## Goal

Every component can prove it meets its judgment criteria with one command, `uv run hirelight <component> eval`. The command runs the component's committed dataset through LangSmith's `evaluate()` (offline by default), compares each metric to its threshold, prints a pass/fail table, saves the report and exits 1 on any failure. Shared test helpers and PII-masked LangSmith traces come with it.

## User stories

- As a component author, I write `evals/<component>/dataset.jsonl`, a target function, evaluators and thresholds in one `EvalSpec`, then call `add_eval_command(app, SPEC)`, and `hirelight <component> eval` works.
- As the user, I run the eval without any LangSmith key and see a table. With `--upload`, the same run appears in LangSmith for comparison.
- As the Tailor, I use `llm_judge("recruiter", criteria=...)` to score outputs with the `judge` model, and the run refuses to start unless one model is pinned.
- As any component's tests, I use `hirelight.testing.FakeChatModel` instead of writing my own fake.
- As the user, when LangSmith tracing is on, my email, phone and CNIC never reach LangSmith.

## Behaviour

### Types (`src/hirelight/evals/`)

`evals/` is a package: `harness.py`, `judge.py` and an `__init__.py` that re-exports them.

- `Threshold` (Pydantic): `metric: str`, `op: Literal[">=", "<=", "=="]`, `value: float`, `hard: bool = False`.
  - A normal threshold compares the metric's **mean** score over all examples.
  - A hard threshold compares the **count of failing examples** (score 0 or False) instead, as in `Threshold(metric="no_fabrication", op="==", value=0, hard=True)`, which means "no example may fail".
- `EvalSpec` (dataclass), with the fields:
  - `component: str`;
  - `dataset: Path` (JSONL);
  - `target: Callable[[dict], dict]`, which takes an example's inputs and returns outputs;
  - `evaluators: list[Callable]` in the LangSmith signature `(inputs, outputs, reference_outputs) -> {"key", "score", "comment"?}`; any subset of those parameter names works;
  - `thresholds: list[Threshold]`;
  - `uses_model: bool = False`.
- `MetricResult`: `metric`, `score` (mean, or failure count for hard metrics), `threshold`, `passed`.
- `EvalReport` (Pydantic): `component`, `started_at`, `pinned_model: str | None`, `examples: int`, `metrics: list[MetricResult]`, `failures: list[ExampleFailure]` (example index, metric, comment), `tokens: dict[str, int]`, `passed: bool`.

### Dataset (`load_dataset(path) -> list[Example]`)

- JSONL, one object per line: `{"inputs": {...}, "outputs": {...}, "metadata": {...}}`. `outputs` and `metadata` are optional. Blank lines are skipped.
- Each line becomes a `langsmith.schemas.Example` with a stable id: a UUID5 of the dataset name and the line's content. That way the same line keeps its id across runs, which `--upload` relies on.
- A missing file, a line that isn't JSON or an object without `inputs` raises `EvalError` naming the file and line number.

### Running (`run_eval(spec, *, upload=False, settings=None) -> EvalReport`)

1. If `spec.uses_model`, `pinned_model(settings)` must succeed (else `ModelNotPinnedError`, raised before anything runs). The pinned name goes into the report.
2. `configure_tracing()`.
3. Loads the dataset and calls `langsmith.evaluate(spec.target, data=examples, evaluators=spec.evaluators, upload_runs=upload, experiment_prefix=spec.component, max_concurrency=1)`, inside `track_usage(spec.component)` so token totals are recorded.
   - With `upload=True`, it first creates the LangSmith dataset `hirelight-<component>` if missing and adds any examples whose ids are not there yet. The run then uses that dataset name, so LangSmith links the experiment to it.
   - `upload=True` without `LANGSMITH_API_KEY` raises `EvalError("--upload needs LANGSMITH_API_KEY")` before running.
4. Collects every row's evaluation results:
   - a `True`/`False` score counts as 1/0;
   - a metric named in thresholds but returned by no evaluator fails with `score=None` and the comment "no scores";
   - an evaluator or target error on an example counts as a failure (score 0) for each of that spec's metrics on that example, with the error as the comment.
5. Computes each `MetricResult` and `passed` (all thresholds pass).
6. Saves the report as JSON to `<HIRELIGHT_DATA_DIR>/evals/<component>/<UTC timestamp>.json` and returns it.

### Report (`format_report(report) -> str`)

```
Eval: toy  (3 examples, model: not used)
metric           score   threshold   result
exact_match      0.67    >= 0.60     PASS
no_bad_words     0       == 0 (hard) PASS

Failures:
  example 2  exact_match: expected '7', got '6'
Saved: data/evals/toy/20261204T101500Z.json
```

### CLI (`add_eval_command(app, spec)`)

- Adds `eval` to a component's Typer app, with an `--upload` option.
- Runs `run_eval`, prints `format_report`, and exits 1 if the report failed.
- `ModelNotPinnedError` and `EvalError` print one line and exit 1.
- So a component's `cli.py` needs one line to get `uv run hirelight <component> eval`.

### LLM judge (`evals/judge.py`)

- `Verdict` (Pydantic): `score: float` (0 to 1), `reasoning: str`.
- `llm_judge(name, criteria, *, model=None) -> evaluator`. The evaluator:
  - builds a prompt from the criteria, the inputs, the outputs and the reference outputs (when present);
  - calls `(model or get_chat_model("judge")).with_structured_output(Verdict, method="function_calling")`;
  - returns `{"key": name, "score": verdict.score, "comment": verdict.reasoning}`.
- The model is created lazily on first call, so building a spec never needs keys.
- An `EvalSpec` that uses a judge must set `uses_model=True`, and the harness then enforces pinning. `llm_judge` marks its evaluator with `uses_model = True`, and `run_eval` treats any such evaluator as `uses_model`, so pinning cannot be forgotten.

### Test helpers (`src/hirelight/testing.py`)

- `FakeChatModel(GenericFakeChatModel)`: `bind_tools` returns `self` (CLAUDE.md section 10).
- `tool_call(name, args, id="call_1") -> AIMessage`: an AI message carrying one tool call, for scripting agents and structured output.
- The existing private fakes in `tests/test_approvals.py` move to it. It lives in `src/` so component tests can import it; it imports nothing heavier than `langchain_core`.

### Trace masking (`log.configure_tracing()`)

- When `LANGSMITH_TRACING` is true (read by langsmith from the environment), it registers a LangSmith client whose anonymizer is `create_anonymizer(mask_pii)`, via `langsmith.run_trees.configure(client=...)`. It is safe to call more than once.
- With tracing off it does nothing (no client, no network).
- It is called from the CLI root callback next to `setup_logging()`, and by `run_eval`.

### The toy eval (the F-008 acceptance)

- `tests/evals/toy/dataset.jsonl`: three arithmetic questions.
- The target uses `FakeChatModel` to "answer". It is scripted so one answer is wrong.
- Evaluators: `exact_match` (code), plus an `llm_judge` backed by `FakeChatModel` (scripted verdicts).
- Thresholds: `exact_match >= 0.6`; a hard `no_empty_answer == 0`.
- The test pins a fake model name via `LLM_EVAL_MODEL`, because the judge marks the spec `uses_model`.
- A dummy component in the test (the F-005 `make_component` fixture) wires it with `add_eval_command`, so `hirelight dummy eval` is exercised end to end.

## Edge cases and errors

- **Empty dataset:** `EvalError("dataset is empty")`.
- **No thresholds:** allowed; the report shows the means and `passed=True`. Components are expected to define thresholds (their PRD), but the harness doesn't force it.
- **Missing scores:** a threshold metric with no score on an example (the evaluator raised, the target raised, or the key was not returned) counts as a failure on that example (score 0, comment "no score" or the error). LangSmith drops a crashed evaluator's result, so a missing score cannot be told apart from a crash (found while planning).
- **Upload without a key:** a one-line error, before any model call.
- **A pinned model that isn't reachable** (live runs only): each example's target error becomes a failure, so the run still finishes and reports.
- **Reports and traces never print secrets.** Report comments go through `mask_pii`.
- **Unit tests** never touch the network or a real model, and never touch real `data/` (`isolated` fixture).

## Out of scope

- Components' own datasets, evaluators and thresholds (each component's cycle).
- Pairwise or summary evaluators, repetitions and concurrency tuning (add when a component needs them).
- LangSmith online evaluators and annotation queues.
- `openevals` (not installed; `llm_judge` covers the need).
- A web view of reports (Orchestrator).

## Judgment criteria

- Foundation section 5: "a toy eval runs with a fake model and prints pass/fail". Checked by a test.
- PRD section 11: evals pin one model. A test proves an eval with a judge refuses to run without `LLM_EVAL_MODEL`.
- CLAUDE.md rule 7 (privacy): a test proves traced inputs are masked by the anonymizer.

## Acceptance checks

- [ ] `uv run pytest tests/evals/test_harness.py`, covering:
  - **toy eval:** `run_eval` on the toy spec gives 3 examples, `exact_match` mean 0.67 PASS against `>= 0.6`, and the hard gate PASS; the failing example is listed; a report file is written under the temp data folder;
  - the toy eval with `>= 0.9` FAILs, and `passed` is False;
  - a hard gate fails when one example fails;
  - a threshold for a metric no evaluator returns fails with "no scores";
  - a target that raises on one example counts as a failure there, and the run completes;
  - `uses_model` (set explicitly, or implied by an `llm_judge` evaluator) without `LLM_EVAL_MODEL` raises `ModelNotPinnedError` before the target is called;
  - `load_dataset` gives stable ids across loads, and raises `EvalError` with the line number for bad JSON and for a missing `inputs`;
  - an empty dataset raises;
  - `--upload` without `LANGSMITH_API_KEY` raises `EvalError` before running.
- [ ] `uv run pytest tests/evals/test_judge.py`: with a `FakeChatModel` scripted to return a `Verdict` tool call, the judge returns `{"key", "score", "comment"}`; the prompt includes the criteria, outputs and reference.
- [ ] `uv run pytest tests/evals/test_eval_cli.py`: a dummy component with `add_eval_command` gives `hirelight dummy eval`, which prints the table with PASS/FAIL and exits 0 when passing, 1 when a threshold fails, and 1 with one line when the model is not pinned.
- [ ] `uv run pytest tests/test_log.py::test_tracing_masks_pii`: with `LANGSMITH_TRACING=true`, `configure_tracing()` sets a client whose anonymizer masks an email and phone in a nested payload, and `LangChainTracer().client` is that client. With tracing off, no client is configured.
- [ ] `uv run pytest tests/test_testing.py`: `FakeChatModel.bind_tools` returns itself; `tool_call()` builds a parseable tool call. `tests/test_approvals.py` uses the shared fake.
- [ ] `uv run pytest -m live tests/evals/test_judge_live.py`: `llm_judge` on the pinned OmniRoute model returns a score between 0 and 1 for one example. `tests/evals/test_upload_live.py` uploads the toy dataset and experiment, and skips without a real `LANGSMITH_API_KEY`.
- [ ] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files` pass.

## Open questions

None. Interview answers (4 Dec 2026): all defaults (D39).
