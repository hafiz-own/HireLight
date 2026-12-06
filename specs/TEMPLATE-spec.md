# Spec NNN: <feature name>

| | |
|---|---|
| Status | Draft / Approved / Done |
| Component | e.g. tailor (`prd/02-resume-tailor.md`) |
| Spec ID | e.g. T-004 |
| PRD refs | e.g. RT-3, RT-4 |
| Contracts touched | e.g. ResumeDocument v1 -> v2 |

## Goal

One or two sentences: what the user can do after this feature that they couldn't before.

## User stories

- As a <user>, I want <action> so that <benefit>.

## Behaviour

What happens, step by step. Inputs, outputs, and the data models touched.

## Edge cases and errors

- What if the input is empty, malformed, too long, in Urdu, a duplicate ...
- What the user sees when it fails.

## Out of scope

What this feature deliberately does not do (so it doesn't creep).

## Judgment criteria

Which of the component's judgment criteria this spec affects, and how we will measure it (test, eval, manual check).

## Acceptance checks

The exact tests or commands that prove it works. Each one must pass before commit.

- [ ] `uv run pytest tests/<path>::<test_name>`: <what it proves>
- [ ] Manual: `uv run hirelight ...` shows <expected result>

## Open questions

Anything still undecided. Resolve before the plan.
