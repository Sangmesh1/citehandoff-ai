# CiteHandoff AI — Evidence pack

The builder supplied **GPT-6.3 Astra · Extra High** for Stages 1 and 2. For M1, only the Codex model family was available. The application uses no inference model in M1.

| Stage | Task | Model | Reasoning Effort | Key Decisions | Artifacts | Test Results |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Understand | GPT-6.3 Astra | Extra High | Cite approved passages, hand off doubtful answers, confirm leads and measure quality and cost. | [01-understand.md](01-understand.md), [walkthrough.md](walkthrough.md), [AGENTS.md](../AGENTS.md) | Documentation and links checked |
| 2 | Plan | GPT-6.3 Astra | Extra High | One database per business, citations tied to each turn, safe lead retries, five milestones and a free-tier option. | [02-plan.md](02-plan.md), [evidence-pack.md](evidence-pack.md), [.gitignore](../.gitignore), [walkthrough.md](walkthrough.md) | 33 JSON examples and 13 local links checked. 29 tests planned |
| 3 · M1 | Build staff access and source management | Codex (GPT-6) | Not reported | Admin-only drafts, hashed credentials and tokens, atomic revisions, plain-text previews and a 5 MiB upload limit. | [FastAPI backend](../backend/), [migration 001](../backend/app/migrations/001_sources.sql), [Next.js frontend](../frontend/), [fixtures](../tests/conftest.py), [tests](../tests/test_sources.py), [walkthrough](walkthrough.md) and this log | 5 passed in 5.35 seconds, including Chromium |

## M1 verification · 16 December 2026

The final local run used Python 3.12.1, pytest 9.2.0, temporary SQLite databases and a Chromium browser against the exported Next.js pages served by FastAPI.

| Automated case | Result | Evidence |
| --- | --- | --- |
| `test_migrate_twice_and_check_foreign_keys` | Passed | Schema stayed at version 1. SQLite rejected an orphan passage. |
| `test_staff_access_matrix` | Passed | Anonymous, expired, inactive, operator and admin access checked. Logout revoked the session. |
| `test_upload_and_preview_draft` | Passed | TXT, Markdown, text PDF and FAQ kept their order. Drafts stayed private. Revision, pagination and size boundary checked. |
| `test_reject_bad_upload_without_rows` | Passed | Invalid input and a forced database failure left no partial source records. |
| `test_admin_preview_in_browser` | Passed | Sign-in, literal markup, FAQ creation, draft selection, revision, mobile width and sign-out verified. |

The Next.js production build, TypeScript, ESLint, Ruff, dependency lock checks and a separate CLI provisioning check also passed. M2–M5 remain unimplemented.
