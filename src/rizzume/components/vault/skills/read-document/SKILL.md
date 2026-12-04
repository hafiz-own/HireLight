---
name: read-document
description: How to read a project write-up or the user's notes into facts and ignore lines. Use it whenever the document is a project_doc or notes.
---

# Reading a project write-up or notes

Record only what the document says about the user's own work and life, in its words.

## Project write-up

1. Call `find_facts(kind="project")` to find the stored project it describes.
2. A statement the stored project or its bullets already make gets evidence: pass the
   stored id as `existing_fact_id`, with this document's quote.
3. A new statement about the user's own work on it becomes a bullet: `propose_fact` with
   kind `project` and `part_of` = the stored project's id. With no stored project, call
   `propose_entry` for it with its bullets.
4. A statement that contradicts the stored project follows the conflict-check skill.
5. Tech or tools named in passing go in the entry's `details.tech`; they are never skills.

## Notes

- One fact per statement about the user: an achievement, a role, a certificate, a project.
- A statement that only restates a stored entry (the same role, degree or project) gets
  evidence on that entry through `existing_fact_id`; do not add it as a bullet.
- Skills only from an explicit list of skills (`propose_skills` with the list as the quote).
- Plans and wishes ("I want to learn ..."), to-do items and opinions are not facts: ignore
  each with a reason such as "a plan, not a fact".

## Not about the user

Text about other people or general content (lecture notes, articles) is ignored with a
reason; a document with nothing about the user gets one ignore line and no facts.
