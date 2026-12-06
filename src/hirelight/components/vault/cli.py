"""`hirelight vault ...`: ingest files and GitHub repos, review proposals, rules, prefs, contact."""

import sys
from pathlib import Path
from typing import Annotated

import typer
from langgraph.store.base import BaseStore
from pydantic import ValidationError

from hirelight.components.vault import memory, questions, review
from hirelight.components.vault.api import (
    TOKENS_PER_REPO,
    BackupError,
    ExportError,
    VaultBusy,
    daily,
    daily_failed,
    daily_line,
    export_profile,
    import_profile,
    ingest,
    ingest_github,
    last_daily,
    load_ticks,
    reader,
    reindex,
    save_ticks,
    starting_ticks,
    sync,
    unsearchable_line,
)
from hirelight.components.vault.checklist import (
    checklist_lines,
    cost_line,
    parse_flips,
    probably_unchanged,
)
from hirelight.components.vault.evals.files_spec import FILES_SPEC
from hirelight.components.vault.evals.github_spec import GITHUB_SPEC
from hirelight.components.vault.evals.spec import SPEC
from hirelight.components.vault.evals.summary import section7
from hirelight.components.vault.prefs import (
    city_default,
    get_preferences,
    set_contact,
    set_preferences,
)
from hirelight.components.vault.question_walk import QuestionWalk, block
from hirelight.components.vault.store import resolve_store
from hirelight.components.vault.walk import Walk, decide_suggestions, edit_form
from hirelight.config import ConfigError
from hirelight.connectors import ConnectorError, get_connector
from hirelight.connectors.github import TOKEN_SOURCE_LINES, GitHubConnector, RepoListing
from hirelight.contracts import Fact, IngestReport
from hirelight.evals import add_eval_command
from hirelight.storage import SearchUnavailableError, get_contact, load_facts

app = typer.Typer(help="Profile vault: what HireLight knows about you.", no_args_is_help=True)


def _is_interactive() -> bool:
    """True when a person can answer prompts (stdin is a terminal)."""
    return sys.stdin.isatty()


def _fail(message: object) -> typer.Exit:
    typer.echo(str(message), err=True)
    return typer.Exit(1)


# --- ingest and show ---


def _report_lines(report: IngestReport) -> list[str]:
    """One line per document (calls model/tool, tokens in/out), skipped files, then tokens."""
    lines = []
    for d in report.documents:
        lines.append(
            f"{d.name}  {d.document_type or '-'}  {d.status}  "
            f"proposed {len(d.facts_proposed)}  unchanged {len(d.facts_unchanged)}  "
            f"questions {len(d.questions)}  ignored {len(d.ignored)}  contact {d.contact}  "
            f"suggestions {len(d.memory_suggestions)}  "
            f"calls {d.model_calls}/{d.tool_calls}  tokens {d.input_tokens}/{d.output_tokens}"
        )
        if d.reason:
            lines.append(f"  {d.reason}")
        if d.contact_differs:
            lines.append(f"  stored contact differs: {', '.join(d.contact_differs)}")
    lines += [f"skipped: {s.uri}: {s.reason}" for s in report.skipped_files]
    tokens = ", ".join(f"{model} {count}" for model, count in report.tokens.items())
    lines.append(f"tokens: {tokens or '0'}")
    return lines


@app.command("ingest")
def ingest_command(
    path: Annotated[str, typer.Argument(help="A file or folder, or github for your repos.")],
    force: Annotated[bool, typer.Option(help="Read again even if already ingested.")] = False,
    yes: Annotated[bool, typer.Option(help="github: use the saved ticks, no checklist.")] = False,
    repos: Annotated[
        str | None, typer.Option(help="github: read only these repos (a,b), once, unsaved.")
    ] = None,
) -> None:
    """Read files or GitHub repos into proposed facts. Review them later; nothing is confirmed.

    The word github means your GitHub repos; write ./github for a folder of that name.
    """
    if path != "github" and (yes or repos is not None):
        raise _fail("--yes and --repos are for github only.")
    try:
        if path == "github":
            _ingest_github(yes, repos, force)
            return
        report = ingest(path, force=force)
    except (ConnectorError, ConfigError, VaultBusy) as error:
        raise _fail(error) from error
    _finish(report)


@app.command("sync")
def sync_command(
    source: Annotated[str | None, typer.Option(help="github or files; both when left out.")] = None,
) -> None:
    """Read new or changed GitHub repos and changed files read before. Nothing is confirmed.

    GitHub uses your saved checklist ticks; a push that only adds commits is not read again.
    """
    if source not in (None, "github", "files"):
        raise _fail("--source must be github or files.")
    try:
        report = sync(source)
    except (ConfigError, VaultBusy) as error:
        raise _fail(error) from error
    if not report.documents:
        typer.echo("Nothing new.")
    _finish(report)


@app.command("daily")
def daily_command(
    last: Annotated[bool, typer.Option(help="Print the last daily check's report.")] = False,
) -> None:
    """The daily check: what vault sync does, under a token cap. Off until enabled.

    Turn it on with \\[vault.daily] enabled = true in hirelight.toml, then schedule it:

    \b
    cron (crontab -e), every day at 09:00:
      0 9 * * * cd /path/to/hirelight && uv run hirelight vault daily >> data/daily.log 2>&1
    or a systemd user timer, ~/.config/systemd/user/hirelight-daily.service:
      [Service]
      Type=oneshot
      WorkingDirectory=/path/to/hirelight
      ExecStart=/usr/bin/env uv run hirelight vault daily
    and ~/.config/systemd/user/hirelight-daily.timer:
      [Timer]
      OnCalendar=daily
      Persistent=true
      [Install]
      WantedBy=timers.target
    then: systemctl --user enable --now hirelight-daily.timer
    """
    store = resolve_store(None)
    if last:
        saved = last_daily(store)
        if saved is None:
            typer.echo("No daily check has run yet")
            return
        typer.echo("\n".join([daily_line(saved), *_report_lines(saved)]))
        return
    try:
        report = daily(store=store)
    except (ConfigError, VaultBusy) as error:
        raise _fail(error) from error
    if report is None:
        typer.echo("Daily check is off: set [vault.daily] enabled = true in hirelight.toml")
        return
    typer.echo("\n".join(_report_lines(report)))  # unattended: suggestions wait for review
    if daily_failed(report):
        raise typer.Exit(1)


def _daily_summary(store: BaseStore) -> None:
    """The last daily check in one line, when one has run."""
    if (report := last_daily(store)) is not None:
        typer.echo(daily_line(report))


def _finish(report: IngestReport) -> None:
    """Print the report, decide rule suggestions in a terminal, exit 1 if a run is incomplete."""
    typer.echo("\n".join(_report_lines(report)))
    ids = {i for d in report.documents for i in d.memory_suggestions}
    if ids and _is_interactive():
        store = resolve_store(None)
        suggestions = [s for s in memory.pending_suggestions(store=store) if s.id in ids]
        decide_suggestions(suggestions, "ingest", store, "default")
    if any(d.status == "incomplete" for d in report.documents):
        raise typer.Exit(1)


def _ingest_github(yes: bool, repos: str | None, force: bool) -> None:
    """The checklist (unless --yes or --repos), then the ingest of the repos to read.

    The login and listing are fetched once here and passed on, so neither is sent twice.
    """
    store = resolve_store(None)
    connector = get_connector("github")
    login, listings = connector.login(), _listings(connector)
    names: list[str] | None = None
    if repos is not None:
        names = [name.strip() for name in repos.split(",") if name.strip()]
    elif not yes:
        names = _checklist(login, listings, store, force)
        if names is None:
            typer.echo("Cancelled: no repo was read.")
            return
    report = ingest_github(
        names, force=force, store=store, connector=connector, login=login, listings=listings
    )
    if not report.documents:
        typer.echo("No repos to read.")
    _finish(report)


def _listings(connector: GitHubConnector) -> list[RepoListing]:
    """The user's repos by name; names and flags only, no repo content."""
    return sorted(connector.list_repos(), key=lambda repo: repo.name.casefold())


def _checklist(
    login: str, listings: list[RepoListing], store: BaseStore, force: bool
) -> list[str] | None:
    """Show the repos, let the user flip ticks; save and return them, or `None` on `q`."""
    ticked = starting_ticks(listings, load_ticks(store, "default"))
    while True:
        typer.echo("\n".join(checklist_lines(listings, ticked)))
        unchanged = 0 if force else probably_unchanged(store, "default", listings, ticked)
        typer.echo(cost_line(len(ticked), unchanged, TOKENS_PER_REPO))
        line = typer.prompt(
            "Numbers or ranges to flip (empty line accepts, q cancels)",
            default="",
            show_default=False,
        ).strip()
        if line.lower() == "q":
            return None
        if not line:
            break
        flips = parse_flips(line, len(listings))
        if isinstance(flips, str):
            typer.echo(flips)
            continue
        for number in sorted(flips):
            repo = listings[number - 1]
            if repo.fork:
                typer.echo(f"{number}. {repo.name} is a fork; forks are not read")
            else:
                ticked ^= {repo.full_name}
    save_ticks(store, "default", login, ticked, {repo.full_name for repo in listings})
    return sorted(ticked)


@app.command("connect")
def connect_command(
    source: Annotated[str, typer.Argument(help="What to connect: github.")],
    yes: Annotated[bool, typer.Option(help="Save the starting ticks without a checklist.")] = False,
) -> None:
    """Connect a source: check the GitHub login, then choose and save the repos to read.

    Reads no repo and calls no model; "vault ingest github" reads the saved repos.
    """
    if source != "github":
        raise _fail("Only github can be connected.")
    try:
        connector = get_connector("github")
        login = connector.login()
        typer.echo(f"GitHub login: {login}\ntoken: {TOKEN_SOURCE_LINES[connector.token_source]}")
        store = resolve_store(None)
        listings = _listings(connector)
        if not listings:
            typer.echo(f"No repos found for {login}.")
            return
        if yes:
            ticked = sorted(starting_ticks(listings, load_ticks(store, "default")))
            save_ticks(store, "default", login, ticked, {repo.full_name for repo in listings})
        else:
            ticked = _checklist(login, listings, store, force=False)
    except (ConnectorError, ConfigError) as error:
        raise _fail(error) from error
    if ticked is None:
        typer.echo("Cancelled: nothing saved.")
        return
    typer.echo(f'Saved {len(ticked)} repos. Run "vault ingest github" to read them.')


@app.command("export")
def export_command(
    file: Annotated[Path, typer.Argument(help="The JSON file to write.")],
    confirmed_only: Annotated[
        bool, typer.Option(help="Only confirmed facts: what other components see.")
    ] = False,
    force: Annotated[bool, typer.Option(help="Overwrite the file if it exists.")] = False,
) -> None:
    """Write the vault to a Profile JSON file: contact, preferences and every fact."""
    if file.exists() and not force:
        raise _fail(f"{file} exists; pass --force to overwrite it.")
    try:
        profile = export_profile(resolve_store(None), confirmed_only=confirmed_only)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
    except ExportError as error:
        raise _fail(error) from error
    except OSError as error:
        raise _fail(f"{file}: cannot write ({error.strerror})") from error
    count = {
        s: sum(f.status == s for f in profile.facts) for s in ("confirmed", "proposed", "rejected")
    }
    typer.echo(
        f"Exported {len(profile.facts)} facts ({count['confirmed']} confirmed, "
        f"{count['proposed']} proposed, {count['rejected']} rejected) to {file}\n"
        "This file holds your personal data; keep it out of git."
    )


@app.command("import")
def import_command(
    file: Annotated[Path, typer.Argument(help="A Profile JSON file, e.g. from vault export.")],
) -> None:
    """Load a Profile JSON file as proposals to review; nothing is confirmed or overwritten."""
    try:
        counts = import_profile(file)
    except (BackupError, VaultBusy) as error:
        raise _fail(error) from error
    typer.echo(
        f"Imported from {file.name}: {counts.proposed} proposed, {counts.evidence_added} "
        f"evidence added, {counts.questions} questions, {counts.rejected_skipped} rejected "
        f"skipped; contact {counts.contact}; preferences {counts.preferences}"
    )
    if counts.proposed:
        typer.echo('Next: run "vault review".')


def _fact_lines(facts: list[Fact]) -> list[str]:
    """`id | kind | status | text`, bullets indented under their parent."""
    ids = {fact.id for fact in facts}
    children: dict[str, list[Fact]] = {}
    for fact in facts:
        if fact.part_of in ids:
            children.setdefault(fact.part_of, []).append(fact)
    lines = []
    for fact in facts:
        if fact.part_of not in ids:
            lines.append(f"{fact.id} | {fact.kind} | {fact.status} | {_text(fact)}")
            lines += [f"    {c.id} | {_text(c)}" for c in children.get(fact.id, [])]
    return lines


def _text(fact: Fact) -> str:
    return fact.text + (" (edited)" if fact.original_text else "")


@app.command("show")
def show(
    status: Annotated[
        str | None, typer.Option(help="Only facts with this status: proposed, confirmed, rejected.")
    ] = None,
    kind: Annotated[str | None, typer.Option(help="Only facts of this kind, e.g. project.")] = None,
) -> None:
    """List what the vault holds: facts, then the contact."""
    store = resolve_store(None)
    _daily_summary(store)
    _unsearchable(store)
    facts = [f for f in load_facts(store, status=status) if kind is None or f.kind == kind]
    typer.echo("\n".join(_fact_lines(facts)) or "No facts.")
    lost = review.orphans(store=store)
    if lost:
        typer.echo(f"\n{len(lost)} bullets need a new entry (see vault review)")
    _open_questions_line(store)
    contact = get_contact(store)
    typer.echo(f"\ncontact: {contact.model_dump_json(exclude_none=True) if contact else 'none'}")


# --- review ---


@app.command("review")
def review_command() -> None:
    """Confirm, edit or reject proposed facts entry by entry, then decide rule suggestions."""
    if not _is_interactive():
        raise _fail("Not a terminal: nothing was decided.")
    store = resolve_store(None)
    _daily_summary(store)
    if not review.pending_facts(store=store) and not review.orphans(store=store):
        if not memory.pending_suggestions(store=store):
            typer.echo("Nothing to review.")
            _open_questions_line(store)
            return
    typer.echo(Walk(store).run().line())
    _unsearchable(store)
    _open_questions_line(store)


def _unsearchable(store: BaseStore) -> None:
    """Warn when confirmed facts cannot be found by search yet (V-007)."""
    if (line := unsearchable_line(store)) is not None:
        typer.echo(line)


# --- search ---

SEARCH_FIX = 'fix: start Ollama ("ollama serve"), then run "vault reindex"'


@app.command("search")
def search_command(
    query: Annotated[str, typer.Argument(help='What to look for, e.g. "C++ game developer".')],
    kind: Annotated[
        list[str] | None, typer.Option(help="Only facts of this kind; repeat for more.")
    ] = None,
    limit: Annotated[int, typer.Option(help="How many hits to show.")] = 5,
    min_score: Annotated[float | None, typer.Option(help="Drop hits scoring below this.")] = None,
    rerank: Annotated[bool, typer.Option(help="Let the cheap model reorder the hits.")] = False,
) -> None:
    """Search confirmed facts by meaning and by words, exactly as other components see them.

    A repo name, an exact word or a typo of one counts; when the best hit holds none of the
    words and is not close in meaning, it says "No close match" (V-011).
    """
    store = resolve_store(None)
    profile = reader(store=store)
    try:
        hits = profile.search(query, limit, kind=kind or None, min_score=min_score, rerank=rerank)
    except SearchUnavailableError as error:
        raise _fail(f"{error}\n{SEARCH_FIX}") from None
    except ValueError as error:
        raise _fail(error) from None
    if (line := unsearchable_line(store)) is not None:
        typer.echo(line)
    if not hits:
        typer.echo("No confirmed facts match.")
        return
    if profile.no_close_match(query, hits):
        best = hits[0]
        typer.echo(f"No close match (best: {best.score:.3f} {best.fact.id} {best.fact.text})")
        return
    for rank, hit in enumerate(hits, start=1):
        fact = hit.fact
        parent = profile.fact(fact.part_of) if fact.part_of else None
        where = f"  (in {parent.details.get('name') or parent.text})" if parent else ""
        typer.echo(f"{rank}  {hit.score:.3f}  {fact.kind}  {fact.id}  {fact.text}{where}")


@app.command("reindex")
def reindex_command(
    everything: Annotated[
        bool, typer.Option("--all", help="Embed every confirmed fact again (new model).")
    ] = False,
) -> None:
    """Make confirmed facts searchable: those confirmed before V-007 or while Ollama was down.

    Run with --all after changing EMBEDDINGS_MODEL. Known limits: a store holding vectors
    of two sizes is not detected, and an entry edited while Ollama was down can still be
    found by its old text until this runs.
    """
    try:
        counts = reindex(everything=everything, store=resolve_store(None))
    except VaultBusy as error:
        raise _fail(error) from None
    typer.echo(
        f"embedded {counts.embedded}, already up to date {counts.up_to_date}, "
        f"failed {counts.failed}"
    )
    if counts.failed:
        raise _fail(SEARCH_FIX)


def _open_questions_line(store: BaseStore) -> None:
    count = questions.open_count(store=store)
    if count:
        typer.echo(f"\n{count} open questions (see vault questions)")


@app.command("confirm")
def confirm_command(
    fact_ids: Annotated[list[str], typer.Argument(help="Fact ids, entries before bullets.")],
) -> None:
    """Confirm facts in the order given."""
    store = resolve_store(None)
    refused = False
    for fact_id in fact_ids:
        try:
            review.confirm(fact_id, store=store)
        except review.ReviewError as error:
            typer.echo(f"{fact_id}: {error}")
            refused = True
        else:
            typer.echo(f"{fact_id}: confirmed")
    if refused:
        raise typer.Exit(1)


@app.command("reject")
def reject_command(
    fact_id: Annotated[str, typer.Argument(help="The fact to reject.")],
    move_bullets_to: Annotated[
        str | None, typer.Option(help="Move this entry's bullets not said elsewhere here.")
    ] = None,
    with_bullets: Annotated[
        bool, typer.Option(help="Reject this entry's bullets not said elsewhere too.")
    ] = False,
) -> None:
    """Reject a fact. An entry with bullets said nowhere else needs an option."""
    store = resolve_store(None)
    try:
        changed = review.reject(
            fact_id, move_bullets_to=move_bullets_to, with_bullets=with_bullets, store=store
        )
    except review.ReviewError as error:
        raise _fail(f"{fact_id}: {error}") from error
    typer.echo(_changed_lines(changed))


@app.command("edit")
def edit_command(fact_id: Annotated[str, typer.Argument(help="The fact to edit.")]) -> None:
    """Edit a fact's text and details in $EDITOR."""
    if not _is_interactive():
        raise _fail("Not a terminal: nothing was edited.")
    store = resolve_store(None)
    fact = next((f for f in load_facts(store) if f.id == fact_id), None)
    if fact is None:
        raise _fail(f"unknown fact id {fact_id}")
    edits = edit_form(fact)
    if edits is None:
        typer.echo("Nothing changed.")
        return
    try:
        edited = review.edit(fact_id, edits, store=store)
    except review.ReviewError as error:
        raise _fail(f"{fact_id}: {error}") from error
    typer.echo(f"{edited.id}: {edited.text}")


@app.command("move")
def move_command(
    fact_id: Annotated[str, typer.Argument(help="The bullet to move.")],
    to: Annotated[str, typer.Option(help="The entry to move it under.")],
) -> None:
    """Move a bullet under another entry of the same kind."""
    try:
        changed = review.move(fact_id, to, store=resolve_store(None))
    except review.ReviewError as error:
        raise _fail(f"{fact_id}: {error}") from error
    typer.echo(_changed_lines(changed))


@app.command("merge")
def merge_command(
    fact_id: Annotated[str, typer.Argument(help="The duplicate.")],
    into: Annotated[str, typer.Option(help="The fact it repeats, which is kept.")],
) -> None:
    """Merge a duplicate into the fact it repeats; its evidence and bullets are kept."""
    try:
        changed = review.merge(fact_id, into, store=resolve_store(None))
    except review.ReviewError as error:
        raise _fail(f"{fact_id}: {error}") from error
    typer.echo(_changed_lines(changed))


def _changed_lines(facts: list[Fact]) -> str:
    return "\n".join(f"{f.id} | {f.status} | {f.part_of or '-'} | {f.text}" for f in facts)


# --- questions ---


@app.command("questions")
def questions_command(
    list_only: Annotated[
        bool, typer.Option("--list", help="Print open questions without asking.")
    ] = False,
) -> None:
    """Answer the vault's open questions: pick an option, type an answer or dismiss."""
    store = resolve_store(None)
    if list_only:
        facts = {fact.id: fact for fact in load_facts(store)}
        blocks = [block(q, facts) for q in questions.open_questions(store=store)]
        typer.echo("\n\n".join(blocks) or "No open questions.")
        return
    if not _is_interactive():
        raise _fail(
            "Not a terminal: nothing was answered. "
            "Use vault questions --list, vault answer or vault dismiss."
        )
    if not questions.open_questions(store=store):
        typer.echo("No open questions.")
        return
    typer.echo(QuestionWalk(store).run().line())


@app.command("answer")
def answer_command(
    question_id: Annotated[str, typer.Argument(help="The question to answer.")],
    option: Annotated[int | None, typer.Option(help="The option's number, as listed.")] = None,
    text: Annotated[str | None, typer.Option(help="A typed answer; changes no fact.")] = None,
) -> None:
    """Answer a question with one of its options or a typed answer."""
    if (option is None) == (text is None):
        raise _fail("Give exactly one of --option and --text.")
    store = resolve_store(None)
    before = {fact.id: fact for fact in load_facts(store)}
    try:
        answered = questions.answer(
            question_id, option=None if option is None else option - 1, text=text, store=store
        )
    except questions.QuestionError as error:
        raise _fail(f"{question_id}: {error}") from error
    typer.echo(f"{answered.id}: {answered.status}")
    changed = [f for f in load_facts(store) if before.get(f.id) != f]
    if changed:
        typer.echo(_changed_lines(changed))


@app.command("dismiss")
def dismiss_command(
    question_id: Annotated[str, typer.Argument(help="The question to dismiss.")],
    reason: Annotated[str | None, typer.Option(help="Why, for your own record.")] = None,
) -> None:
    """Close a question without an answer; no fact changes."""
    try:
        dismissed = questions.dismiss(question_id, reason, store=resolve_store(None))
    except questions.QuestionError as error:
        raise _fail(f"{question_id}: {error}") from error
    typer.echo(f"{dismissed.id}: {dismissed.status}")


# --- rules ---


@app.command("remember")
def remember(note: Annotated[str, typer.Argument(help="The rule, one short sentence.")]) -> None:
    """Save a standing rule for how the vault reads future documents."""
    try:
        saved = memory.add_rule(note, "remember", store=resolve_store(None))
    except memory.RuleError as error:
        raise _fail(f"Not saved: {error}.") from error
    typer.echo(f"Saved: {saved}")


@app.command("memory")
def memory_command() -> None:
    """List the saved rules, numbered."""
    rules = memory.list_rules(store=resolve_store(None))
    typer.echo("\n".join(f"{n}. {rule}" for n, rule in enumerate(rules, start=1)) or "No rules.")


@app.command("forget")
def forget(
    number: Annotated[int, typer.Argument(help="The rule's number in vault memory.")],
) -> None:
    """Remove a saved rule."""
    try:
        removed = memory.forget_rule(number, store=resolve_store(None))
    except memory.RuleError as error:
        raise _fail(error) from error
    typer.echo(f"Removed: {removed}")


# --- preferences and contact ---


@app.command("prefs")
def prefs(
    role: Annotated[list[str] | None, typer.Option(help="Target role (repeat; replaces).")] = None,
    level: Annotated[
        list[str] | None, typer.Option(help="intern, junior, mid or senior (repeat; replaces).")
    ] = None,
    city: Annotated[list[str] | None, typer.Option(help="City (repeat; replaces).")] = None,
    remote: Annotated[bool | None, typer.Option(help="Remote jobs are fine.")] = None,
    salary_floor: Annotated[int | None, typer.Option(help="Monthly PKR floor.")] = None,
    clear_salary_floor: Annotated[bool, typer.Option(help="Unset the salary floor.")] = False,
    daily_cap: Annotated[int | None, typer.Option(help="Most applications sent a day.")] = None,
) -> None:
    """Show your job preferences, or change them with flags."""
    store = resolve_store(None)
    changes = {
        key: value
        for key, value in {
            "target_roles": role,
            "experience_levels": level,
            "cities": city,
            "remote_ok": remote,
            "salary_floor_pkr_monthly": salary_floor,
            "daily_send_cap": daily_cap,
        }.items()
        if value is not None
    }
    if clear_salary_floor:
        changes["salary_floor_pkr_monthly"] = None
    if changes:
        try:
            set_preferences(store=store, **changes)
        except ValidationError as error:
            problems = "; ".join(f"{e['loc'][0]}: {e['msg']}" for e in error.errors())
            raise _fail(f"Not saved: {problems}") from error
    current = get_preferences(store=store)
    default = city_default(store=store)
    cities = ", ".join(current.cities) or (f"{default} (default from contact)" if default else "-")
    floor = current.salary_floor_pkr_monthly
    typer.echo(
        f"target_roles: {', '.join(current.target_roles) or '-'}\n"
        f"experience_levels: {', '.join(current.experience_levels) or '-'}\n"
        f"cities: {cities}\n"
        f"remote_ok: {'yes' if current.remote_ok else 'no'}\n"
        f"salary_floor_pkr_monthly: {floor if floor is not None else 'unset'}\n"
        f"daily_send_cap: {current.daily_send_cap}"
    )


@app.command("contact")
def contact(
    name: Annotated[str | None, typer.Option(help="Your name.")] = None,
    email: Annotated[str | None, typer.Option(help="Email.")] = None,
    phone: Annotated[str | None, typer.Option(help="Phone.")] = None,
    city: Annotated[str | None, typer.Option(help="City.")] = None,
    link: Annotated[
        list[str] | None, typer.Option(help="key=url (repeat); key= removes the link.")
    ] = None,
) -> None:
    """Show your contact, or change it with flags. What you type here wins over any CV."""
    store = resolve_store(None)
    links: dict[str, str | None] = {}
    for item in link or []:
        key, equals, url = item.partition("=")
        if not equals or not key.strip():
            raise _fail(f"--link needs key=url, got {item!r}")
        links[key] = url.strip() or None
    if any(value is not None for value in (name, email, phone, city)) or links:
        try:
            set_contact(store=store, name=name, email=email, phone=phone, city=city, links=links)
        except ValueError as error:  # includes pydantic's ValidationError
            raise _fail(f"Not saved: {error}") from error
    current = get_contact(store)
    typer.echo(current.model_dump_json(indent=2, exclude_none=True) if current else "No contact.")


add_eval_command(app, SPEC, extra={"files": FILES_SPEC, "github": GITHUB_SPEC}, summary=section7)
