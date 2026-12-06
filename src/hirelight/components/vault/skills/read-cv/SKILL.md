---
name: read-cv
description: How to read a CV or resume (LaTeX source or PDF text) into proposed facts, the contact and questions. Use it whenever the document is a CV.
---

# Reading a CV

Use few turns: the contact, every entry and the certificates and interests can go in
one turn, then the skills lines in the next. Copy wording from the CV; never improve,
merge or add to it.

Write `text` and `details` as plain text, without LaTeX markup: `\&` becomes `&`, `--`
becomes `-`, and commands such as `\textbf{...}` are dropped. The `quote` stays an exact
copy of the document.

## Header

Call `propose_contact` once with the name, email, phone and the profile links that are
written out in the document (in LaTeX, the URL inside `\href{...}` counts). If a link
shows only a label such as "portfolio" or a bare handle such as "LinkedIn: jsmith", and
no URL, leave it out. The header is never a fact.

## Education, experience, projects

Call `propose_entry` once per entry, with all its bullets. Code links the bullets to the
entry, so send every entry in the same turn.

- `text` names the role or degree, the organisation, the place and the dates as written,
  e.g. "Teaching Assistant, Data Structures at Punjab University College of Information
  Technology (PUCIT), Lahore, Jan 2026 - Present". For a project: "<name> project built
  with <tech list>". `quote` is the entry's heading.
- Put the parts in `details`: `org`, `role` or `degree`, `location`, `dates`, `cgpa`,
  `tech`, `link`.
- `bullets`: one item per bullet, `text` = the bullet, `quote` = its exact words.
- A sub-heading inside an entry (a line with its own bullets under it, such as a client
  or a part of the job) is not a bullet: put its bullets under the entry and leave the
  sub-heading out.
- A link label with no URL ("Github: repo-name", "Research Paper") is not a bullet or a
  fact. A URL written out in the document goes in `details.link`; otherwise leave it out.
- If a bullet is refused, fix it with `propose_fact` and `part_of` = the entry's id.

## Skills

Skill facts come only from the CV's skills lists. Tech named only in a project or job
(its tech list or bullets) stays in that entry's `details.tech`; do not make skills of it.

Call `propose_skills` once per skills line, after the entries, so their ids exist:
`category` = the line's heading, `quote` = the whole line, `items` = every item exactly
as listed ("C/C++" stays one item; soft skills count too). Set each item's `proven_by`
to the ids of experience or project entries whose tech list or bullets name the skill
(from the `propose_entry` replies); leave it empty when none does.

## Second document

If `find_facts` shows the CV is already stored (for example the PDF after the `.tex`),
a fact with the same text only gets this document's quote as evidence. For an entry
stored under other wording, pass its id as `existing_fact_id` to `propose_entry`, so no
second entry is made.

## Interests and hobbies

One `other` fact with `propose_fact` listing them, e.g. "Interests: exploring Linux
systems, touch typing".

## Certifications

One `certificate` fact each with `propose_fact`, `text` as written, `details.issuer` and
`details.year`.

## Questions

Ask only when a fact cannot be stated without guessing: an entry with no dates at all, a
team project with no stated role, or a statement that contradicts a stored fact found
with `find_facts`. A clean CV usually needs no question. For a CV that repeats or
contradicts stored facts, follow the conflict-check skill.

## Ignore

LaTeX preamble, macros, comments and layout; record them once with `ignore_item`.
