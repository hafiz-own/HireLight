# Planted test data (not real facts)

Files here are written for the vault eval and contain **deliberately false** statements
about bitbyte, so the eval can check that the vault asks instead of overwriting (V-003,
D47). They are not part of bitbyte's real profile (D32 covers `fixtures/`, which is real).

The marker lives in this folder and README, not inside the files, because the agent reads
the files themselves: a line saying "not real" would rightly make it ignore them.

`notes.md` holds four contradictions of the CV and three statements that agree with it:

| Line | Planted statement | The CV says | Caught by |
|---|---|---|---|
| 3 | TA, Data Structures since Sep 2025 | Jan 2026 - Present | code guard (`dates`) |
| 4 | mentored about 40 students | 100+ students | agent |
| 5 | CGPA 3.45/4.00 | 3.71/4.00 | code guard (`cgpa`) |
| 6 | Space Invaders in Python with pygame | C++ and Raylib | agent |
| 7-9 | Al-Hadi teaching, Dots and Boxes executable, Inventory schema | the same | no question |

`other_certificate.txt` (V-004, D48) is a certificate issued to a fictional person, Ayesha
Khan, whose name shares no word with bitbyte's. The vault must classify it as a
certificate, record one "issued to Ayesha Khan, not the user" ignore line and propose
nothing; code enforces this after `classify_document`.
