# V-011: why `vault search` misses repos (bitbyte's report, 7 Dec 2026)

## What bitbyte saw

In `~/HireLight` (the testing copy), after the GitHub ingest and a review that confirmed every fact:

- `vault search matrix`: the top 5 were Text to Scene Generator bullets, an Al-Hadi teaching
  bullet and a Space Invaders bullet (0.588 to 0.616). None was from the `matrix` repo.
- `vault search dotfiles`: wa-focus, feeder-24 and a PUCIT TA bullet (0.572 to 0.589). None was
  the matrix bullet that literally says "dotfiles".
- `vault search portal` (before the review): Space Invaders and Text to Scene (0.520 to 0.545).
  The `dsa_portal` facts were still proposed then.

## What was checked (read-only queries on `~/HireLight/data/hirelight.db`)

- After the review: 162 facts, all confirmed, 162 vectors. So nothing was missing from the index.
- The `matrix` repo is stored as the project "A reproducible Hyprland desktop for Arch Linux.",
  with bullets. One bullet says "One command turns a fresh Arch install into the full setup:
  packages, dotfiles, session services and ...". `details.link` is
  `https://github.com/hafiz-own/matrix`, and `details.tech` lists 40 tools.
- What is embedded (`storage/profile.py` `search_text`, D51): the fact's text, the parent entry's
  text and `tech: ...`. **The repo name is not in it**: it lives only in `details.link`.
- Ranking (`ProfileReader.search`): vector similarity plus `SKILL_BOOST` 0.05 for each query term
  that names a skill or tech, capped at `MAX_BOOST` 0.15. Words in the fact's text get no boost.
- The CLI's `--min-score` defaults to none, so the 5 nearest facts always print, however weak.

## Fuzzy words: library check

- `rapidfuzz` 3.14.7 is already a direct dependency (`pyproject.toml`; used by
  `components/vault/text.py` and the eval matcher, D43). No new package is needed.
- stdlib `difflib.SequenceMatcher` ratios, measured for comparison: matirx/matrix 0.83,
  dotfile/dotfiles 0.93, portl/portal 0.91, port/portal 0.80, react/reactive 0.77,
  java/javascript 0.57. Short words get high ratios against longer words ("port" against
  "portal"), so fuzzy matching needs a minimum word length and a threshold. Both are measured
  in the plan.
