# V-010: does a release on an existing tag change a repo's `updated_at` or `pushed_at`?

Date: 7 Dec 2026. Asked by bitbyte before V-010 (skip unchanged GitHub repos from the listing).
Result: **not settled**. V-010 therefore does not rely on the timestamps for releases (D55).

## Why it matters

V-010 skips the full download of a repo (about 6 GETs) when its listing values match the ones saved
at the last read. The repo text holds a releases line, so a release published on an existing tag,
which needs no push, could change the text while `pushed_at` stays the same. If `updated_at` also
stays the same, a skip based on the timestamps alone would miss the release.

## Method

GET requests only, with `gh api -X GET`, on bitbyte's public non-fork repos:

1. `GET /user/repos?affiliation=owner&visibility=public&per_page=100`, then
   `GET /repos/{r}/releases?per_page=5` for each repo, to find repos that have releases.
2. For each such repo: `GET /repos/{r}` (`created_at`, `pushed_at`, `updated_at`) and the releases'
   `created_at`, `published_at` and `target_commitish`.
3. A tag-to-commit lookup (`/git/ref/tags/{t}`, then `/commits/{sha}`) failed with HTTP 422
   because of a bug in the shell script (the object type was passed with the sha). This made no
   difference: the release and repo timestamps alone already show why the check cannot answer
   the question.

The test that would answer it: publish a release on an existing tag of a repo with no later
activity, and compare the repo's timestamps before and after. A GET can only work if some repo's
last event is such a release. None of bitbyte's repos has that shape.

## Data (GET, 7 Dec 2026)

| repo | release | release created_at | release published_at | repo pushed_at | repo updated_at |
|---|---|---|---|---|---|
| hafiz-own/ashen_road | v1 | 2026-11-04T14:24:33Z | 2026-11-04T14:42:11Z | 2026-11-04T17:25:46Z | 2026-11-04T17:25:50Z |
| hafiz-own/ashen_road | v2 | 2026-11-04T14:24:33Z | 2026-11-04T14:43:44Z | (same) | (same) |
| hafiz-own/Dots_and_Boxes | first_release | 2025-07-16T06:25:51Z | 2025-07-16T07:28:48Z | 2025-07-16T08:04:32Z | 2025-10-14T09:40:52Z |
| hafiz-own/Dots_and_Boxes | (draft, untitled) | 2025-07-16T06:45:56Z | null | (same) | (same) |
| hafiz-own/Youtube_blocker | FirstRelease | 2026-07-08T21:22:50Z | 2026-07-08T21:50:19Z | 2026-07-08T22:02:04Z | 2026-07-08T22:02:11Z |

## Findings

- In every repo, a push came after the last release, so whatever the release did to the
  timestamps is hidden. Inconclusive.
- A release's `created_at` is the date of its tag's commit, not the date the release was made.
- `updated_at` moves with no push or release: Dots_and_Boxes shows 2025-10-14, three months after
  its last push. The likely causes, not verified, are a star or a settings change. This gives false
  "changed" results, which cost GETs but never miss a change.
- `updated_at` comes about 4 to 7 seconds after `pushed_at` on a push.

## Decision

Offered: (a) one releases GET per repo whose listing matches, which is correct whatever GitHub does;
(b) bitbyte publishes a test release and I GET before and after; (c) both. bitbyte chose (a) (D55).
The controlled test was not done.

## Related: default branch (not verified)

The README is read from the default branch. Switching the default branch to another existing branch
needs no push, and whether it moves `updated_at` was not checked. `/user/repos` already returns
`default_branch`, so V-010 compares it as well, at no GET cost (D55).

## Baseline: today's repeat ingest (bitbyte's log, 7 Dec 2026)

bitbyte ran `uv run hirelight vault ingest github` twice before V-010 (29 ticked repos, 5 forks
skipped, store in `~/HireLight/data`).

- Run 1 (first read; the records are dated 2026-12-06): 4 batches, 107 model calls, `gpt-5.6-luna`
  476,335 in, 31,766 out, 508,101 total; proposed 105, unchanged 19, questions 1. The checklist had
  estimated about 623,500 tokens.
- Run 2 (nothing changed): the checklist said `29 repos ticked, 29 probably unchanged (skipped),
  about 0 tokens`, yet the ingest sent **178 GitHub requests**:
  - `/user` and `/user/repos` twice each (once for the checklist in `cli.py`, once in `ingest_github`);
  - 6 per repo x 29 = 174: metadata, `/languages`, `/commits?per_page=1`, the last commits page
    (through `/repositories/{id}/commits`, the `Link` header URL), `/releases?per_page=5`, `/readme`.
  Every repo was then skipped `unchanged since 2026-12-06`, with 0 tokens.
- httpx logs each request at INFO in the CLI, so the V-010 live check counts requests from those lines.
- Expected after V-010: 31 requests for the same run (`/user`, `/user/repos`, 29 `/releases`).
