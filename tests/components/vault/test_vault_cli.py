"""`hirelight vault ...`: ingest, show, review, script commands, rules, prefs, contact."""

import json
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from langchain.messages import AIMessage
from langchain_core.embeddings import Embeddings
from langgraph.store.sqlite import SqliteStore
from typer.testing import CliRunner

from hirelight import approvals
from hirelight.cli import build_app
from hirelight.components.vault import api, cli, memory, questions, review
from hirelight.components.vault import store as vault_store
from hirelight.components.vault.conflicts import keep_option
from hirelight.components.vault.store import resolve_store
from hirelight.contracts import (
    Contact,
    Evidence,
    Fact,
    IngestReport,
    MemorySuggestion,
    QuestionOption,
    SkippedFile,
    VaultQuestion,
    utc_now,
)
from hirelight.storage import get_contact, load_facts, put_contact, put_fact, put_question
from hirelight.testing import tool_call

runner = CliRunner()
GITHUB_FIXTURES = Path(__file__).parents[2] / "fixtures" / "github"

SCRIPT = [
    tool_call("classify_document", {"document_type": "cv", "reason": "a resume"}, "c1"),
    tool_call(
        "propose_fact",
        {"kind": "project", "text": "Space Invaders project", "quote": "Space Invaders"},
        "c2",
    ),
    AIMessage(content="Done."),
]


@pytest.fixture
def use_model(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Make `ingest` use a scripted model, with data in a temporary folder."""
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(isolated / "data"))

    def install(model) -> None:
        monkeypatch.setattr(api, "get_chat_model", lambda role: model)

    return install


def _bullet_reply(project_id: str) -> list[AIMessage]:
    """A second run that hangs a bullet under the project proposed by `SCRIPT`."""
    quote = "Built a 2D arcade-style shooter in C++"
    return [
        tool_call("classify_document", {"document_type": "cv", "reason": "a resume"}, "d1"),
        tool_call(
            "propose_fact",
            {"kind": "project", "text": quote, "quote": quote, "part_of": project_id},
            "d2",
        ),
        AIMessage(content="Done."),
    ]


def test_help_lists_vault_commands(isolated: Path) -> None:
    result = runner.invoke(build_app(), ["vault", "--help"])

    assert result.exit_code == 0
    for command in ("ingest", "show", "eval"):
        assert command in result.output


def test_ingest_prints_the_report(use_model: Callable, scripted: Callable, cv_dir: Path) -> None:
    model, _ = scripted(*SCRIPT)
    use_model(model)

    result = runner.invoke(build_app(), ["vault", "ingest", str(cv_dir / "resume.tex")])

    assert result.exit_code == 0, result.output
    assert "resume.tex  cv  complete  proposed 1" in result.output
    assert "calls 3/2  tokens 0/0" in result.output  # the fake model reports no usage
    assert "tokens:" in result.output


def test_incomplete_run_exits_1(use_model: Callable, scripted: Callable, cv_dir: Path) -> None:
    model, _ = scripted(RuntimeError("endpoint down"))
    use_model(model)

    result = runner.invoke(build_app(), ["vault", "ingest", str(cv_dir / "resume.tex")])

    assert result.exit_code == 1
    assert "incomplete" in result.output and "endpoint down" in result.output


def test_missing_path_exits_1_with_one_line(use_model: Callable, scripted: Callable) -> None:
    use_model(scripted()[0])

    result = runner.invoke(build_app(), ["vault", "ingest", "no/such/file.tex"])

    assert result.exit_code == 1


def test_show_indents_bullets_and_shows_the_contact(
    use_model: Callable, scripted: Callable, cv_dir: Path, isolated: Path
) -> None:
    model, _ = scripted(
        *SCRIPT[:2],
        tool_call("propose_contact", {"name": "Hafiz Own", "quote": "Hafiz Own"}, "c3"),
        SCRIPT[2],
    )
    use_model(model)
    runner.invoke(build_app(), ["vault", "ingest", str(cv_dir / "resume.tex")])
    project_id = runner.invoke(build_app(), ["vault", "show"]).output.split(" | ")[0]
    model, _ = scripted(*_bullet_reply(project_id))
    use_model(model)
    runner.invoke(build_app(), ["vault", "ingest", "--force", str(cv_dir / "resume.tex")])

    result = runner.invoke(build_app(), ["vault", "show", "--status", "proposed"])

    lines = result.output.splitlines()
    assert lines[0] == f"{project_id} | project | proposed | Space Invaders project"
    assert lines[1].startswith("    fact_") and "arcade-style shooter" in lines[1]
    assert '"name":"Hafiz Own"' in result.output


def test_show_with_an_empty_vault(isolated: Path, use_model: Callable) -> None:
    result = runner.invoke(build_app(), ["vault", "show"])

    assert result.exit_code == 0
    assert "No facts." in result.output and "contact: none" in result.output


# --- V-002: review, script commands, rules, prefs, contact ---


@pytest.fixture
def vault(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> SqliteStore:
    """The store the CLI uses (temporary data folder), with a terminal attached."""
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(isolated / "data"))
    monkeypatch.setattr(cli, "_is_interactive", lambda: True)
    return resolve_store(None)


def _put(store: SqliteStore, fact_id: str, text: str, **fields: object) -> Fact:
    evidence = [Evidence(source_type="cv", source_ref="cv.tex", quote=f"quote of {fact_id}")]
    fact = Fact(
        id=fact_id, kind=fields.pop("kind", "project"), text=text, evidence=evidence, **fields
    )
    put_fact(store, fact)
    return fact


def _status(store: SqliteStore) -> dict[str, tuple[str, str | None]]:
    return {f.id: (f.status, f.part_of) for f in load_facts(store)}


def _vault(*args: str, input: str | None = None):
    return runner.invoke(build_app(), ["vault", *args], input=input)


@pytest.fixture
def duplicate_header(vault: SqliteStore) -> SqliteStore:
    """A kept entry and a second header for it with a same, a similar and a unique bullet."""
    _put(vault, "fact_a", "Space Invaders game in C++", status="confirmed")
    _put(vault, "fact_a1", "Built a 2D arcade shooter in C++ with SFML", part_of="fact_a")
    _put(vault, "fact_a2", "Added sound and a score table", part_of="fact_a", status="confirmed")
    _put(vault, "fact_b", "Space Invaders project (C++)")
    _put(vault, "fact_b1", "Added sound and a score table.", part_of="fact_b")
    _put(vault, "fact_b2", "Built a 2D arcade style shooter in C++ using SFML", part_of="fact_b")
    _put(vault, "fact_b3", "Wrote enemy waves with rising speed", part_of="fact_b")
    return vault


def test_review_confirms_an_entry_and_its_bullets(vault: SqliteStore) -> None:
    _put(vault, "fact_e", "Entry")
    _put(vault, "fact_e1", "Bullet", part_of="fact_e")

    result = _vault("review", input="c\n")

    assert result.exit_code == 0, result.output
    assert _status(vault) == {"fact_e": ("confirmed", None), "fact_e1": ("confirmed", "fact_e")}
    assert "confirmed 2, edited 0, rejected 0, left 0, rules saved 0" in result.output


def test_review_one_by_one_refuses_a_bullet_before_its_entry(vault: SqliteStore) -> None:
    _put(vault, "fact_e", "Entry")
    _put(vault, "fact_e1", "Bullet", part_of="fact_e")

    result = _vault("review", input="o\ns\nc\ns\n")

    assert "Not confirmed: confirm its entry fact_e first." in result.output
    assert "left 2" in result.output


def test_review_reject_with_a_reason_saves_the_rule(vault: SqliteStore) -> None:
    _put(vault, "fact_x", "Hobbies: cricket", kind="other")

    result = _vault("review", input="r\nDo not propose hobbies.\ny\n")

    assert _status(vault)["fact_x"][0] == "rejected"
    assert memory.list_rules(store=vault) == ["Do not propose hobbies."]
    assert "rejected 1" in result.output and "rules saved 1" in result.output


def test_review_edit_skip_and_quit(vault: SqliteStore, monkeypatch: pytest.MonkeyPatch) -> None:
    _put(vault, "fact_x", "Certificate in ML", kind="certificate")
    _put(vault, "fact_y", "Award", kind="achievement")
    monkeypatch.setattr(approvals, "edit_text", lambda text: "Certificate in Machine Learning\n")

    result = _vault("review", input="e\ns\nq\n")

    [edited] = [f for f in load_facts(vault) if f.id == "fact_x"]
    assert (edited.text, edited.original_text) == (
        "Certificate in Machine Learning",
        "Certificate in ML",
    )
    assert "edited 1" in result.output and "left 2" in result.output


def test_review_decides_pending_suggestions_last(vault: SqliteStore) -> None:
    memory.put_suggestion(vault, MemorySuggestion(note="Skip the interests line.", reason="x"))

    result = _vault("review", input="y\n")

    assert memory.list_rules(store=vault) == ["Skip the interests line."]
    assert "rules saved 1" in result.output


@pytest.mark.usefixtures("duplicate_header")
def test_review_reject_decides_similar_and_unique_bullets(vault: SqliteStore) -> None:
    # Skip fact_a; reject fact_b: no reason, b2 is a duplicate, b3 moves to entry 1 (fact_a).
    result = _vault("review", input="s\nr\n\nd\nm\n1\n")

    assert result.exit_code == 0, result.output
    status = _status(vault)
    assert status["fact_b"][0] == status["fact_b1"][0] == status["fact_b2"][0] == "rejected"
    assert status["fact_b3"] == ("proposed", "fact_a")


@pytest.mark.usefixtures("duplicate_header")
def test_review_reject_cancel_changes_nothing(vault: SqliteStore) -> None:
    before = _status(vault)

    _vault("review", input="s\nr\n\nk\nc\ns\n")

    assert _status(vault) == before


@pytest.mark.usefixtures("duplicate_header")
def test_review_duplicate_merges_the_header(vault: SqliteStore) -> None:
    result = _vault("review", input="s\nd\n1\ny\nk\n")

    assert result.exit_code == 0, result.output
    status = _status(vault)
    assert status["fact_b"][0] == status["fact_b1"][0] == "rejected"
    assert status["fact_b2"] == ("proposed", "fact_a")
    assert status["fact_b3"] == ("proposed", "fact_a")


def test_orphans_come_first_and_show_counts_them(vault: SqliteStore) -> None:
    _put(vault, "fact_r", "Gone", status="rejected")
    _put(vault, "fact_r1", "Lost bullet", part_of="fact_r", status="confirmed")

    assert "1 bullets need a new entry (see vault review)" in _vault("show").output
    result = _vault("review", input="r\n")

    assert result.output.index("No entry: fact_r1") < result.output.index("confirmed 0")
    assert _status(vault)["fact_r1"][0] == "rejected"


def test_review_needs_a_terminal(vault: SqliteStore, monkeypatch: pytest.MonkeyPatch) -> None:
    _put(vault, "fact_e", "Entry")
    monkeypatch.setattr(cli, "_is_interactive", lambda: False)

    result = _vault("review", input="c\n")

    assert result.exit_code == 1
    assert "Not a terminal" in result.output
    assert _status(vault)["fact_e"][0] == "proposed"


def test_review_with_nothing_pending(vault: SqliteStore) -> None:
    assert "Nothing to review." in _vault("review").output


def test_confirm_command_in_order_and_refusals(vault: SqliteStore) -> None:
    _put(vault, "fact_e", "Entry")
    _put(vault, "fact_e1", "Bullet", part_of="fact_e")
    _put(vault, "fact_f", "Other entry")
    _put(vault, "fact_f1", "Other bullet", part_of="fact_f")

    assert _vault("confirm", "fact_e", "fact_e1").exit_code == 0
    result = _vault("confirm", "fact_f1", "fact_nope")

    assert result.exit_code == 1
    assert "fact_f1: confirm its entry fact_f first" in result.output
    assert "fact_nope: unknown fact id" in result.output


@pytest.mark.usefixtures("duplicate_header")
def test_reject_command_needs_a_decision_for_unique_bullets(vault: SqliteStore) -> None:
    refused = _vault("reject", "fact_b")
    assert refused.exit_code == 1
    assert "fact_b2 (similar), fact_b3 (unique)" in refused.output

    assert _vault("reject", "fact_b", "--move-bullets-to", "fact_a").exit_code == 0
    assert _status(vault)["fact_b3"] == ("proposed", "fact_a")


@pytest.mark.usefixtures("duplicate_header")
def test_reject_command_with_bullets(vault: SqliteStore) -> None:
    assert _vault("reject", "fact_b", "--with-bullets").exit_code == 0
    assert _status(vault)["fact_b3"][0] == "rejected"


@pytest.mark.usefixtures("duplicate_header")
def test_move_and_merge_commands(vault: SqliteStore) -> None:
    assert _vault("move", "fact_b3", "--to", "fact_b").exit_code == 1  # its own entry
    assert _vault("move", "fact_b3", "--to", "fact_a").exit_code == 0
    assert _vault("merge", "fact_b", "--into", "fact_b1").exit_code == 1  # into a bullet
    assert _vault("merge", "fact_b", "--into", "fact_a").exit_code == 0
    assert _status(vault)["fact_b"][0] == "rejected"


def test_edit_command(vault: SqliteStore, monkeypatch: pytest.MonkeyPatch) -> None:
    _put(vault, "fact_e", "Entry", status="confirmed", details={"org": "PUCIT"})
    monkeypatch.setattr(approvals, "edit_text", lambda text: "Better entry\norg: PUCIT FCIT\n")

    result = _vault("edit", "fact_e")

    [fact] = load_facts(vault)
    assert result.exit_code == 0
    assert (fact.text, fact.details, fact.status) == (
        "Better entry",
        {"org": "PUCIT FCIT"},
        "confirmed",
    )
    assert "(edited)" in _vault("show").output


SUGGESTING = [
    tool_call("classify_document", {"document_type": "cv", "reason": "a resume"}, "c1"),
    tool_call("suggest_memory", {"note": "Skip the interests line.", "reason": "noise"}, "c2"),
    AIMessage(content="Done."),
]


def test_ingest_in_a_terminal_asks_about_suggestions(
    vault: SqliteStore, use_model: Callable, scripted: Callable, cv_dir: Path
) -> None:
    use_model(scripted(*SUGGESTING)[0])

    result = _vault("ingest", str(cv_dir / "resume.tex"), input="y\n")

    assert "suggestions 1" in result.output
    assert memory.list_rules(store=vault) == ["Skip the interests line."]


def test_ingest_without_a_terminal_leaves_suggestions_pending(
    vault: SqliteStore,
    use_model: Callable,
    scripted: Callable,
    cv_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli, "_is_interactive", lambda: False)
    use_model(scripted(*SUGGESTING)[0])

    result = _vault("ingest", str(cv_dir / "resume.tex"))

    assert "Suggested rule" not in result.output
    assert memory.list_rules(store=vault) == []
    assert len(memory.pending_suggestions(store=vault)) == 1


def test_remember_memory_and_forget(vault: SqliteStore) -> None:
    assert _vault("memory").output.strip() == "No rules."
    assert _vault("remember", "Do not propose the interests line.").exit_code == 0
    refused = _vault("remember", "Mail me at hafiz@example.com")
    assert refused.exit_code == 1 and "Not saved" in refused.output

    assert _vault("memory").output.strip() == "1. Do not propose the interests line."
    assert "Removed: Do not propose" in _vault("forget", "1").output
    assert _vault("forget", "1").exit_code == 1


def test_prefs_show_change_and_refuse(vault: SqliteStore) -> None:
    put_contact(vault, Contact(name="Hafiz", city="Lahore"))
    assert "cities: Lahore (default from contact)" in _vault("prefs").output

    result = _vault("prefs", "--role", "AI engineer", "--role", "Backend", "--no-remote")
    assert "target_roles: AI engineer, Backend" in result.output
    assert "cities: Lahore\n" in result.output  # the default is saved on the first write
    assert "remote_ok: no" in result.output

    result = _vault("prefs", "--role", "Data", "--level", "junior", "--salary-floor", "90000")
    assert "target_roles: Data\n" in result.output
    assert "experience_levels: junior" in result.output
    assert "salary_floor_pkr_monthly: 90000" in result.output
    assert "salary_floor_pkr_monthly: unset" in _vault("prefs", "--clear-salary-floor").output

    for flags in (["--daily-cap", "-1"], ["--level", "guru"]):
        refused = _vault("prefs", *flags)
        assert refused.exit_code == 1 and "Not saved" in refused.output
    assert "daily_send_cap: 10" in _vault("prefs").output


def test_contact_needs_a_name_then_changes_fields_and_links(vault: SqliteStore) -> None:
    assert "No contact." in _vault("contact").output
    assert _vault("contact", "--email", "a@b.co").exit_code == 1

    _vault("contact", "--name", "Hafiz", "--link", "github=https://github.com/h")
    result = _vault("contact", "--city", "Lahore", "--link", "github=", "--link", "site=h.dev")

    stored = get_contact(vault)
    assert (stored.name, stored.city, stored.links) == ("Hafiz", "Lahore", {"site": "h.dev"})
    assert '"city": "Lahore"' in result.output


# --- V-003: questions ---

OLD_TA = "TA at PUCIT, Jan 2026 - Present"
NEW_TA = "TA at PUCIT, Sep 2025 - Present"


def _entry(store: SqliteStore) -> Fact:
    return _put(
        store,
        "fact_e",
        OLD_TA,
        kind="experience",
        status="confirmed",
        details={"dates": "Jan 2026 - Present"},
    )


def _conflict(store: SqliteStore, entry: Fact, minutes: int = 0) -> VaultQuestion:
    question = VaultQuestion(
        id="q_dates",
        kind="conflict",
        question="Which dates?",
        context="notes.md, line 2",
        related_fact_ids=[entry.id],
        field="dates",
        options=[
            keep_option(entry),
            QuestionOption(
                label=f"{NEW_TA} (notes.md, line 2)",
                fact_id=entry.id,
                text=NEW_TA,
                details={"dates": "Sep 2025 - Present"},
                evidence=Evidence(source_type="file", source_ref="notes.md", quote="Sep 2025"),
            ),
        ],
        created_at=utc_now() + timedelta(minutes=minutes),
    )
    put_question(store, question)
    return question


def _ambiguity(store: SqliteStore, minutes: int = 0) -> VaultQuestion:
    question = VaultQuestion(
        id="q_team",
        question="Was it a team role?",
        context="notes.md",
        related_fact_ids=["fact_e"],
        created_at=utc_now() + timedelta(minutes=minutes),
    )
    put_question(store, question)
    return question


def _fact(store: SqliteStore, fact_id: str) -> Fact:
    return next(f for f in load_facts(store) if f.id == fact_id)


def test_questions_pick_the_new_value(vault: SqliteStore) -> None:
    _conflict(vault, _entry(vault))

    result = _vault("questions", input="2\n\n")

    assert result.exit_code == 0, result.output
    assert "1. " + OLD_TA in result.output and "2. " + NEW_TA in result.output
    assert _fact(vault, "fact_e").text == NEW_TA
    assert "answered 1, dismissed 0, left 0, rules saved 0" in result.output


def test_questions_type_and_edit_the_fact(
    vault: SqliteStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    _entry(vault)
    _ambiguity(vault)
    forms: list[str] = []

    def editor(text: str) -> str:
        forms.append(text)
        return "TA at PUCIT, team of three\ndates: Jan 2026 - Present\n# your answer: x\n"

    monkeypatch.setattr(approvals, "edit_text", editor)

    result = _vault("questions", input="t\nTeam of three TAs\ne\n\n")

    assert result.exit_code == 0, result.output
    assert "# your answer: Team of three TAs" in forms[0]
    fact = _fact(vault, "fact_e")
    assert (fact.text, fact.original_text) == ("TA at PUCIT, team of three", OLD_TA)


def test_questions_type_and_add_a_new_fact(vault: SqliteStore) -> None:
    _entry(vault)
    _ambiguity(vault)

    result = _vault("questions", input="t\nRan weekly lab quizzes\na\n\n\n\n")

    assert result.exit_code == 0, result.output
    [new] = [f for f in load_facts(vault) if f.id != "fact_e"]
    assert (new.text, new.part_of, new.status) == ("Ran weekly lab quizzes", "fact_e", "confirmed")


def test_questions_keep_an_answer_only(vault: SqliteStore) -> None:
    entry = _entry(vault)
    _ambiguity(vault)

    result = _vault("questions", input="t\nNot sure\nk\n\n")

    assert result.exit_code == 0, result.output
    assert load_facts(vault) == [entry]
    assert "answered 1" in result.output


def test_questions_dismiss_and_save_the_reason_as_a_rule(vault: SqliteStore) -> None:
    _entry(vault)
    _ambiguity(vault)

    result = _vault("questions", input="d\nDo not ask about team size.\ny\n")

    assert memory.list_rules(store=vault) == ["Do not ask about team size."]
    assert "dismissed 1, left 0, rules saved 1" in result.output
    assert (
        "<!-- questions" in vault.get(("default", "memories"), memory.AGENTS_FILE).value["content"]
    )


def test_questions_refused_rule_does_not_stop_the_walk(vault: SqliteStore) -> None:
    entry = _entry(vault)
    _ambiguity(vault)
    _conflict(vault, entry, minutes=1)

    result = _vault("questions", input="d\nMail me at a@b.com\ny\n1\n\n")

    assert "Not saved:" in result.output
    assert "answered 1, dismissed 1, left 0, rules saved 0" in result.output


def test_questions_skip_and_quit(vault: SqliteStore) -> None:
    entry = _entry(vault)
    _ambiguity(vault)
    _conflict(vault, entry, minutes=1)

    result = _vault("questions", input="s\nq\n")

    assert "answered 0, dismissed 0, left 2, rules saved 0" in result.output


def test_questions_stale_refuses_the_new_value(vault: SqliteStore) -> None:
    _conflict(vault, _entry(vault))
    review.edit("fact_e", review.FactEdit(text="TA at PUCIT since 2025"), store=vault)

    result = _vault("questions", input="2\n1\n\n")

    assert "(fact changed since asked)" in result.output
    assert "Not saved: the fact changed since this was asked" in result.output
    assert _fact(vault, "fact_e").text == "TA at PUCIT since 2025"
    assert "answered 1" in result.output


def test_questions_needs_a_terminal_but_list_does_not(
    vault: SqliteStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    _conflict(vault, _entry(vault))
    monkeypatch.setattr(cli, "_is_interactive", lambda: False)

    walked = _vault("questions")
    listed = _vault("questions", "--list")

    assert walked.exit_code == 1 and "Not a terminal" in walked.output
    assert listed.exit_code == 0
    assert "q_dates | conflict | dates | fact_e" in listed.output
    assert "2. " + NEW_TA in listed.output
    assert questions.open_count(store=vault) == 1


def test_list_with_nothing_open(vault: SqliteStore) -> None:
    assert "No open questions." in _vault("questions", "--list").output


def test_answer_and_dismiss_scripts(vault: SqliteStore) -> None:
    entry = _entry(vault)
    _conflict(vault, entry)
    _ambiguity(vault)

    picked = _vault("answer", "q_dates", "--option", "2")
    dismissed = _vault("dismiss", "q_team", "--reason", "not relevant")

    assert picked.exit_code == 0, picked.output
    assert (
        "q_dates: answered" in picked.output
        and f"fact_e | confirmed | - | {NEW_TA}" in picked.output
    )
    assert dismissed.exit_code == 0 and "q_team: dismissed" in dismissed.output
    assert questions.open_count(store=vault) == 0


@pytest.mark.parametrize(
    "args",
    [
        ["answer", "q_team", "--option", "1", "--text", "x"],
        ["answer", "q_team"],
        ["answer", "q_nope", "--text", "x"],
        ["answer", "q_team", "--option", "1"],
        ["dismiss", "q_nope"],
    ],
)
def test_answer_and_dismiss_refusals_exit_1(vault: SqliteStore, args: list[str]) -> None:
    _entry(vault)
    _ambiguity(vault)

    result = _vault(*args)

    assert result.exit_code == 1
    assert questions.open_count(store=vault) == 1


def test_answer_text_changes_no_fact(vault: SqliteStore) -> None:
    entry = _entry(vault)
    _ambiguity(vault)

    result = _vault("answer", "q_team", "--text", "Team of three")

    assert result.exit_code == 0 and "q_team: answered" in result.output
    assert load_facts(vault) == [entry]


def test_review_and_show_point_at_open_questions(vault: SqliteStore) -> None:
    _entry(vault)
    _ambiguity(vault)

    reviewed = _vault("review")
    shown = _vault("show")

    assert "1 open questions (see vault questions)" in reviewed.output
    assert "1 open questions (see vault questions)" in shown.output


# --- GitHub (V-005, D49) ---

DONE = AIMessage(content="Done.")
OWNER = "hafiz-own"
SECRET = {
    "name": "secret-repo",
    "full_name": f"{OWNER}/secret-repo",
    "private": True,
    "fork": False,
    "archived": False,
    "language": "Go",
    "pushed_at": "2026-01-01T00:00:00Z",
}


@pytest.fixture
def use_github(
    use_model: Callable,
    github_replay: Callable,
    scripted: Callable,
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., tuple[object, object]]:
    """Return `install(*replies)`: the CLI gets a replayed connector (plus one private repo)
    and a scripted model; returns the transport and the script."""

    def install(*replies: object) -> tuple[object, object]:
        saved = json.loads((GITHUB_FIXTURES / "user_repos.json").read_text())
        [(key, entry)] = saved.items()
        connector, transport = github_replay({key: entry | {"body": [*entry["body"], SECRET]}})
        monkeypatch.setattr(cli, "get_connector", lambda name, settings=None: connector)
        model, script = scripted(*replies)
        use_model(model)
        return transport, script

    return install


def _contents_fetched(transport) -> bool:
    return any("/repos/" in url for _, url in transport.requests)


def test_connect_github_prints_login_and_source(use_github: Callable) -> None:
    transport, script = use_github()

    result = runner.invoke(build_app(), ["vault", "connect", "github"], input="q\n")

    assert result.exit_code == 0, result.output
    assert f"GitHub login: {OWNER}" in result.output
    assert "token from .env" in result.output
    assert "Cancelled: nothing saved." in result.output
    assert script.calls == 0
    assert not _contents_fetched(transport)
    assert api.load_ticks(resolve_store(None), "default") is None


def test_connect_github_yes_saves_the_starting_ticks_and_reads_nothing(
    use_github: Callable,
) -> None:
    transport, script = use_github(DONE, DONE)

    result = runner.invoke(build_app(), ["vault", "connect", "github", "--yes"])

    assert result.exit_code == 0, result.output
    assert 'Saved 13 repos. Run "vault ingest github" to read them.' in result.output
    assert "[x]" not in result.output
    assert len(api.load_ticks(resolve_store(None), "default")["ticked"]) == 13
    assert script.calls == 0 and not _contents_fetched(transport)

    ingested = runner.invoke(build_app(), ["vault", "ingest", "github", "--yes"])
    assert ingested.exit_code == 0, ingested.output
    assert script.calls == 2  # the 13 saved repos, in two batches


def test_connect_github_checklist_flips_and_saves(use_github: Callable) -> None:
    transport, script = use_github()

    result = runner.invoke(build_app(), ["vault", "connect", "github"], input="3\n\n")

    assert result.exit_code == 0, result.output
    assert "Saved 12 repos." in result.output
    saved = api.load_ticks(resolve_store(None), "default")
    assert f"{OWNER}/carouself" not in saved["ticked"]
    assert script.calls == 0 and not _contents_fetched(transport)


def test_connect_github_with_no_repos_saves_nothing(
    use_model: Callable, github_replay: Callable, monkeypatch: pytest.MonkeyPatch
) -> None:
    [(key, entry)] = json.loads((GITHUB_FIXTURES / "user_repos.json").read_text()).items()
    connector, _ = github_replay({key: entry | {"body": []}})
    monkeypatch.setattr(cli, "get_connector", lambda name, settings=None: connector)

    result = runner.invoke(build_app(), ["vault", "connect", "github", "--yes"])

    assert result.exit_code == 0, result.output
    assert f"No repos found for {OWNER}." in result.output
    assert api.load_ticks(resolve_store(None), "default") is None


def test_checklist_first_time_ticks_and_q_cancels(use_github: Callable) -> None:
    transport, script = use_github()

    result = runner.invoke(build_app(), ["vault", "ingest", "github"], input="q\n")

    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert any(line.strip().startswith("1. [x] Calculator") for line in lines)
    assert any("skipped: fork  dotfiles" in line for line in lines)
    secret = next(line for line in lines if "secret-repo" in line)
    assert "[ ]" in secret and secret.endswith("private")
    assert "13 repos ticked, 0 probably unchanged (skipped), about" in result.output
    assert not _contents_fetched(transport)
    assert script.calls == 0
    assert api.load_ticks(resolve_store(None), "default") is None


def test_checklist_flips_accepts_saves_and_starts_from_saved(use_github: Callable) -> None:
    # 3 carouself and 5 Coding-Agent are unticked; 6 is the fork dotfiles.
    transport, script = use_github(DONE, DONE)

    result = runner.invoke(build_app(), ["vault", "ingest", "github"], input="3 5-6\n\n")

    assert result.exit_code == 0, result.output
    assert "6. dotfiles is a fork; forks are not read" in result.output
    saved = api.load_ticks(resolve_store(None), "default")
    assert f"{OWNER}/carouself" not in saved["ticked"]
    assert f"{OWNER}/Coding-Agent" not in saved["ticked"]
    assert f"{OWNER}/secret-repo" not in saved["ticked"]
    assert len(saved["ticked"]) == 11
    assert script.calls == 2  # 11 repos: two batches

    again = runner.invoke(build_app(), ["vault", "ingest", "github"], input="q\n")
    assert any(line.strip().startswith("3. [ ] carouself") for line in again.output.splitlines())
    assert "11 repos ticked, 11 probably unchanged (skipped), about 0 tokens" in again.output


@pytest.mark.parametrize("key", ["pushed_at", "updated_at", "default_branch"])
def test_checklist_count_uses_listing_values_and_sends_no_releases_get(
    use_github: Callable, key: str
) -> None:
    transport, _ = use_github(DONE, DONE)
    runner.invoke(build_app(), ["vault", "ingest", "github", "--yes"])
    store = resolve_store(None)
    uri = f"https://github.com/{OWNER}/Calculator"
    [record] = store.search(("default", "sources"), filter={"uri": uri})
    store.put(record.namespace, record.key, record.value | {key: "older"})
    sent = len(transport.requests)

    again = runner.invoke(build_app(), ["vault", "ingest", "github"], input="q\n")

    assert "13 repos ticked, 12 probably unchanged (skipped)" in again.output
    assert not any("/releases" in url for _, url in transport.requests[sent:])


@pytest.mark.parametrize(("args", "keys"), [(["--yes"], ""), ([], "\n")])
def test_ingest_github_sends_the_login_and_listing_once(
    use_github: Callable, args: list[str], keys: str
) -> None:
    transport, _ = use_github(DONE, DONE)

    result = runner.invoke(build_app(), ["vault", "ingest", "github", *args], input=keys)

    assert result.exit_code == 0, result.output
    paths = [httpx.URL(url).path for _, url in transport.requests]
    assert (paths.count("/user"), paths.count("/user/repos")) == (1, 1)


def test_bad_flip_line_asks_again(use_github: Callable) -> None:
    use_github()

    result = runner.invoke(build_app(), ["vault", "ingest", "github"], input="99\nq\n")

    assert "out of range" in result.output
    assert result.exit_code == 0


def test_yes_uses_saved_ticks_without_a_prompt(use_github: Callable) -> None:
    use_github(DONE)
    [entry] = json.loads((GITHUB_FIXTURES / "user_repos.json").read_text()).values()
    seen = [repo["full_name"] for repo in [*entry["body"], SECRET]]
    api.save_ticks(resolve_store(None), "default", OWNER, [f"{OWNER}/Calculator"], seen)

    result = runner.invoke(build_app(), ["vault", "ingest", "github", "--yes"])

    assert result.exit_code == 0, result.output
    assert f"github: {OWNER} (Calculator..Calculator)" in result.output
    assert "[x]" not in result.output


def test_repos_option_skips_the_checklist_and_saves_nothing(use_github: Callable) -> None:
    use_github(DONE)

    result = runner.invoke(
        build_app(), ["vault", "ingest", "github", "--repos", "Calculator,carouself"]
    )

    assert result.exit_code == 0, result.output
    assert f"github: {OWNER} (Calculator..carouself)" in result.output
    assert api.load_ticks(resolve_store(None), "default") is None


def test_github_word_routes_to_github_and_dot_slash_to_files(
    isolated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(cli, "_ingest_github", lambda *a: calls.append("github"))
    monkeypatch.setattr(cli, "ingest", lambda path, force: calls.append(f"files {path}") or None)
    monkeypatch.setattr(cli, "_finish", lambda report: None)

    runner.invoke(build_app(), ["vault", "ingest", "github"])
    runner.invoke(build_app(), ["vault", "ingest", "./github"])

    assert calls == ["github", "files ./github"]


def test_yes_with_a_file_path_is_an_error(isolated: Path) -> None:
    result = runner.invoke(build_app(), ["vault", "ingest", "./notes.md", "--yes"])

    assert result.exit_code == 1
    assert "--yes and --repos are for github only" in result.output


# --- sync and the daily check (V-006, D50) ---

TIP_REPORT = IngestReport(
    target="sync", skipped_files=[SkippedFile(uri="github", reason=api.GITHUB_TIP)]
)


@pytest.mark.parametrize(
    ("args", "source"),
    [([], None), (["--source", "github"], "github"), (["--source", "files"], "files")],
)
def test_sync_passes_the_source_and_prints_the_github_tip(
    vault: SqliteStore, monkeypatch: pytest.MonkeyPatch, args: list[str], source: str | None
) -> None:
    seen = []
    monkeypatch.setattr(cli, "sync", lambda s: seen.append(s) or TIP_REPORT)

    result = _vault("sync", *args)

    assert result.exit_code == 0, result.output
    assert seen == [source]
    assert "Nothing new." in result.output
    assert 'skipped: github: not used: run "vault connect github" once' in result.output


def test_sync_refuses_an_unknown_source(vault: SqliteStore) -> None:
    result = _vault("sync", "--source", "drive")

    assert result.exit_code == 1
    assert "--source must be github or files." in result.output


def test_a_busy_vault_exits_1_with_one_line(
    vault: SqliteStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def busy(source: str | None) -> IngestReport:
        raise api.VaultBusy("another vault run is in progress")

    monkeypatch.setattr(cli, "sync", busy)

    result = _vault("sync")

    assert result.exit_code == 1
    assert "another vault run is in progress" in result.output


def test_daily_is_off_by_default(vault: SqliteStore) -> None:
    result = _vault("daily")

    assert result.exit_code == 0
    assert "Daily check is off: set [vault.daily] enabled = true" in result.output


def test_daily_last_prints_the_saved_report(vault: SqliteStore) -> None:
    assert "No daily check has run yet" in _vault("daily", "--last").output
    vault.put(("default", "daily"), "last", TIP_REPORT.model_dump(mode="json"))

    output = _vault("daily", "--last").output

    assert output.startswith("Daily check ")
    assert "skipped: github: not used" in output


@pytest.mark.parametrize("command", ["show", "review"])
def test_show_and_review_print_the_daily_line_first(vault: SqliteStore, command: str) -> None:
    vault.put(("default", "daily"), "last", TIP_REPORT.model_dump(mode="json"))

    result = _vault(command)

    assert result.output.startswith("Daily check ")


# --- V-007: search, reindex, the not-searchable line, filed proposals in review ---


class _DownEmbeddings(Embeddings):
    """Ollama is not running."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise ConnectionError("ollama not running")

    def embed_query(self, text: str) -> list[float]:
        raise ConnectionError("ollama not running")


@pytest.fixture
def ollama_down(vault: SqliteStore, monkeypatch: pytest.MonkeyPatch) -> None:
    """From now on, every store the CLI opens cannot embed."""
    monkeypatch.setattr(vault_store, "get_embeddings", lambda settings=None: _DownEmbeddings())


@pytest.fixture
def game(vault: SqliteStore) -> SqliteStore:
    """A confirmed C++ game entry with one confirmed bullet, embedded."""
    _put(vault, "fact_g", "Space Invaders", status="confirmed", details={"name": "Space Invaders"})
    _put(vault, "fact_g1", "Built a C++ game loop", part_of="fact_g", status="confirmed")
    return vault


def test_search_prints_ranked_hits_with_scores(game: SqliteStore) -> None:
    result = _vault("search", "C++ game developer", "--limit", "2")

    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0].startswith("1  ") and "project  fact_g1  Built a C++ game loop" in lines[0]
    assert lines[0].endswith("(in Space Invaders)")
    assert float(lines[0].split()[1]) >= float(lines[1].split()[1])


def test_search_with_no_confirmed_facts(vault: SqliteStore) -> None:
    _put(vault, "fact_p", "C++ game", status="proposed")

    result = _vault("search", "C++ game")

    assert result.exit_code == 0
    assert "No confirmed facts match." in result.output


def test_search_unavailable_exits_1_with_the_fix(game: SqliteStore, ollama_down: None) -> None:
    result = _vault("search", "C++ game")

    assert result.exit_code == 1
    assert "embeddings model unreachable" in result.output
    assert 'run "vault reindex"' in result.output


def test_search_prints_no_close_match_with_the_best_hit(game: SqliteStore) -> None:
    # A keyword of the fake embedding that no fact holds: similarity 0 and no word.
    result = _vault("search", "python")

    assert result.exit_code == 0, result.output
    [line] = result.output.splitlines()
    assert line.startswith("No close match (best: ")
    assert "fact_g" in line


def test_search_prints_hits_when_a_word_matches(game: SqliteStore) -> None:
    _put(
        game,
        "fact_m",
        "A Hyprland desktop",
        status="confirmed",
        details={"link": "https://github.com/x/matrix"},
    )

    result = _vault("search", "matrix", "--limit", "1")

    assert result.exit_code == 0, result.output
    assert "fact_m  A Hyprland desktop" in result.output.splitlines()[0]


def test_search_prints_the_outdated_hint(game: SqliteStore) -> None:
    item = game.get(("default", "facts"), "fact_g")
    game.put(("default", "facts"), "fact_g", {**item.value, "search_text": "old"}, index=False)

    result = _vault("search", "C++ game")

    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[0] == (
        '1 fact is not searchable yet (or out of date): start Ollama, then run "vault reindex"'
    )


def test_reindex_prints_counts_and_fails_when_ollama_is_down(
    game: SqliteStore,
    ollama_down: None,
    monkeypatch: pytest.MonkeyPatch,
    embeddings: Embeddings,
) -> None:
    result = _vault("reindex", "--all")

    assert result.exit_code == 1
    assert "embedded 0, already up to date 0, failed 2" in result.output

    monkeypatch.setattr(vault_store, "get_embeddings", lambda settings=None: embeddings)
    result = _vault("reindex")
    assert result.exit_code == 0, result.output
    assert "embedded 2, already up to date 0, failed 0" in result.output


def test_show_and_review_warn_about_unsearchable_facts(
    vault: SqliteStore, ollama_down: None
) -> None:
    _put(vault, "fact_e", "Entry")

    reviewed = _vault("review", input="c\n")
    shown = _vault("show")

    line = '1 fact is not searchable yet (or out of date): start Ollama, then run "vault reindex"'
    assert line in reviewed.output
    assert shown.output.splitlines()[0] == line


def test_review_shows_where_a_filed_fact_came_from(vault: SqliteStore, isolated: Path) -> None:
    api.file_proposal(
        "tailor", "skill", "Docker", "I also know Docker", store=vault, data_dir=isolated / "data"
    )

    result = _vault("review", input="s\n")

    assert "| from tailor" in result.output


# --- export and import (V-009, D53) ---


@pytest.fixture
def vault_data(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Data in a temporary folder; returns the folder export files go in."""
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(isolated / "data"))
    return isolated


def test_export_prints_its_summary_and_refuses_an_existing_file(vault_data: Path, profile) -> None:
    store = resolve_store(None)
    put_contact(store, profile.contact)
    for fact in profile.facts[:3]:
        put_fact(store, fact)
    target = vault_data / "out" / "backup.json"

    result = runner.invoke(build_app(), ["vault", "export", str(target)])

    assert result.exit_code == 0, result.output
    assert f"Exported 3 facts (3 confirmed, 0 proposed, 0 rejected) to {target}" in result.output
    assert "keep it out of git" in result.output
    assert len(json.loads(target.read_text())["facts"]) == 3
    again = runner.invoke(build_app(), ["vault", "export", str(target)])
    assert again.exit_code == 1 and "exists" in again.stderr
    forced = runner.invoke(build_app(), ["vault", "export", str(target), "--force"])
    assert forced.exit_code == 0, forced.output


def test_export_with_an_empty_vault_is_one_line(vault_data: Path) -> None:
    result = runner.invoke(build_app(), ["vault", "export", str(vault_data / "b.json")])

    assert result.exit_code == 1
    assert "Nothing to export" in result.stderr


def test_import_prints_its_summary_and_the_review_hint(
    vault_data: Path, profile_path: Path
) -> None:
    result = runner.invoke(build_app(), ["vault", "import", str(profile_path)])

    assert result.exit_code == 0, result.output
    assert (
        "Imported from profile.json: 57 proposed, 0 evidence added, 0 questions, "
        "0 rejected skipped; contact saved; preferences set"
    ) in result.output
    assert 'run "vault review"' in result.output
    assert len(load_facts(resolve_store(None))) == 57


def test_import_of_a_bad_file_is_one_line(vault_data: Path) -> None:
    bad = vault_data / "bad.json"
    bad.write_text("{}")

    result = runner.invoke(build_app(), ["vault", "import", str(bad)])

    assert result.exit_code == 1
    assert "not a profile export" in result.stderr


def test_ingest_without_keys_is_one_line(vault_data: Path) -> None:
    note = vault_data / "note.md"
    note.write_text("I know Rust.")

    result = runner.invoke(build_app(), ["vault", "ingest", str(note)])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "missing in .env: LLM_API_KEY, LLM_MODEL" in result.stderr
