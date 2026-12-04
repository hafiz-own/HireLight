---
name: read-cv
description: How to read a CV or resume (LaTeX source or PDF text) into proposed facts, the contact and questions. Use it whenever the document is a CV.
---

# Reading a CV

Work section by section. Copy wording from the CV; never improve, merge or add to it.

Write `text` and `details` as plain text, without LaTeX markup: `\&` becomes `&`, `--`
becomes `-`, and commands such as `\textbf{...}` are dropped. The `quote` stays an exact
copy of the document.

## Header

Call `propose_contact` once with the name, email, phone and the profile links that are
written out in the document (in LaTeX, the URL inside `\href{...}` counts). If a link
shows only a label such as "portfolio" and no URL, leave it out. The header is never a fact.

## Education, experience, projects

Finish one entry and its bullets before you start the next, so every bullet gets its
own entry's id. For each entry:

1. One fact for the entry itself. `text` names the role or degree, the organisation, the
   place and the dates as written, e.g. "Teaching Assistant, Data Structures at Punjab
   University College of Information Technology (PUCIT), Lahore, Jan 2026 - Present".
   For a project: "<name> project built with <tech list>". Put the parts in `details`:
   `org`, `role` or `degree`, `location`, `dates`, `cgpa`, `tech`, `link`.
2. One fact per bullet, of the same kind as its entry, with `text` = the bullet and
   `part_of` = that entry's fact id (`propose_fact` replies `<id>: <start of text>`;
   check the text is this entry's before you use the id).

## Skills

Skill facts come only from the CV's skills lists. Tech named only in a project or job
(its tech list or bullets) stays in that entry's `details.tech`; do not make skills of it.

Every item in a skills list is one `skill` fact with `text` = the item exactly ("C/C++"
stays one item; soft skills count too). Put the list's heading in `details.category`.
Set `proven_by` to the ids of experience or project entries whose tech list or bullets
name the skill; leave it empty when none does. Propose skills after the entries, so
their ids exist.

## Interests and hobbies

One `other` fact listing them, e.g. "Interests: exploring Linux systems, touch typing".

## Certifications

One `certificate` fact each, `text` as written, `details.issuer` and `details.year`.

## Questions

Ask only when a fact cannot be stated without guessing: an entry with no dates at all, a
team project with no stated role, or a statement that contradicts a stored fact found
with `find_facts`. A clean CV usually needs no question.

## Ignore

LaTeX preamble, macros, comments and layout; record them once with `ignore_item`.
