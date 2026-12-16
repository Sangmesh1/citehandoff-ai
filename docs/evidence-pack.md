# CiteHandoff AI — Evidence pack

The builder supplied **GPT-6.3 Astra · Extra High** as the project label for Stages 1 and 2 and Stage 3 milestones M2 through M4. The original M1 record is unchanged. The app uses local MiniLM for search and optionally Qwen3-1.7B for passage selection and follow-up suggestions.

| Stage | Task | Model | Reasoning Effort | Key Decisions | Artifacts | Test Results |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Understand | GPT-6.3 Astra | Extra High | Cite approved passages, hand off doubtful answers, confirm leads and measure quality and cost. | [01-understand.md](01-understand.md), [walkthrough.md](walkthrough.md), [AGENTS.md](../AGENTS.md) | Documentation and links checked |
| 2 | Plan | GPT-6.3 Astra | Extra High | One database per business, citations tied to each turn, safe lead retries, five milestones and a free-tier option. | [02-plan.md](02-plan.md), [evidence-pack.md](evidence-pack.md), [.gitignore](../.gitignore), [walkthrough.md](walkthrough.md) | 33 JSON examples and 13 local links checked. 29 tests planned |
| 3 · M1 | Build staff access and source management | Codex (GPT-6) | Not reported | Admin-only drafts, hashed credentials and tokens, atomic revisions, plain-text previews and a 5 MiB upload limit. | [FastAPI backend](../backend/), [migration 001](../backend/app/migrations/001_sources.sql), [Next.js frontend](../frontend/), [fixtures](../tests/conftest.py), [tests](../tests/test_sources.py), [walkthrough](walkthrough.md) and this log | 5 passed in 5.35 seconds, including Chromium |
| 3 · M2 | Publish and retrieve evidence | GPT-6.3 Astra | Extra High | Approve the newest revision, swap both indexes atomically, filter before ranking and gate by cosine similarity. | [Migration 002](../backend/app/migrations/002_search.sql), [retrieval](../backend/app/retrieval/), [source service](../backend/app/services/sources.py), [API](../backend/app/api/sources.py), [admin UI](../frontend/components/SourceManager.tsx), [tests](../tests/test_retrieval.py), [calibration](../tests/fixtures/calibration.json) and [walkthrough](walkthrough.md) | 5 M2 and 5 M1 tests passed in 15.42 seconds |
| 3 · M3 | Build cited chat and human handoff | GPT-6.3 Astra | Extra High | Bind each citation to the visitor's turn, recheck publication, allow one clarification, save retry-safe cases and require an owner for resolution. | [Migration 003](../backend/app/migrations/003_chat_handoffs.sql), [visitor sessions](../backend/app/api/sessions.py), [chat](../backend/app/api/chat.py), [handoffs](../backend/app/api/handoffs.py), [services](../backend/app/services/), [embed](../frontend/public/embed.js), [widget](../frontend/components/ChatWidget.tsx), [citations](../frontend/components/CitationPanel.tsx), [queue](../frontend/components/HandoffQueue.tsx), [tests](../tests/test_chat.py) and [walkthrough](walkthrough.md) | 7 M3, 5 M2 and 5 M1 tests passed in 16.12 seconds |
| 3 · M4 | Build confirmed lead capture | GPT-6.3 Astra | Extra High | Sign the review for ten minutes, require explicit confirmation, deduplicate by conversation and key, classify at save time and restrict contact details to the review and operator inbox. | [Migration 004](../backend/app/migrations/004_leads.sql), [service](../backend/app/services/leads.py), [API](../backend/app/api/leads.py), [widget form](../frontend/components/LeadConfirmation.tsx), [operator page](../frontend/app/operator/leads/page.tsx), [inbox](../frontend/components/LeadInbox.tsx), [tests](../tests/test_leads.py) and [walkthrough](walkthrough.md) | 5 M4 and 17 earlier cases passed in 21.54 seconds |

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

Separately, real CPU inference produced normalized 384-dimensional vectors. On `minilm-support-v1`, the four supported questions ranked their labeled passage first and six unsupported questions fell below the 0.61 cutoff. This was calibration on a small fixture. Independent evaluation remains pending. A separate browser run with real weights published two passages, retrieved the invoice passage and confirmed retirement removed both from search.

## M3 verification · 16 December 2026

**17 passed, 0 failed, 0 skipped in 16.12 seconds.** All five M1, five M2 and seven M3 cases ran against temporary databases. The migration test now checks upgrades through schema version 3 and repeated startup. The suites use deterministic vectors and isolated model responses. Chromium ran the exported Next.js pages against FastAPI.

| Automated case | Result | Evidence |
| --- | --- | --- |
| `test_inline_citation_and_access` | Passed | Two claims opened their own quotes. Another conversation, an uncited passage and a retired source returned 404. Changed messages and stale replays returned 409. |
| `test_reject_invalid_claims` | Passed | Invented and unretrieved IDs, weak selected evidence, missing topics, altered prices, dropped exceptions, withdrawal and opposing statements led to cases. No rejected answer appeared in chat. |
| `test_clarify_once_or_skip_to_person` | Passed | One plan clarification allowed a supported answer or routed continued ambiguity to a person. Direct requests skipped inference. |
| `test_injection_cannot_authorize_actions` | Passed | Instructions in a question or published FAQ stopped before selection. Forged role and confirmation fields failed validation. |
| `test_dependency_failure_and_replay` | Passed | Search, selection and verification failures saved cases. Storage failure rolled the turn back with 503. Concurrent retries returned one case ID. |
| `test_claim_and_resolve_case` | Passed | Two operators raced. One claimed the case and one got 409. A non-owner got 403, a blank note got 422 and the owner closed the case with a note. |
| `test_widget_and_queue_in_browser` | Passed | Two local origins exercised the embed, first message, citation, direct request, evidence review, claim and resolution. |

The browser exposed a timing issue with typing before React was ready. The widget now waits to enable the input. Both complete runs after the fix passed in 17.05 and 16.12 seconds. The production build, TypeScript, ESLint, Ruff, Python lock and installed dependency checks passed.

A separate temporary database and real CPU models exercised MiniLM and Qwen3-1.7B Q4_K_M through llama.cpp on loopback. The invoice and Studio Saturday questions each returned an exact quote with a readable citation. A direct request saved a case and SQLite reported no foreign key violations. This small integration check does not establish the M5 release targets.

## M4 verification · 17 December 2026

**22 passed, 0 failed, 0 skipped in 21.54 seconds.** The final run covered five M1, five M2, seven M3 and five M4 cases. The migration test preserved the original source and reached schema version 4 with foreign keys enabled after both upgrades. Tests used temporary SQLite databases, a controlled clock and the exported Next.js pages in Chromium.

| Automated case | Result | Evidence |
| --- | --- | --- |
| `test_preview_has_no_side_effect` | Passed | A simulated model could only suggest the form. A proposed save was rejected. Review wrote zero leads. Invalid contacts, missing or false consent, edits, switched keys, a forged signature, a different conversation and the ten-minute expiry all blocked saving. |
| `test_key_replay_and_conflict` | Passed | A missing key gave 400. A database failure gave 503 without a receipt. A confirmed save gave 201. A retry after preview expiry gave 200 and the same ID. Changed details gave 409. Separate conversations could reuse the same key. |
| `test_concurrent_confirmations` | Passed | Two simultaneous confirmations returned 201 and 200 with the same receipt. SQLite held one row and reported no foreign key violations. |
| `test_off_hours_and_privacy` | Passed | The 16:59:59 and 17:00 saves in Asia/Kolkata fell on opposite sides of closing. Operator permissions, filters, pagination, redacted chat history, evaluation example fields and access logs were checked. |
| `test_confirmation_in_browser` | Passed | Cancelling left the inbox empty. Editing required a new review. A forced write failure and a lost receipt both showed retry. Three attempts used the same key and payload. One request appeared in the inbox. Navigation, filters, mobile width and sign-out passed. |

The first combined run exposed a test-order issue. Starting the browser server changed where Uvicorn sent its log messages. The privacy test now captures the access logger directly and verifies both the expected log line and the absence of contact values. Both subsequent combined runs passed. We also checked the form and inbox visually, disabled requests for missing navigation files and added a browser assertion for those requests.

The production build, TypeScript, ESLint, Ruff formatting and lint, Python lock and installed dependency checks passed. A separate local Qwen3-1.7B run used two follow-up prompts. Both returned `prepare_lead`. The preview left the lead count at zero. After confirmation, a new app instance using the same database returned the original receipt on retry and the row count stayed at one. The evaluation suite and cost dashboard remain in M5.
