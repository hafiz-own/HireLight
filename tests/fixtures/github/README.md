# GitHub fixtures (V-005)

Saved GitHub API responses of 14 of bitbyte's public repos, recorded on 5 Dec 2026 with
`uv run python tests/fixtures/github/record.py` (GET requests only, through the connector's
own client; a private repo is refused). Each `<repo>.json` maps `path?query` (query sorted)
to `{status, body, headers?}`; `hirelight.testing.github_replay` serves them.

- Bodies keep only the fields the connector reads: no emails, permissions or draft releases.
- `user.json` keeps only `login`; `user_repos.json` holds the 14 repos, cut to the
  `RepoListing` fields, with no `Link` header (its page count would reveal the repo total).
- V-010 (7 Dec 2026) added `updated_at` and `default_branch` to the `user_repos.json` items and
  `updated_at` to each repo's metadata body, from one GET-only `/user/repos` call through the
  connector, instead of recording again (that keeps the saved texts). So those two values are
  from 7 Dec while the rest is from 5 Dec; `record.py` now keeps both fields.
- `expected/Dots_and_Boxes.txt` is the code-built text, checked against the live API
  (13 commits, first 2025-07-15, last 2025-07-16).

Hand-made responses are not committed here: they are built inside the tests (an empty
repository's 409, one commit with no `Link` header, a missing or oversized README, a
draft release, 401, a rate-limit 403, a two-page listing, a private repo).
