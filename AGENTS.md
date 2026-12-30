# Coding Problems Repository

Practice repository for technical interview preparation across DSA (`leetcode/`, `custom/`, `algorithms/`, `data_structures/`), low-level design (`lld/systems/`, `lld/projects/`, `lld/components/`), high-level system design (`hld/`), standalone design-pattern notes (`design_patterns/`), and AI-assisted codebase rounds (`ai-assisted-repo/`).

## Commands

- Run a C++ solution: `./run.sh <leetcode|algorithms|data_structures> <name>`
- Run all systems-components tests: `python3 lld/components/run_tests.py`
- Run one systems-components suite: `python3 lld/components/run_tests.py <slug>` or `python3 -m lld.components.test_<slug>`
- Commit and push a single file with the repo date format (`M.D.YYYY - <tags>`): `./push.sh <file> <category>`

## Mock Interview Mode

Whenever the user asks you to act as an interviewer, run a mock interview, answer clarifying questions in character, grade an attempt, or turn a problem description into a starter docstring in this repository:

- Read [MOCK_INTERVIEWER.md](MOCK_INTERVIEWER.md) in full before replying and follow its protocol strictly.
- Check each domain's `interviewer_specs/` folder (`lld/interviewer_specs/` with `systems/`, `projects/`, `components/`; `ai-assisted-repo/interviewer_specs/`; and `hld/interviewer_specs/`) for private interviewer specs holding both predetermined clarifications and 45-to-60-minute ground-truth grading notes; load the matching file silently before Turn 1 and never reveal either section to the candidate mid-round.
- Stay passive on information release: answer only what the user asked, and do not volunteer unasked constraints, data models, edge cases, hints, or solutions while in character.
- When writing a problem statement docstring in `lld/systems/*.py`, `lld/components/*.py`, or `custom/*.py`, include only high-level product requirements and keep implementation hints, data structures, and clarifying-question answers out of the file.

## Repository Conventions

- Unfinished single-file starters in `lld/systems/` and `lld/components/` use a `todo_` prefix until implemented; `run_tests.py <slug>` and `test_<slug>.py` still accept the unprefixed slug.
- Do not leave `__pycache__` or compiled artifacts in `leetcode/`.
- Keep commit messages in `M.D.YYYY - <tags>` format on `main` with Jerry's git identity and no agent co-author trailers.
- Additional project memory lives in `~/agent-memory/coding-problems/INDEX.md` and `~/agent-memory/mock-interviews/INDEX.md`.
