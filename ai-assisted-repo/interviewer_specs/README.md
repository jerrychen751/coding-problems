# AI-Assisted Codebase Interviewer Specs

This folder holds private mock-interviewer specs for AI-assisted multi-module repository exercises under `../expense-manager/`, `../permissions-system/`, and `../trip-manager/`.

Every spec file combines two private sections:

- **Turn-1 opening prompt and predetermined clarifications:** passive answers released strictly when the candidate asks the corresponding question, plus mid-round wrenches and a 4-rung hint ladder.
- **45-to-60-minute ground-truth design/solution and optimal clarifying checklist:** realistic interview-scope reference designs, core workflows, tradeoffs, and high-signal clarifying questions.

## How Interviewers Use This Folder

- Before Turn 1 of any AI-assisted repo mock interview (see [MOCK_INTERVIEWER.md](../../MOCK_INTERVIEWER.md)), load the matching spec silently as your private reference.
- Never show, open, quote, cite, or reveal either section of a spec file to the candidate during the round.
- Deliver only the upfront opening prompt on Turn 1. Release predetermined clarifications strictly when asked, bounce design choices back to the candidate, and use the ground-truth section only for active probing and post-interview grading.

## Index (3 Specs)

- [Expense Manager](expense_manager.md) -> `../expense-manager/`
- [Permissions Management System](permissions_system.md) -> `../permissions-system/`
- [Train Trip Manager](trip_manager.md) -> `../trip-manager/`
