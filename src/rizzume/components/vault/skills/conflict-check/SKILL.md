---
name: conflict-check
description: How to handle a document that repeats or contradicts facts already stored. Use it whenever find_facts shows stored facts the document also talks about.
---

# Checking a document against stored facts

Stored facts of any status count, except rejected ones. You never change a stored fact:
a contradiction becomes a question, and the user decides.

## Entries: let code compare

When the document mentions a stored education, experience or project entry, call
`propose_entry` with `existing_fact_id` = the stored id and `details` as the document
gives them (`dates`, `cgpa`, `link`). Code compares those and, if they differ, files the
question itself and puts the bullets under the stored entry. Read its reply; do not ask
again about the same detail.

## Contradictions only meaning shows

Compare what the document says with the stored facts by meaning: a team project vs a
solo one, a different number ("about 40 students" vs "100+"), another language or tool
for the same project. Use `find_facts`, and `grep` over `/sources/` when the wording
differs.

For each real contradiction, call `ask_question` with `kind="conflict"` and one option
per stored fact it contradicts: `fact_id`, the document's version as `text`, and its exact
`quote`. Do **not** also propose that version as a fact.

## Not a conflict

A statement that says the same thing in other words, or only adds detail, is not a
conflict: add evidence with `existing_fact_id` and ask nothing.

## Ambiguity

When something cannot be stated without guessing (no dates at all, a team project with
no stated part), call `ask_question` with `kind="ambiguity"` and no options.

Ask at most one question per real problem, and never what the document already answers.
