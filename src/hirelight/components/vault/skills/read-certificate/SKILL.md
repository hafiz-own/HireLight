---
name: read-certificate
description: How to read a certificate or a transcript into facts and ignore lines. Use it whenever the document is a certificate or transcript.
---

# Reading a certificate or transcript

Follow what classify_document replied about the holder's name first. If it says the
document is not the user's, stop. If it asks for a question, ask it once (unless a user
rule already says that name is the user's), then still record everything below: the
facts stay proposed, and the user's answer and review decide.

## Certificate

Call `propose_fact` once with kind `certificate`:

- `text`: the course or certificate title and the issuer as written, with the year, e.g.
  "Introduction to Cloud Computing - IBM/edX (2024)".
- `details`: `issuer`, `year`, `platform` when printed, and `credential_url` when a
  verification URL is printed.
- `quote`: the title as printed.

Call `find_facts(kind="certificate")` first. A certificate stored under other wording gets
this quote as evidence through `existing_fact_id`. A single course that belongs to a stored
programme is a new certificate, not a conflict. The title's subjects are not skills.

## Transcript

1. Call `find_facts(kind="education")`, then `propose_entry` for the degree with
   `existing_fact_id` = the stored education entry and `details` holding only `degree`,
   `org` and `cgpa` as printed. Do not pass the session years as `dates`: a session is the
   planned span, not the dates studied.
2. Make one `other` fact with `propose_fact`: "Relevant coursework: <titles>", listing the
   courses most relevant to a computing job, each title copied as printed. Quote one
   course line. Courses are never skills.

## Ignore, once each, with ignore_item

Always record these, even when the text is short or came from an image:

Per-semester grades and marks; the roll or registration number and a parent's name
(identifiers, not facts about skills or work); signatures and signatory titles; seals;
verification URLs other than the credential URL; grading scales; issuance and validity
footers.
