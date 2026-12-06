"""The PRD section 7 table that `vault eval --all` prints after the three datasets (D52).

Each row reads the reports of the vault (CV) eval, the files eval and the GitHub eval. A
dataset that could not run has no report, and every row that needs it fails.
"""

from hirelight.components.vault.evals import files_spec, github_spec, spec
from hirelight.evals import EvalReport

LEAK_TESTS = (
    "tests/storage/test_profile.py::test_reader_returns_only_confirmed_facts",
    "tests/storage/test_search.py::test_search_never_returns_unconfirmed_facts",
    "tests/storage/test_search.py::test_facts_for_skill_hides_unconfirmed",
)
BITBYTE_CASES = ("tex", "pdf", "tex then pdf")
SECOND_CASES = ("second cv pdf",)

Row = tuple[str, str, bool, str]


def _gates_pass(report: EvalReport | None, *names: str) -> bool:
    """Every named metric is in the report and passed."""
    if report is None:
        return False
    passed = {m.metric: m.passed for m in report.metrics}
    return all(passed.get(name, False) for name in names)


def _cv_row(name: str, vault: EvalReport | None, cases: tuple[str, ...]) -> Row:
    """Mean and worst-run recall and precision of some CV cases; pass if every run passed."""
    threshold = f"recall >= {spec.MIN_RECALL}, precision >= {spec.MIN_PRECISION}, every run"
    picked = [c for c in (vault.cases if vault else []) if c.case in cases]
    if not picked:
        return name, threshold, False, "did not run"

    def mean_and_worst(metric: str) -> str:
        runs: dict[int, list[float]] = {}
        for c in picked:
            runs.setdefault(c.run, []).append(c.scores.get(metric, 0.0))
        means = [sum(values) / len(values) for values in runs.values()]
        overall = sum(sum(values) for values in runs.values()) / len(picked)
        return f"{metric} {overall:.2f} (worst {min(means):.2f})"

    ok = all(c.scores.get("case_passes") == 1 for c in picked)
    detail = f"{mean_and_worst('recall')}, {mean_and_worst('precision')}, {len(picked)} runs"
    return name, threshold, ok, detail


def _tokens_row(reports: dict[str, EvalReport | None]) -> Row:
    """Each dataset's tokens against its budget (the vault budget is per run)."""
    budgets = {
        "default": spec.TOKEN_BUDGET_PER_RUN * spec.REPETITIONS,
        "files": files_spec.TOTAL_BUDGET,
        "github": github_spec.TOKEN_BUDGET,
    }
    parts, ok = [], True
    for name, budget in budgets.items():
        report = reports.get(name)
        if report is None:
            parts.append(f"{name} did not run")
            ok = False
            continue
        used = sum(report.tokens.values())
        ok = ok and used <= budget
        parts.append(f"{name} {used} / {budget}")
    return "Tokens", "within each budget", ok, "; ".join(parts)


def _judge_row(github: EvalReport | None) -> Row:
    judge = next((m for m in github.metrics if m.metric == "judge"), None) if github else None
    if judge is None or judge.score is None:
        return "GitHub summaries", "judge >= 4/5", False, "did not run"
    return "GitHub summaries", "judge >= 4/5", judge.passed, f"judge {judge.score:.2f}"


def _conflicts_detail(vault: EvalReport | None) -> str:
    found = (
        next((m for m in vault.metrics if m.metric == "conflicts_found"), None) if vault else None
    )
    if found is None or found.score is None:
        return "did not run"
    worst = f" (worst run {found.worst:.2f})" if found.worst is not None else ""
    return f"found {found.score:.2f}{worst}; no_overwrite"


def section7(reports: dict[str, EvalReport | None]) -> tuple[str, bool]:
    """The section 7 table and whether every row passed."""
    vault, files, github = reports.get("default"), reports.get("files"), reports.get("github")
    rows: list[Row] = [
        (
            "No unconfirmed fact leaks",
            "100% (unit tests + gates)",
            _gates_pass(vault, "no_confirmed_facts") and _gates_pass(files, "no_confirmed_facts"),
            "uv run pytest " + " ".join(LEAK_TESTS),
        ),
        _cv_row("CV extraction, bitbyte", vault, BITBYTE_CASES),
        _cv_row("CV extraction, second CV", vault, SECOND_CASES),
        (
            "Conflict detection",
            ">= 0.9 found over all runs, no overwrite",
            _gates_pass(vault, "conflicts_found", "no_overwrite"),
            _conflicts_detail(vault),
        ),
        _judge_row(github),
        (
            "Question quality",
            "<= 1 unneeded per source",
            _gates_pass(vault, "questions_ok", "unneeded_questions")
            and _gates_pass(files, "unneeded_questions"),
            "vault questions_ok, unneeded_questions; files unneeded_questions",
        ),
        _tokens_row(reports),
    ]
    lines = ["PRD section 7 (vault)", f"{'row':<28}{'threshold':<54}{'result':<8}detail"]
    lines += [
        f"{name:<28}{threshold:<54}{'PASS' if ok else 'FAIL':<8}{detail}"
        for name, threshold, ok, detail in rows
    ]
    return "\n".join(lines), all(ok for _, _, ok, _ in rows)
