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

## Plan measurements (read-only, 7 Dec 2026)

Method: `~/HireLight/data/hirelight.db` opened with `mode=ro`; the 162 confirmed facts put into an
in-memory store; real `nomic-embed-text` through Ollama (16 s for both texts). Both the old search
text and the new one (with `repo: <name>`) were embedded. Nothing was written to any store.

### Vector similarity alone (top hit), old -> new search text

| query | old | new | top hit |
|---|---|---|---|
| matrix | 0.616 | 0.605 | a Text to Scene bullet (wrong) |
| matirx | 0.483 | 0.482 | an e-commerce bullet (wrong) |
| dotfiles | 0.589 | 0.585 | wa-focus (wrong) |
| portal | 0.647 | 0.635 | dsa_portal (right) |
| Python backend API job | 0.663 | 0.654 | Text to Scene (right) |
| C++ game developer | 0.706 | 0.692 | Space Invaders (right) |
| SQL database design role | 0.671 | 0.671 | Inventory Management (right) |
| hyprland | 0.732 | 0.732 | matrix (right) |
| whatsapp extension | 0.737 | 0.735 | wa-focus (right) |
| kubernetes (absent) | 0.557 | 0.547 | - |
| blockchain (absent) | 0.617 | 0.617 | - |
| accounting (absent) | 0.633 | 0.634 | - |
| photoshop (absent) | 0.683 | 0.677 | - |
| react native (absent) | 0.624 | 0.614 | - |
| flutter mobile app (absent) | 0.583 | 0.565 | - |

Putting the repo name into the embedded text does not fix name queries. Word matching has to.

### Word boost and fuzzy rules (simulated on the saved scores)

- `fuzz.ratio` >= 80 with words of 5+ letters: 8/9 right. "matrix" lost to an Al-Hadi bullet
  ("matric students"), and the absent "react native" matched "exact" and "reach", "native"
  matched "active" and "negative".
- Typo-only fuzzy (a query word found in no fact; 6+ letters; OSA distance <= 1, <= 2 from 9
  letters): 9/9 right at word boosts 0.10/0.20, 0.15/0.30 and 0.20/0.40 (boost/cap). OSA
  distances: matirx-matrix 1, matric-matrix 1, native-active 2.
- With 0.15/0.30, the top scores were: matrix 0.735, matirx 0.587, dotfiles 0.669, portal 0.785,
  Python backend 1.004, C++ game 1.042, SQL 1.121, hyprland 0.932, whatsapp extension 1.085.
  Absent topics: kubernetes 0.547, blockchain 0.617, accounting 0.634, photoshop 0.677, react
  native 0.814 (the word "react" matches the React projects), flutter mobile app 0.707.
- No single minimum score separates the two groups (real 0.587 against absent 0.814). The rule
  "no query word matched and similarity < 0.70" flags the four pure absent topics and none of the
  9 real queries. "react native" and "flutter mobile app" each match a real word, so they are shown.
