# LangChain human-in-the-loop for approvals (F-007)

Date: 4 Dec 2026. Installed: langchain 1.5.2, langgraph 1.2.25, deepagents 0.7.44.

## Docs read (LangChain docs MCP)

- https://docs.langchain.com/oss/python/langchain/human-in-the-loop (decision types)
- https://docs.langchain.com/oss/python/concepts/human-in-the-loop (batched review)
- https://docs.langchain.com/oss/python/langchain/frontend/human-in-the-loop (interrupt payload, `HITLRequest`)

Findings, close to the docs:

- The interrupt value is `{"action_requests": [{"name", "args", "description"}], "review_configs": [{"action_name", "allowed_decisions"}]}`.
- Resume with `Command(resume={"decisions": [...]})`, one decision per action request, in order.
- Decision types: `{"type": "approve"}`; `{"type": "edit", "edited_action": {"name", "args"}}`; `{"type": "reject", "message": "..."}` (message optional; a default "not executed, do not retry" message is used without it); `{"type": "respond", "message": "..."}` for ask-user tools only. The docs warn not to use `respond` to deny an action.
- Batched mode (default) pauses once per model turn; `interrupt_mode="per_call"` exists from langchain 1.4.6.

## Verified (scratch script, fake model)

`create_agent(Fake, tools=[send_email], checkpointer=InMemorySaver(), middleware=[HumanInTheLoopMiddleware(interrupt_on={"send_email": True})])`, where `Fake` is a `GenericFakeChatModel` subclass whose `bind_tools` returns `self`, scripted to call `send_email(to="hr@x.com", subject="Hi")`:

- First invoke returns `__interrupt__`; keys `action_requests`, `review_configs`; `allowed_decisions` `['approve', 'edit', 'reject', 'respond']`; `description` starts "Tool execution requires approval". The tool had **not** run.
- approve: tool ran with the original args.
- edit: tool ran with the edited args; the tool message tells the model a reviewer replaced the call.
- reject with message "No.": tool did not run; tool message "User rejected the tool call for `send_email` with reason: No."

## Decision for HireLight

`ApprovalRequest` mirrors the action request (`action` = name, `payload` = args, `preview` = description). We support approve, edit, reject; not `respond` (not an approval). Helpers convert an action request into an `ApprovalRequest` and our decision into the dict above. The agent pause is the second layer; the component's own code still refuses to act without an approved, hash-matching request (CLAUDE.md rule 1).
