# Plan F-008: Eval harness

## Context

Spec `specs/foundation/F-008-eval-harness/spec.md` (approved by "go ahead and plan it", 4 Dec 2026; D39; research `research/notes/2026-12-04_langsmith_evals.md`). Every component needs `uv run hirelight <component> eval`: it runs a committed JSONL dataset through LangSmith `evaluate()` (offline by default), checks thresholds, prints a PASS/FAIL table, saves a report, and exits 1 on any failure. F-008 also adds:

- a shared fake chat model;
- an LLM-judge evaluator factory;
- PII-masked LangSmith traces (deferred from D35).

This is the last Foundation spec. Shape: plain Python (D27). Branch: `spec/F-008-eval-harness`.

First step after approval: copy this plan to `specs/foundation/F-008-eval-harness/plan.md`, mark the spec Approved, and write `tasks.md`.

## Verified before planning (scratch runs, 4 Dec 2026)

- **Offline runs work.** `evaluate(target, data=[Example...], evaluators=[...], upload_runs=False, max_concurrency=1)` runs with no key. Each row is `{"run", "example", "evaluation_results"}`, and results have `.key`, `.score` and `.comment`.
- **A target error** sets `row["run"].error`. Evaluators that read `outputs[...]` then crash, and LangSmith logs the traceback and drops their result.
- **An evaluator error** also leaves no result for that example, so the harness can't tell it apart from "no score". **Spec change:** any threshold metric that is missing on an example counts as a failure on that example (score 0, comment "no score"). This replaces the spec's "Uneven scores: mean over the scored examples" line. It is the safe reading for gates like `no_fabrication`. I'll edit that line of the spec in task 1.
- **Masking:**
  - `langsmith.run_trees.configure(client=Client(anonymizer=create_anonymizer(mask_pii)))` makes `LangChainTracer().client` our client;
  - `configure(client=None)` clears it;
  - `Client._anonymizer` holds the function.
- **Upload APIs:** `Client.has_dataset`, `create_dataset`, `list_examples` and `create_examples` exist in 0.16.6.
- **Judge:** `FakeChatModel` with `with_structured_output(Verdict, method="function_calling")` parses a scripted tool call. It also works live on OmniRoute.

## Files

| File | Change |
|---|---|
| `src/hirelight/testing.py` | New: `FakeChatModel`, `tool_call()` |
| `src/hirelight/log.py` | Add `configure_tracing()` |
| `src/hirelight/cli.py` | Root callback calls `configure_tracing()` after `setup_logging()` |
| `src/hirelight/evals/__init__.py` | Re-exports |
| `src/hirelight/evals/harness.py` | `EvalError`, `Threshold`, `EvalSpec`, `MetricResult`, `ExampleFailure`, `EvalReport`, `load_dataset`, `run_eval`, `format_report`, `add_eval_command` |
| `src/hirelight/evals/judge.py` | `Verdict`, `llm_judge` |
| `tests/evals/toy/dataset.jsonl` | 3 arithmetic examples |
| `tests/evals/conftest.py` | Fixtures `toy_spec` (factory) and `pinned` (sets `LLM_EVAL_MODEL`) |
| `tests/evals/test_harness.py`, `test_judge.py`, `test_eval_cli.py`, `test_judge_live.py`, `test_upload_live.py` | New |
| `tests/test_testing.py` | New |
| `tests/test_log.py` | Add `test_tracing_masks_pii`, `test_tracing_off_configures_nothing` |
| `tests/test_approvals.py` | Drop `_FakeModel`; use `hirelight.testing` |

The package is `src/hirelight/evals/`, as the spec says. CLAUDE.md lists a top-level `evals/` for shared harness helpers, but those must be importable from components, so they live in the package. Components keep their own `evals/` folders.

## Code

### `testing.py`

```python
class FakeChatModel(GenericFakeChatModel):
    """Scripted chat model for tests; tools are accepted and ignored (CLAUDE.md section 10)."""

    def bind_tools(self, tools: Any, **kwargs: Any) -> FakeChatModel:
        return self


def tool_call(name: str, args: dict[str, Any], id: str = "call_1") -> AIMessage:
    """An AI message carrying one tool call, to script agents and structured output."""
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": id}])
```

### `log.configure_tracing()`

```python
def configure_tracing() -> None:
    """When LangSmith tracing is on, send traces through a client that masks PII."""
    if not tracing_is_enabled():  # langsmith.utils; reads LANGSMITH_TRACING
        return
    client = Client(anonymizer=create_anonymizer(mask_pii))
    run_trees.configure(client=client)
```

- `Client()` makes no request at construction, so calling this more than once just replaces the client.
- A test fixture resets it with `run_trees.configure(client=None)`.

### `evals/harness.py`

- `EvalError(Exception)`.
- `Threshold(BaseModel)`: as in the spec. `describe()` gives `">= 0.60"` or `"== 0 (hard)"`. `passes(score) -> bool` uses `operator.ge`, `le` or `eq`.
- `@dataclass EvalSpec`: `component`, `dataset: Path`, `target`, `evaluators: list[Callable]`, `thresholds: list[Threshold] = field(default_factory=list)`, `uses_model: bool = False`.
  - Property `needs_pinning`: `uses_model or any(getattr(e, "uses_model", False) for e in evaluators)`.
- `MetricResult(BaseModel)`: `metric`, `score: float | None`, `scored: int`, `threshold: Threshold | None`, `passed: bool`.
- `ExampleFailure(BaseModel)`: `example: int` (1-based line order), `metric`, `comment`.
- `EvalReport(BaseModel)`: as in the spec, plus `saved_to: str | None`.
- `load_dataset(path) -> list[Example]`:
  - for each line, `json.loads`; requires a dict with a dict `inputs`;
  - `Example(id=uuid5(NAMESPACE_URL, f"{path.stem}:{line.strip()}"), inputs=..., outputs=..., metadata=..., dataset_id=uuid5(NAMESPACE_URL, path.stem))`;
  - errors give `EvalError(f"{path}:{n}: ...")`; an empty file gives `EvalError(f"{path}: dataset is empty")`.
- `_scores(rows) -> list[dict[str, tuple[float, str]]]`: one dict per example, mapping `key` to `(float(score), comment or "")`. `True` and `False` become 1.0 and 0.0. Rows are sorted back into dataset order by example id, because `evaluate` yields rows as they finish.
- `_metric(threshold, per_example, errors) -> (MetricResult, list[ExampleFailure])`. For each example, the score is missing if `run.error` is set or the key is absent. A missing score counts as a failure with comment `run.error` or `"no score"`; the same goes for a score of 0.
  - Normal threshold: score = mean over all examples (missing counts as 0).
  - Hard threshold: score = count of failures.
  - If no example produced the key at all: `score=None`, `passed=False`, failure comment `"no scores"`.
  - Comments go through `mask_pii`.
- Metrics returned by evaluators but absent from the thresholds are shown as means with no threshold (they always pass).
- `run_eval(spec, *, upload=False, settings=None) -> EvalReport`:
  1. `pinned = pinned_model(settings) if spec.needs_pinning else None`, which raises before anything runs;
  2. `upload` without `os.environ.get("LANGSMITH_API_KEY")` raises `EvalError`;
  3. `configure_tracing()`; `examples = load_dataset(spec.dataset)`;
  4. `data = _sync_dataset(spec.component, examples) if upload else examples`;
  5. `with track_usage(spec.component) as usage: rows = list(evaluate(spec.target, data=data, evaluators=spec.evaluators, upload_runs=upload, experiment_prefix=f"hirelight-{spec.component}", max_concurrency=1))`;
  6. builds the report; `tokens = {model: c["total_tokens"] for model, c in usage.usage_metadata.items()}`;
  7. `_save(report, StorageSettings().hirelight_data_dir)` writes `evals/<component>/<%Y%m%dT%H%M%SZ>.json` and sets `saved_to`.
- `_sync_dataset(component, examples) -> str`:
  - `client = Client()`, `name = f"hirelight-{component}"`;
  - creates the dataset if `not client.has_dataset(dataset_name=name)`;
  - `existing = {e.id for e in client.list_examples(dataset_name=name)}`;
  - `client.create_examples(dataset_name=name, examples=[{"id", "inputs", "outputs", "metadata"} for new ones])`;
  - returns `name`.
  - On upload, rows map back by `example.id`, which is the same UUID5 we gave.
  - Exercised only by the live test.
- `format_report(report) -> str`: the table from the spec, with fixed-width f-strings, then failures and `Saved:`.
- `add_eval_command(app, spec)`:

```python
def add_eval_command(app: typer.Typer, spec: EvalSpec) -> None:
    """Give a component `hirelight <component> eval [--upload]`."""

    @app.command("eval")
    def eval_command(
        upload: bool = typer.Option(False, help="Sync dataset and results to LangSmith."),
    ) -> None:
        """Run this component's eval and print the pass/fail table."""
        try:
            report = run_eval(spec, upload=upload)
        except (EvalError, ModelNotPinnedError) as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(1) from error
        typer.echo(format_report(report))
        raise typer.Exit(0 if report.passed else 1)
```

The component's Typer app must have at least two commands to avoid Typer collapsing a one-command app. That quirk is already handled by the F-005 group: components are added with `add_typer`.

### `evals/judge.py`

```python
class Verdict(BaseModel):
    """A judge's verdict on one output."""

    score: float = Field(ge=0, le=1, description="0 = fails the criteria, 1 = fully meets them")
    reasoning: str = Field(description="One or two sentences on why")


def llm_judge(name: str, criteria: str, *, model: BaseChatModel | None = None) -> Callable:
    """An evaluator that asks the `judge` model to score outputs against `criteria`."""
    judge = None

    def evaluator(inputs: dict, outputs: dict, reference_outputs: dict | None = None) -> dict:
        nonlocal judge
        judge = judge or (model or get_chat_model("judge")).with_structured_output(
            Verdict, method="function_calling"
        )
        verdict = judge.invoke(_prompt(criteria, inputs, outputs, reference_outputs))
        return {"key": name, "score": verdict.score, "comment": verdict.reasoning}

    evaluator.__name__ = name
    evaluator.uses_model = True  # run_eval then refuses to start without LLM_EVAL_MODEL
    return evaluator
```

`_prompt` gives `[SystemMessage(criteria rubric), HumanMessage("Input: ...\nOutput: ...\nReference: ...")]` with JSON dumps. The reference is omitted when it is `None` or empty.

## Contracts touched

None (harness types are not contracts).

## Tests

`tests/evals/conftest.py`:

- `toy_spec(**overrides) -> EvalSpec`, a factory:
  - the target uses `FakeChatModel(messages=iter([AIMessage("4"), AIMessage("6"), AIMessage("6")]))` for `2+2`, `3+3` and `3+4` (expected `4`, `6`, `7`), so one answer is wrong;
  - evaluators: `exact_match`, `no_empty_answer` and `llm_judge("helpful", ..., model=FakeChatModel(scripted Verdict tool calls))`;
  - thresholds: `exact_match >= 0.6`, hard `no_empty_answer == 0`;
  - `dataset=tests/evals/toy/dataset.jsonl`.
- `pinned`: `monkeypatch.setenv("LLM_EVAL_MODEL", "fake-pinned")`.
- `isolated` (F-005) points `HIRELIGHT_DATA_DIR` into `tmp_path`, so reports land there.

The target builds its fake at spec creation, and `max_concurrency=1` keeps the order of answers deterministic.

`tests/evals/test_harness.py`:

| Test | Proves |
|---|---|
| `test_toy_eval_passes` | 3 examples, exact 0.67 PASS, hard PASS, failure "example 3" listed, report file exists and parses, `pinned_model == "fake-pinned"` |
| `test_threshold_too_high_fails` | `>= 0.9` gives FAIL, `passed` False |
| `test_hard_gate_fails_on_one_failure` | `no_empty_answer` with one empty answer |
| `test_metric_without_scores_fails` | threshold on an unknown metric: `score None`, "no scores" |
| `test_target_error_counts_as_failure` | target raises on example 2; run completes; failure comment has the error |
| `test_evaluator_error_counts_as_failure` | missing score gives a failure |
| `test_pinning_required` | parametrized explicit `uses_model` / implied by `llm_judge`: `ModelNotPinnedError`, target never called (spy) |
| `test_dataset_stable_ids` | |
| `test_dataset_errors` | parametrized bad JSON / no inputs / empty / missing file, with the line number in the message |
| `test_upload_needs_key` | `EvalError` and target never called |
| `test_format_report` | table lines, PASS/FAIL, `(hard)` |

`tests/evals/test_judge.py`: returns key, score and comment from a scripted verdict; `uses_model` is set; the captured prompt (a subclass that records `invoke` input) includes the criteria, outputs and reference, and leaves the reference out when there is none.

`tests/evals/test_eval_cli.py`: uses `make_component(manifest_src=...)` with a manifest whose app has a `hello` command, and `add_eval_command(app, spec)` pointing at the toy dataset by absolute path. It runs `hirelight dummy eval` through `CliRunner`:

- passing exits 0 and the table contains PASS;
- a strict threshold exits 1 and shows FAIL;
- without pinning, exit 1 and a single line naming `LLM_EVAL_MODEL`.

The spec module lives in the temp component, so this tests the real wiring.

`tests/test_log.py`:

- `test_tracing_masks_pii`: with `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY=test`, `configure_tracing()`. Then `LangChainTracer().client._anonymizer({"a": {"b": "x@y.com 0300-1234567"}})` gives `<email>` and `<phone>`, and the client `is get_cached_client()`.
- `test_tracing_off_configures_nothing`: no client is configured.
- A fixture clears the client afterwards.

`tests/test_testing.py`: `bind_tools` returns self; `tool_call` parses through `with_structured_output`.

Live tests:

- `tests/evals/test_judge_live.py` (`@pytest.mark.live`): real `llm_judge` on `get_chat_model("judge")`; the score is in [0, 1].
- `tests/evals/test_upload_live.py`: skips unless `LANGSMITH_API_KEY` is set and isn't `changeme`; runs the toy eval with `upload=True`.

## New dependencies

None (langsmith is already installed through langchain).

## Order of work

1. Plan copy, spec Approved plus the "missing score = failure" edit, `tasks.md`.
2. `testing.py` and its test; switch `test_approvals.py` to it.
3. `configure_tracing` and its tests; wire it into the CLI callback.
4. Harness tests red, then `harness.py` green (dataset, metrics, report, save).
5. Judge and its tests.
6. `add_eval_command` and the CLI test.
7. Live judge test (run it), then the upload test (skips).
8. Full suite, ruff, format, pre-commit.
9. Commits:
   - `docs(foundation): F-008 spec, plan and tasks; D39, LangSmith evals research`;
   - `feat(foundation): eval harness with thresholds, LLM judge, shared fake model and masked traces`.
10. Fast-forward `main`; report that Foundation is done.

## Verification

- `uv run pytest tests/evals tests/test_log.py tests/test_testing.py tests/test_approvals.py -v`
- `uv run pytest -m live tests/evals/test_judge_live.py tests/evals/test_upload_live.py -v` (the upload test skips)
- `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run pre-commit run --all-files`

## Risks

- **Noisy stderr.** LangSmith prints "Starting evaluation of experiment" and evaluator tracebacks. They're harmless, and the CLI test asserts on stdout only.
- **Upload is untested** until you add a real `LANGSMITH_API_KEY`.
- **Masking is regex-only:** Pakistani phone numbers, emails and CNICs (D35 limits). Names and addresses are not masked.
