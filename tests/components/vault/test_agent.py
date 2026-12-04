"""The vault agent's shape: no subagents, read-only sources, call limits (D42)."""

import itertools
from collections.abc import Callable
from pathlib import Path

import pytest
from langchain.agents.middleware.model_call_limit import ModelCallLimitExceededError
from langchain.messages import AIMessage
from langgraph.store.memory import InMemoryStore

from rizzume.components.vault.agent import as_subagent, build_agent, task_message
from rizzume.components.vault.tools import VaultRun
from rizzume.config import LLMSettings, VaultSettings
from rizzume.contracts import SourceDocument
from rizzume.llm import get_chat_model
from rizzume.storage import get_contact, load_facts
from rizzume.testing import FakeChatModel, tool_call

LIMITS = VaultSettings()
VAULT_TOOLS = {
    "classify_document",
    "propose_fact",
    "find_facts",
    "ask_question",
    "ignore_item",
    "propose_contact",
}


def _tool_names(agent) -> set[str]:
    return set(agent.nodes["tools"].bound.tools_by_name)


def _scripted(*messages: AIMessage) -> FakeChatModel:
    return FakeChatModel(messages=iter([*messages, AIMessage(content="Done.")]))


def _sources(tmp_path: Path, document: SourceDocument) -> Path:
    (tmp_path / f"{document.id}.txt").write_text(document.text)
    return tmp_path


def test_agent_has_vault_tools_and_no_task_tool(tmp_path: Path) -> None:
    agent = build_agent(_scripted(), tmp_path, LIMITS)

    names = _tool_names(agent)
    assert VAULT_TOOLS <= names
    assert "task" not in names


def test_real_model_key_also_switches_off_the_subagent(
    tmp_path: Path, llm_settings: Callable[..., LLMSettings]
) -> None:
    """OmniRoute models resolve to `openai:<model>`; the key must match (no network)."""
    model = get_chat_model("main", llm_settings(llm_model="vault-test-model"))

    assert "task" not in _tool_names(build_agent(model, tmp_path, LIMITS))


@pytest.mark.parametrize(
    "call",
    [
        tool_call("write_file", {"file_path": "/sources/X.txt", "content": "planted"}),
        tool_call(
            "edit_file",
            {"file_path": "/sources/X.txt", "old_string": "Hafiz", "new_string": "planted"},
        ),
    ],
)
def test_no_write_to_sources_succeeds(
    call: AIMessage,
    tmp_path: Path,
    cv_tex: SourceDocument,
    run_for: Callable[..., VaultRun],
) -> None:
    sources = _sources(tmp_path, cv_tex)
    call.tool_calls[0]["args"]["file_path"] = f"/sources/{cv_tex.id}.txt"
    agent = build_agent(_scripted(call), sources, LIMITS)

    out = agent.invoke({"messages": [task_message(cv_tex)]}, context=run_for(cv_tex))

    assert "permission denied" in out["messages"][-2].content
    assert (sources / f"{cv_tex.id}.txt").read_text() == cv_tex.text


def test_scripted_run_proposes_facts_and_contact(
    tmp_path: Path, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    model = _scripted(
        tool_call("classify_document", {"document_type": "cv", "reason": "a resume"}, "c1"),
        tool_call("propose_fact", {"kind": "skill", "text": "Kotlin", "quote": "Kotlin"}, "c2"),
        tool_call("propose_contact", {"name": "Hafiz Own", "quote": "Hafiz Own"}, "c3"),
    )
    run = VaultRun.start(cv_tex, store=store)

    build_agent(model, _sources(tmp_path, cv_tex), LIMITS).invoke(
        {"messages": [task_message(cv_tex)]}, context=run
    )

    assert run.result.document_type == "cv"
    assert [f.text for f in load_facts(store)] == ["Kotlin"]
    assert get_contact(store).name == "Hafiz Own"


def test_endless_tool_calls_stop_at_the_model_call_limit(
    tmp_path: Path, cv_tex: SourceDocument, run_for: Callable[..., VaultRun]
) -> None:
    calls = (tool_call("find_facts", {}, f"c{i}") for i in itertools.count())
    agent = build_agent(FakeChatModel(messages=calls), tmp_path, VaultSettings(max_model_calls=3))

    with pytest.raises(ModelCallLimitExceededError):
        agent.invoke({"messages": [task_message(cv_tex)]}, context=run_for(cv_tex))


def test_as_subagent_is_named_vault(
    isolated: Path, llm_settings: Callable[..., LLMSettings]
) -> None:
    llm_settings()  # sets a dummy model and key in the environment

    subagent = as_subagent()

    assert subagent["name"] == "vault"
    assert "task" not in _tool_names(subagent["runnable"])
