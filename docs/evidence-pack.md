# CiteHandoff AI — Evidence pack

The builder supplied **GPT-6.3 Astra · Extra High** as the project label for Stages 1, 2 and Stage 3 M2. The original M1 record is unchanged. M2 uses local MiniLM for embeddings.

| Stage | Task | Model | Reasoning Effort | Key Decisions | Artifacts | Test Results |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Understand | GPT-6.3 Astra | Extra High | Cite approved passages, hand off doubtful answers, confirm leads and measure quality and cost. | [01-understand.md](01-understand.md), [walkthrough.md](walkthrough.md), [AGENTS.md](../AGENTS.md) | Documentation and links checked |
| 2 | Plan | GPT-6.3 Astra | Extra High | One database per business, citations tied to each turn, safe lead retries, five milestones and a free-tier option. | [02-plan.md](02-plan.md), [evidence-pack.md](evidence-pack.md), [.gitignore](../.gitignore), [walkthrough.md](walkthrough.md) | 33 JSON examples and 13 local links checked. 29 tests planned |
| 3 · M1 | Build staff access and source management | Codex (GPT-6) | Not reported | Admin-only drafts, hashed credentials and tokens, atomic revisions, plain-text previews and a 5 MiB upload limit. | [FastAPI backend](../backend/), [migration 001](../backend/app/migrations/001_sources.sql), [Next.js frontend](../frontend/), [fixtures](../tests/conftest.py), [tests](../tests/test_sources.py), [walkthrough](walkthrough.md) and this log | 5 passed in 5.35 seconds, including Chromium |
| 3 · M2 | Publish and retrieve evidence | GPT-6.3 Astra | Extra High | Approve the newest revision, swap both indexes atomically, filter before ranking and gate by cosine similarity. | [Migration 002](../backend/app/migrations/002_search.sql), [retrieval](../backend/app/retrieval/), [source service](../backend/app/services/sources.py), [API](../backend/app/api/sources.py), [admin UI](../frontend/components/SourceManager.tsx), [tests](../tests/test_retrieval.py), [calibration](../tests/fixtures/calibration.json) and [walkthrough](walkthrough.md) | 5 M2 and 5 M1 tests passed in 15.42 seconds |

## M1 verification · 16 December 2026

The final local run used Python 3.12.1, pytest 9.2.0, temporary SQLite databases and a Chromium browser against the exported Next.js pages served by FastAPI.

| Automated case | Result | Evidence |
| --- | --- | --- |
| `test_migrate_twice_and_check_foreign_keys` | Passed | Schema stayed at version 1. SQLite rejected an orphan passage. |
| `test_staff_access_matrix` | Passed | Anonymous, expired, inactive, operator and admin access checked. Logout revoked the session. |
| `test_upload_and_preview_draft` | Passed | TXT, Markdown, text PDF and FAQ kept their order. Drafts stayed private. Revision, pagination and size boundary checked. |
| `test_reject_bad_upload_without_rows` | Passed | Invalid input and a forced database failure left no partial source records. |
| `test_admin_preview_in_browser` | Passed | Sign-in, literal markup, FAQ creation, draft selection, revision, mobile width and sign-out verified. |

The Next.js production build, TypeScript, ESLint, Ruff, dependency lock checks and a separate CLI provisioning check also passed.

## M2 verification · 16 December 2026

**10 passed, 0 failed, 0 skipped in 15.42 seconds.** The five M1 cases above ran again. The migration case now starts at schema version 1 and verifies that upgrading twice preserves the original source, enforces foreign keys and finishes at version 2.

| Automated case | Result | Evidence |
| --- | --- | --- |
| `test_publish_swaps_versions_or_rolls_back` | Passed | Admin approval, model failure, mid-transaction rollback, retry, concurrent edit, expiry, live badges and retirement checked. |
| `test_filter_before_top_k` | Passed | 36 ineligible index entries could not crowd out the active passage. A second database returned no evidence. |
| `test_bm25_exact_and_vector_paraphrase` | Passed | Exact plan code, weekend paraphrase, ten-hit limits and model mismatch checked. |
| `test_fusion_deduplicates_and_breaks_ties` | Passed | One result per passage, reciprocal ranks from both lists, ascending ID tie-break and five-result limit checked. |
| `test_confidence_boundary` | Passed | At a test cutoff of 0.75, 0.749 stopped and 0.75 passed. Missing calibration, stale or incomplete evidence and conflicting prices stopped verification. |

The suite used fixed embeddings and Chromium. The first combined run exposed two competing status messages in the draft preview. After fixing that UI issue, both combined reruns passed. The production build, TypeScript, ESLint, Ruff and the Python lock and environment checks passed.

Separately, real CPU inference produced normalized 384-dimensional vectors. On `minilm-support-v1`, the four supported questions ranked their labeled passage first and six unsupported questions fell below the 0.61 cutoff. This was calibration on a small fixture. Independent evaluation remains pending. A separate browser run with real weights published two passages, retrieved the invoice passage and confirmed retirement removed both from search. M3–M5 remain unimplemented.
