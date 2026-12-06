---
name: conflict-check
description: How to handle a document that repeats or contradicts facts already stored. Use it whenever find_facts shows stored facts the document also talks about.
---

# Checking a document against stored facts

Stored facts of any status count, except rejected ones. You never change a stored fact:
a contradiction becomes a question, and the user decides.

Go through the document one statement at a time. For each, find the stored fact it is
about (`find_facts` with a key word; `grep` over `/sources/` when the wording differs),
then do exactly one of these:

## 1. It says the same thing: add evidence, never a new fact

Other words, more or less detail, first person ("I taught ...") are still the same
fact. Call the proposing tool with `existing_fact_id` = the stored id and the document's
quote. Do not propose it again in the new wording: that would be a duplicate.

## 2. It contradicts the fact: ask, propose nothing

A different number ("about 40 students" vs "100+ students"), date, language or tool
("Python with pygame" vs "C++ and Raylib"), role, or team size for the same thing is a
contradiction. Call `ask_question` with `kind="conflict"` and one option: `fact_id` = the
stored fact, `text` = the document's version, `quote` = its exact words. Then propose
nothing for that statement, and do not pass the stored fact's id as `existing_fact_id`
with this quote: the quote does not support it.

Entries are the exception: when the statement names a stored education, experience or
project entry, call `propose_entry` with `existing_fact_id` = that entry and `details` as
the document gives them (`dates`, `cgpa`, `link`). Code compares those, files the question
itself and replies; do not ask again about the same detail.

## 3. It is new: propose it

Only what no stored fact covers. Tech or tools named in passing are not skills: in a
document that is not a CV, propose a skill only from a list of skills.

## Ambiguity

When something cannot be stated without guessing (no dates at all, a team project with
no stated part), call `ask_question` with `kind="ambiguity"` and no options.

Ask at most one question per real problem, and never what the document already answers.
