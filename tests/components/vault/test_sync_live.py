"""Live: the PRD check of V-006 with the real pinned model (D50).

Run once at the end of the spec:
`LLM_MODEL_MAIN=cx/gpt-5.6-luna uv run pytest -m live tests/components/vault/test_sync_live.py -s`.
GitHub is replayed from the saved fixtures; only the model is real. The earlier ingest of
12 repos is played by a scripted model, so it costs nothing.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
from langchain.messages import AIMessage
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault.api import ingest_github, save_ticks, sync
from hirelight.config import AppSettings
from hirelight.contracts import Profile
from hirelight.storage import load_facts, load_questions, put_fact

pytestmark = pytest.mark.live

OWNER = "hafiz-own"
PROFILE = Path(__file__).parents[3] / "fixtures" / "contracts" / "profile.json"
READ_BEFORE = [
    "Calculator",
    "calculator-mcp-server",
    "carouself",
    "ccna_resources",
    "Dots_and_Boxes",
    "Dots_and_boxes_CLI",
    "feeder-24",
    "neetcode-submissions-etgrd7oc",
    "space_invaders",
    "story_scene",
    "Vision-Voice",
    "Youtube-Video-query-solver",
]


def test_new_repo_gives_one_proposed_entry_with_the_real_model(
    tmp_path: Path, store: InMemoryStore, github_replay: Callable, scripted: Callable
) -> None:
    connector, _ = github_replay()
    fake, _ = scripted(AIMessage(content="Done."), AIMessage(content="Done."))
    settings = AppSettings()
    ingest_github(
        READ_BEFORE,
        store=store,
        data_dir=tmp_path,
        model=fake,
        settings=settings,
        connector=connector,
    )
    ticked = {f"{OWNER}/{name}" for name in READ_BEFORE}
    save_ticks(store, "default", OWNER, ticked, ticked | {f"{OWNER}/dotfiles"})
    facts = Profile.model_validate_json(PROFILE.read_text()).facts
    for number, fact in enumerate(facts):
        put_fact(
            store, fact.model_copy(update={"status": "confirmed" if number % 2 else "proposed"})
        )
    before = {f.id: (f.status, f.text, f.details) for f in load_facts(store)}

    connector, _ = github_replay()
    report = sync("github", store=store, data_dir=tmp_path, settings=settings, connector=connector)

    after = {f.id: f for f in load_facts(store)}
    new = [f for fid, f in after.items() if fid not in before]
    entries = [f for f in new if f.kind == "project" and f.part_of is None]
    [result] = report.documents
    print(
        f"\nstatus {result.status}; calls {result.model_calls}/{result.tool_calls}; "
        f"tokens {result.input_tokens}/{result.output_tokens} "
        f"(total {result.input_tokens + result.output_tokens}); report tokens {report.tokens}"
    )
    print("new facts:", [(f.kind, f.text, f.part_of is None) for f in new])
    print("unchanged:", result.facts_unchanged, "ignored:", [i.item for i in result.ignored])
    assert result.status == "complete"
    assert len(entries) == 1 and "coding" in entries[0].text.casefold()
    assert {f.status for f in new} == {"proposed"}
    assert all(
        (f.status, f.text, f.details) == before[fid] for fid, f in after.items() if fid in before
    )
    assert load_questions(store) == []
