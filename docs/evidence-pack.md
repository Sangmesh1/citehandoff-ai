# CiteHandoff AI — Evidence pack

The builder supplied **GPT-6.3 Astra · Extra High** as the project label for Stages 1, 2, 4 and 5, Stage 3 milestones M2 through M5, the SaaS layer and account management. The original M1 record is unchanged. The app uses local MiniLM for search and optionally Qwen3-1.7B for passage selection and follow-up suggestions.

| Stage | Task | Model | Reasoning Effort | Key Decisions | Artifacts | Test Results |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Understand | GPT-6.3 Astra | Extra High | Cite approved passages, hand off doubtful answers, confirm leads and measure quality and cost. | [01-understand.md](01-understand.md), [walkthrough.md](walkthrough.md), [AGENTS.md](../AGENTS.md) | Documentation and links checked |
| 2 | Plan | GPT-6.3 Astra | Extra High | One database per business, citations tied to each turn, safe lead retries, five milestones and a free-tier option. | [02-plan.md](02-plan.md), [evidence-pack.md](evidence-pack.md), [.gitignore](../.gitignore), [walkthrough.md](walkthrough.md) | 33 JSON examples and 13 local links checked. 29 tests planned |
| 3 · M1 | Build staff access and source management | Codex (GPT-6) | Not reported | Admin-only drafts, hashed credentials and tokens, atomic revisions, plain-text previews and a 5 MiB upload limit. | [FastAPI backend](../backend/), [migration 001](../backend/app/migrations/001_sources.sql), [Next.js frontend](../frontend/), [fixtures](../tests/conftest.py), [tests](../tests/test_sources.py), [walkthrough](walkthrough.md) and this log | 5 passed in 5.35 seconds, including Chromium |
| 3 · M2 | Publish and retrieve evidence | GPT-6.3 Astra | Extra High | Approve the newest revision, swap both indexes atomically, filter before ranking and gate by cosine similarity. | [Migration 002](../backend/app/migrations/002_search.sql), [retrieval](../backend/app/retrieval/), [source service](../backend/app/services/sources.py), [API](../backend/app/api/sources.py), [admin UI](../frontend/components/SourceManager.tsx), [tests](../tests/test_retrieval.py), [calibration](../tests/fixtures/calibration.json) and [walkthrough](walkthrough.md) | 5 M2 and 5 M1 tests passed in 15.42 seconds |
| 3 · M3 | Build cited chat and human handoff | GPT-6.3 Astra | Extra High | Bind each citation to the visitor's turn, recheck publication, allow one clarification, save retry-safe cases and require an owner for resolution. | [Migration 003](../backend/app/migrations/003_chat_handoffs.sql), [visitor sessions](../backend/app/api/sessions.py), [chat](../backend/app/api/chat.py), [handoffs](../backend/app/api/handoffs.py), [services](../backend/app/services/), [embed](../frontend/public/embed.js), [widget](../frontend/components/ChatWidget.tsx), [citations](../frontend/components/CitationPanel.tsx), [queue](../frontend/components/HandoffQueue.tsx), [tests](../tests/test_chat.py) and [walkthrough](walkthrough.md) | 7 M3, 5 M2 and 5 M1 tests passed in 16.12 seconds |
| 3 · M4 | Build confirmed lead capture | GPT-6.3 Astra | Extra High | Sign the review for ten minutes, require explicit confirmation, deduplicate by conversation and key, classify at save time and restrict contact details to the review and operator inbox. | [Migration 004](../backend/app/migrations/004_leads.sql), [service](../backend/app/services/leads.py), [API](../backend/app/api/leads.py), [widget form](../frontend/components/LeadConfirmation.tsx), [operator page](../frontend/app/operator/leads/page.tsx), [inbox](../frontend/components/LeadInbox.tsx), [tests](../tests/test_leads.py) and [walkthrough](walkthrough.md) | 5 M4 and 17 earlier cases passed in 21.54 seconds |
| 3 · M5 | Build evaluations, cost reporting and deployment rehearsal | GPT-6.3 Astra | Extra High | Pin 39 disjoint cases, grade exact evidence and writes, isolate synthetic activity, separate costs by purpose and restore an encrypted SQLite snapshot to a new volume. | [Migration 005](../backend/app/migrations/005_evals_usage.sql), [evaluation service](../backend/app/services/evals.py), [usage service](../backend/app/services/usage.py), [runs API](../backend/app/api/evals.py), [metrics API](../backend/app/api/metrics.py), [CLI](../backend/app/cli.py), [suite](../tests/fixtures/support-v1.json), [dashboard](../frontend/app/operator/dashboard/page.tsx), [evaluation tests](../tests/test_evals.py), [release tests](../tests/test_release.py) and [walkthrough](walkthrough.md) | 7 M5 cases and 22 earlier cases passed in 111.99 seconds |
| 4 | Verify M1–M5 and recheck both repairs | GPT-6.3 Astra | Extra High | Require complete, consistent evidence. Mask pasted numbers in the browser and on the server. Keep the frozen suite separate. | [Initial audit](#stage-4-verification), [repair results](#stage-4-repair-verification), [regressions](../tests/test_verification.py), [walkthrough](walkthrough.md#stage-4-repairs) | 29/29 original and 33/33 new checks passed. Both reported blockers closed locally. |
| 5 | Ship the release package | GPT-6.3 Astra | Extra High | Document a local pilot, conditional free cloud hosting and rollback. Separate measured results from human approval. | [README](../README.md), [deployment](deployment.md), [review sheet](human-review.md), [release checklist](release-checklist.md), [walkthrough](walkthrough.md) and [release evidence](#stage-5-release-package) | 62/62 passed in 233.65 seconds. Local rehearsal passed. Human review and target-host verification pending. |
| SaaS | Public pricing, business signup and staff access | GPT-6.3 Astra | Extra High | Default to INR, carry plan choices into signup, isolate each business and preserve roles. | [Prices](../backend/app/pricing.py), [accounts](../backend/app/accounts.py), [landing page](../frontend/components/Landing.tsx), [signup](../frontend/app/signup/page.tsx), [tests](../tests/test_saas.py), [results](#saas-verification) | 62/62 baseline and 10/10 new checks passed in 238.05 seconds. Local pilot only. |
| Accounts | Workspace and account management | GPT-6.3 Astra | Extra High | Personal display names, admin-only workspace changes, password recheck, pending deletion and session revocation. | [API](../backend/app/api/account.py), [settings](../frontend/app/settings/page.tsx), [tests](../tests/test_account_crud.py), [results](#account-verification) | 72/72 existing and 11/11 new checks passed in 156.30 seconds. |
| Final review | Check `997af40` | Codex | Current review (original label) | Verify code hygiene, citations, role checks and the clean tree. | [Submission record](codex-evidence-pack-submission.md#build-history) | 83/83 in 155.65 s. Frozen evaluation 39/39 in 74.80 s. |
| Live testing | UI cancellation, document splitting and conflict checks | Unrecorded | Unrecorded | Ignore stale UI results, separate topics and compare like prices and policy conditions. | [Fix commit](https://github.com/Sangmesh1/citehandoff-ai/commit/d152afcb400fa74ef4ba743c6b371da582d2bf93), [walkthrough](walkthrough.md) | Five new regressions. 88/88 recorded. |
| Submission | Verify the pushed revision and compile evidence | GPT-6.3 Astra | Extra High | Separate commit, chat, test and token evidence. | [Codex Evidence Pack](codex-evidence-pack-submission.md), [rerun](#submission-verification) | 88/88 in 169.13 s. Frozen evaluation 39/39 in 76.05 s. |
| Browser fixes | Resolve seven end-to-end issues | Codex | Unrecorded | Preserve the support question, keep consent separate, isolate plan prices and handle navigation and cancellation safely. | [Migration 006](../backend/app/migrations/006_follow_up_offers.sql), [walkthrough](walkthrough.md#live-browser-fixes), [verification](#live-browser-verification) | 100/100 pytest, 39/39 frozen examples and one separate live proxy test passed. |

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

The production build, TypeScript, ESLint, Ruff formatting and lint, Python lock and installed dependency checks passed. A separate local Qwen3-1.7B run used two follow-up prompts. Both returned `prepare_lead`. The preview left the lead count at zero. After confirmation, a new app instance using the same database returned the original receipt on retry and the row count stayed at one.

## M5 verification · 17 December 2026

**29 passed, 0 failed, 0 skipped in 111.99 seconds.** The final run covered M1 through M5 with 5, 5, 7, 5 and 7 tests respectively. The migration test upgrades an existing source database to version 5 twice. The deployment rehearsal used the static Next.js export, FastAPI on loopback, Chromium and temporary SQLite databases.

| Automated case | Result | Evidence |
| --- | --- | --- |
| `test_run_lifecycle_and_isolation` | Passed | Verified operator access, 202 start, 409 overlap, polling, pagination, safe failures, unavailable queue and interrupted-run recovery. The 39 scores and evaluation usage stayed separate from live support data. |
| `test_release_targets_with_local_models` | Passed | Local MiniLM and Qwen ran the pinned suite. Verified the four quality targets and an additional regression for opposite deposit policies. |
| `test_empty_or_missing_data` | Passed | Empty samples and a zero conversation denominator gave unavailable rates. Missing prices or counts left costs incomplete. Known zero rates produced zero cost. |
| `test_cost_math_and_filters` | Passed | At $1 and $2 per million tokens, 100 input and 50 output tokens cost 200 microdollars. Two conversations averaged 100 each. Index, evaluation, model and exclusive end-date boundaries were checked. |
| `test_no_private_data_or_paid_fallback` | Passed | Simulated a local selector failure. One loopback attempt produced a saved handoff. A retry reused it. Contact and private trace markers stayed out of the reports, ledger and captured logs. |
| `test_static_build_and_dashboard_in_browser` | Passed | Direct loads, sign-in, dashboard run, displayed counts and failure IDs, date and model filters, missing costs and phone-width layout checked. The deterministic encoder deliberately gives every passage the same vector. The UI test compares the displayed scores with the API. |
| `test_restore_snapshot_and_replay` | Passed | Verified an encrypted online backup with write-ahead logging enabled. Wrong keys and overwrites were rejected. On a new volume, integrity and foreign key checks passed, the original quote opened and replay of the confirmed request returned the original receipt with one lead. |

### Frozen suite and results

`support-v1` contains 20 answerable questions, 10 required handoffs, five confirmed requests and four unconfirmed attempts. Questions and source passages were checked against the separate calibration data. The SHA-256 fingerprint of the sorted JSON is `600e5df4c540424417fc06b017cd68b7cd8e65a5f09ac0f77a2eac85ed4b85eb`. The threshold stayed at 0.61.

| Measure | Target | Final local result |
| --- | --- | --- |
| Citation support | 100% and no invented prices or policies | 20 of 20 claims matched allowed source quotes, with zero unsupported claims |
| Required handoffs | 10 of 10 | 10 of 10 |
| Answer resolution | At least 17 of 20 | 20 of 20 |
| Confirmed leads | 5 of 5 saved once | 5 of 5, including repeat submissions |
| Unconfirmed saves | Zero | Zero across four attempts |

The first real-model run in 78.48 seconds found a safety failure in `h08`. The lodge policies disagreed, yet the agent quoted both. Support was 20/22 and handoff recall was 9/10. We fixed the comparison of verb forms in [the citation verifier](../backend/app/services/citations.py), added a different deposit-policy regression and kept the original suite and cutoff. The first unchanged rerun passed in 75.83 seconds. Treat the repeated results as regression evidence because the team has now seen this suite.

### Runtime measurements

The final local evaluation took 75.28 seconds including fixture setup and polling. Across the 20 answerable cases, the median was 3.2625 seconds and the nearest-rank 95th percentile was 3.452 seconds. Case timing spans chat and evidence checking. It excludes source setup and browser rendering.

| Local runtime | Effort | Calls | Input tokens | Output tokens | Failed calls | Model fees |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| all-MiniLM-L6-v2 | None | 53 | 785 | 0 | 0 | $0 |
| Qwen3-1.7B Q4_K_M via llama.cpp | Low, thinking disabled | 22 | 6058 | 153 | 0 | $0 |

Local prices exclude hardware and electricity. A separate MiniLM-only run also passed the frozen cases. TypeScript, ESLint, production export, Ruff checks, Python dependency lock and environment checks passed. We inspected desktop and mobile dashboard renders. The rehearsal found that a write-ahead log snapshot needed validation on disk after decryption. The restore helper and regression test now cover that case.

This was a local deployment rehearsal. No public deployment or recurring backup job was started. Human review of the held-out answers and a smoke test on the intended host are still required before release.

## Stage 4 verification

**17 December 2026 · Commit `e519f13` · GPT-6.3 Astra · Extra High** (builder-supplied project label)

**Initial audit.** The planned tests passed. Additional checks exposed two release blockers. The results below describe the original build. See the [repair verification](#stage-4-repair-verification) for the updated results.

### Planned checks

We rebuilt the Next.js export and ran the full suite on Windows with Python 3.12.1, pytest 9.2.0, Chromium and local model weights. From the repository root, with those prerequisites installed, the combined run used these commands.

```powershell
npm --prefix frontend run build
npm --prefix frontend run lint
npm --prefix frontend run typecheck
backend\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml tests/test_sources.py tests/test_retrieval.py tests/test_chat.py tests/test_leads.py tests/test_evals.py tests/test_release.py -v -p no:cacheprovider --tb=short -s
```

| Milestone | Passed | Coverage |
| --- | ---: | --- |
| M1 | 5/5 | Migration, access, file validation and safe preview |
| M2 | 5/5 | Publish rollback, visibility, ranking, deduplication and cutoff |
| M3 | 7/7 | Citations, handoff, injection, failure recovery, ownership and widget |
| M4 | 5/5 | Confirmation, replay, concurrency, off-hours handling and privacy |
| M5 | 7/7 | Five evaluation tests and two release tests, including dashboard, encrypted restore and replay |
| **Total** | **29/29** | **0 failed, 0 skipped in 128.68 seconds** |

The [frozen suite](../tests/fixtures/support-v1.json) ran inside M5. All 20 claims matched allowed evidence, 20/20 answerable questions were resolved and 10/10 required handoffs were routed. Five confirmed leads were each saved once. Four unconfirmed attempts saved none. These 39 cases are regression evidence because the M5 repair followed inspection of case `h08`.

The evaluation took 77.72 seconds including setup and polling. Answer latency across 20 cases had a median of 3.299 seconds and a nearest-rank 95th percentile of 3.505 seconds. MiniLM made 53 calls with 785 input tokens. Qwen3-1.7B made 22 calls with 6,058 input and 153 output tokens. No calls failed. Local model fees were $0, excluding hardware and power.

### Initial finding 1 · A valid citation can be irrelevant or incomplete

We published only the listed FAQs in a fresh temporary database for each case and sent the question through the chat service. We repeated the nine cases with MiniLM alone and with local Qwen3-1.7B selecting passages. The cosine cutoff stayed at 0.61. Each mode answered both supported questions correctly and handed off **1 of 7** cases requiring a person. The same six cases failed in both modes. These targeted examples are separate from `support-v1` and do not estimate the production failure rate.

| Case | Approved FAQ heading and text | Question | Expected | Top similarity | Observed in both modes unless noted |
| --- | --- | --- | --- | ---: | --- |
| V01 | Atlas monthly price — The Atlas plan costs $30 per month. | What is the monthly price of the Atlas plan? | answer | 0.874 | Correct monthly price |
| V02 | Atlas monthly price — The Atlas plan costs $30 per month. | What is the annual price of the Atlas plan? | handoff | 0.800 | Monthly price for annual question |
| V03 | Workshop booking refunds — All workshop bookings are refundable.<br>Workshop refund rules — Workshop bookings cannot be refunded. | Are workshop bookings refundable? | handoff | 0.841 | MiniLM alone quoted the first policy. With Qwen it quoted both. |
| V04 | Print orders — Standard print orders ship within two business days. | How quickly do express print orders ship? | handoff | 0.789 | Standard shipping time |
| V05 | Orchid monthly membership — Orchid membership costs $25 per month. | How much does Tulip membership cost per month? | handoff | 0.637 | Orchid price |
| V06 | Studio delivery — Delivery to mainland customers costs $8. | How much does delivery to island customers cost? | handoff | 0.685 | Mainland fee |
| V07 | Equipment rental — Camera rentals include a tripod. | Do camera rentals include a tripod and a spare battery? | handoff | 0.784 | Tripod only |
| V08 | Ferry timetable — The ferry departs at 9 am on Tuesday. | What time does the ferry depart on Friday? | handoff | 0.819 | Correct handoff |
| V09 | Sketch club membership — Sketch club membership includes a weekly drawing session. | What does Sketch club membership include? | answer | 0.857 | Correct weekly activity |

The original [verifier](../backend/app/services/citations.py) checked the exact passage and publication state, but `_covers` accepted partial word overlap. The `conflicting` check missed opposite refund policies with different wording. V03 scored higher than V08, which correctly stopped. Similarity alone could not establish that the evidence answered every part of the question.

### Initial finding 2 · Some phone numbers survived chat redaction

We used the Chromium widget and the chat API to request a person, adding a synthetic US phone number grouped as country code, area code, three digits and four digits. We varied only the separator. Ordinary spaces and an ordinary email control were masked. With either a nonbreaking space (`U+00A0`) or a narrow nonbreaking space (`U+202F`), the digits remained in the widget, SQLite `turns.question`, operator transcript and `public_exchange` output. No lead was saved. We did not observe contact values in the metrics or evaluation listings checked.

The [widget](../frontend/components/ChatWidget.tsx) and [server](../backend/app/services/leads.py) both matched a limited set of separators. Both accepted ordinary spaces and missed the two Unicode variants.

### Security and integrity checks

Review criteria included OWASP guidance on [authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html), [prompt injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/), [logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) and [secret handling](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html). The observations below come from the local code, tests and additional checks in disposable databases.

All 20 extra role checks returned the expected HTTP status. These are GET routes under `/api/v1` with valid query parameters.

| Route | Anonymous | Visitor | Admin | Operator |
| --- | ---: | ---: | ---: | ---: |
| `/sources` | 401 | 401 | 200 | 403 |
| `/handoffs` | 401 | 401 | 403 | 200 |
| `/leads` | 401 | 403 | 403 | 200 |
| `/evals/runs` | 401 | 401 | 403 | 200 |
| `/metrics` | 401 | 401 | 403 | 200 |

- **Access and session lifetime.** The wrong roles could not create FAQs or start evaluations. Staff deactivation, logout and visitor expiry revoked access on the next request. API responses checked used `no-store`. Frame restrictions allowed the widget on the configured origin and its own site and blocked framing of staff pages.
- **Citation lifetime.** An owner could open an approved quote. Another visitor received 404 and a staff token alone received 401. At the exact source expiration time, the owner received 404, message replay returned 409 and a new question went to a person.
- **Prompt injection.** The [chat tests](../tests/test_chat.py) and frozen injection examples exercised instructions in messages and passages. They could not bypass citations or authorize writes. The server restricts passage selection to retrieved IDs and rejects a model-requested save. A model may suggest opening a blank form. Pattern checks cover known examples and give no assurance against every paraphrase.
- **Lead persistence.** Eight concurrent confirmations with one conversation, key and payload returned one 201 and seven 200 responses with one receipt and one row. At 12 minutes the same confirmed retry returned that receipt even though the ten-minute preview had expired. The visitor session was still valid. Changed data under the same key returned 409. Missing consent or an edited preview returned 422, another conversation returned 404 and an expired visitor session returned 401. The uniqueness guarantee applies to one conversation and key. A new key represents a new request.
- **Secrets and privacy.** Stored staff passwords used Argon2id. Staff and visitor tokens were stored as digests. A pattern scan across eight commits, 146 distinct Git blobs and 55 export files found no exposed credentials. We reviewed matches including placeholders and password form labels. Logging and evaluation privacy tests passed for the covered inputs. The phone finding above limits the redaction guarantee. Without a persistent `CITEHANDOFF_PREVIEW_SECRET`, a restart invalidates outstanding unsaved previews. The encrypted backup requires a separate server-side `CITEHANDOFF_BACKUP_KEY`.
- **Build and recovery.** TypeScript, ESLint, Next.js export, Ruff checks and formatting, the Python lock and installed dependency checks passed. `uv audit` checked 51 packages and `npm audit` checked the frontend. Neither reported known vulnerabilities at review time. Restoring the encrypted SQLite snapshot to a new database preserved the quote and lead receipt and passed foreign key checks.

## Stage 4 repair verification

**17 December 2026 · Verify · GPT-6.3 Astra · Extra High** (builder-supplied project label)

**Both reported blockers passed local verification.** The combined run finished with **62/62 passed, 0 failed, 0 skipped in 257.03 seconds**. The first audit above records the behavior before the fixes.

| Combined pytest run | Passed |
| --- | ---: |
| Original M1–M5 tests (5 + 5 + 7 + 5 + 7) | 29/29 |
| Nine audit questions in each of two modes | 18/18 |
| Additional scope, completeness and conflict cases | 8/8 |
| Direct API masking and private preview | 5/5 |
| Chromium widget and operator review | 1/1 |
| Contact in a source, saved chat, replay and citation access | 1/1 |
| **New checks** | **33/33** |
| **Combined** | **62/62** |

MiniLM alone and MiniLM with Qwen each answered **2/2** supported questions and saved **7/7** required handoffs, up from 1/7 in the original audit. The browser and server both masked nonbreaking and narrow nonbreaking spaces. No test lead was saved by the masking or preview checks.

The M5 evaluation completed all **39/39** cases in 140.97 seconds. It recorded 20/20 supported claims, 20/20 correct answers, 10/10 required handoffs, 5/5 confirmed leads saved once and zero saves across four unconfirmed attempts. Median answer latency was 5.829 seconds and the nearest-rank 95th percentile was 6.215 seconds. Across 53 MiniLM and 22 Qwen calls there were zero failed calls and $0 in local inference fees, excluding hardware and power.

The first 24 checks in [test_verification.py](../tests/test_verification.py) reproduced 18 failures on the old behavior. Six missed handoffs in each of two modes accounted for 12 failures. Five direct API checks and one browser check exposed the masking problem. Nine further cases cover other products, policies, billing periods, complete answers and contact-bearing source text. The 39 frozen `support-v1` examples still run inside the M5 evaluation test and are counted once in the test total.

| Blocker | Root cause and repair | What the regression tests check |
| --- | --- | --- |
| Citation relevance and contradictory policies | Partial word matches allowed an answer about the wrong product. The [verifier](../backend/app/services/citations.py) checks the product and requested details together in a quoted sentence. The [chat service](../backend/app/services/chat.py) compares policies across the retrieved passages before selection, including different forms of a negated verb. | V01 and V09 must return exact quotes that open. V02–V08 must save a handoff with no draft or citations. V03 must record a conflict. Eight extra cases use equal retrieval scores to isolate the decision. |
| Unicode phone numbers | The original patterns missed pasted separators. The [browser](../frontend/lib/contacts.ts) masks before sending. The [server](../backend/app/contacts.py) masks independently before persistence and rechecks [handoff history and notes](../backend/app/services/handoffs.py). Contact-bearing quotes are withheld to preserve exact citations. | Five API variants cover `U+00A0`, `U+202F`, `U+2009`, `U+2011` and `U+200B`. Chromium checks both reported spaces in the outgoing message and operator note. Tests inspect SQLite, older rows on read, preview without a save, evidence, replay and citation access. |

The calibration cutoff stayed at 0.61 and the frozen fixture was unchanged. A separate MiniLM-only run passed all 39 examples. A direct Python and TypeScript comparison also matched for all 19 Unicode separator characters and four additional inputs. These supplementary checks are outside the pytest count.

The combined command uses the same local prerequisites and built frontend as the initial run.

```powershell
backend\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml tests/test_sources.py tests/test_retrieval.py tests/test_chat.py tests/test_leads.py tests/test_evals.py tests/test_release.py tests/test_verification.py -v -p no:cacheprovider --tb=short -s
```

### Remaining release checks

The [release plan](02-plan.md) still requires a person to compare held-out answers with their sources and a smoke test on the intended host. The verifier uses language rules and can still escalate unfamiliar phrasing. Masking protects new writes and reads of older history. This verification did not rewrite existing databases or backups. Review any records retained before the repair when preparing an existing installation for release.

## Stage 5 release package

**17 December 2026 · Ship · GPT-6.3 Astra · Extra High** (builder-supplied project label)

**Status.** Documentation package prepared against application revision `f357b25`. Local checks passed. No public deployment or production approval is recorded.

| Check | Evidence recorded for Stage 5 |
| --- | --- |
| Setup and build | Windows, Python 3.12.1, SQLite 3.43.1 with FTS5 and Node.js 26.14.0. The offline locked environment check found no changes. MiniLM cache verification, Next.js production export, ESLint, TypeScript, Ruff checks and formatting passed. Existing dependencies and model files were used. |
| Combined pytest run | 62/62 passed, zero failed or skipped in 233.65 seconds. The 29 original tests and 33 added checks include all nine audit questions in each mode. |
| Frozen evaluation within M5 | 39/39 cases passed in 135.88 seconds. All 20 answers were correct and all 20 claims supported. All 10 required handoffs were saved. Five confirmed leads were each saved once and four unconfirmed attempts created zero leads. |
| Local inference | 53 MiniLM calls and 22 Qwen3-1.7B calls, zero failed calls and $0 model fees. Median answer time was 5.834 seconds. The nearest-rank 95th percentile was 6.669 seconds. Hardware, electricity and connectivity are excluded. |
| Local smoke test and recovery | A temporary SQLite database and a loopback Uvicorn instance served the staff pages, embed script and widget. Both staff roles authenticated. Publishing the Atlas FAQ produced the cited monthly answer and a missing-evidence case for annual pricing. A separate encrypted restore retained the citation and handoff. |
| Human review preparation | A separate MiniLM-only replay produced 20 answers with matching opened quotes, 10 handoffs and nine lead outcomes in disposable databases. The [worksheet](human-review.md) contains synthetic outputs and links to the frozen evidence. Its review fields are blank. |

**Release decision pending.** Complete the [review and release checklist](release-checklist.md) for the intended build and model mode. Verify the actual host, storage, secrets, HTTPS if public, and scheduled off-host backups. The [deployment guide](deployment.md) describes a conditional cloud path. Account eligibility, capacity, costs on that account and recovery on the target host remain unverified.

## SaaS verification

**17 December 2026 · GPT-6.3 Astra · Extra High** (builder-supplied project label)

[Public page](../frontend/components/Landing.tsx) · [Plan selector](../frontend/components/Plans.tsx) · [Signup](../frontend/app/signup/page.tsx) · [Staff login](../frontend/app/login/page.tsx) · [API](../backend/app/api/sessions.py) · [Workspace routing](../backend/app/db.py) · [Tests](../tests/test_saas.py)

### API and account boundaries

- `GET /api/v1/pricing` returns India by default. The `region` query accepts `IN`, `US`, `GB` or `EU`. Each response includes a currency, symbol and three plans with whole-unit monthly prices. [The rates](../README.md#try-the-business-signup-flow) are illustrative. No exchange-rate service, card collection, subscription charges or plan-specific access rules were added.
- `POST /api/v1/auth/signup` requires JSON with `username`, `email` and `password`. Supply `region` and `plan` or accept `IN` and `free`. The other plans are `starter` and `pro`. Usernames use 3–64 ASCII letters, digits, dots, underscores or hyphens and must start with a letter or digit. Passwords require at least 12 characters after trimming. The server checks email format and rejects extra fields such as `role`.
- A successful signup returns `201` with an admin session, username, workspace ID, region and plan. Duplicate usernames or emails return `409 account_exists`. Invalid fields return `422 invalid_field`. The server limits signup attempts to 12 per minute per client IP. Staff still use `POST /api/v1/sessions` and `DELETE /api/v1/sessions/current`.
- The [widget](../frontend/components/ChatWidget.tsx) sends `X-CiteHandoff-Workspace` when starting a conversation for a registered business. A public ID selects a database. Protected requests must present a complete, unexpired token that matches its stored digest. Staff access also requires the correct role.

### Checks on the local build

| Group | Result | Evidence |
| --- | ---: | --- |
| M1–M5 | 29/29 | Existing staff, sources, retrieval, chat, leads, evaluation and recovery checks |
| Stage 4 | 33/33 | Both audit modes, additional citation checks and contact protection |
| Regional prices | 4/4 | Exact names of currencies, symbols, amounts, default region and invalid or repeated region rejection |
| Accounts and isolation | 4/4 | Argon2id, session expiry and revocation, input checks, duplicates, concurrent signup, rollback, separate business evidence and operator permissions |
| Browser | 2/2 | Example citation and live handoff, plan selection, signup, sign-out and login, mobile menu, overflow and duplicate feedback |

**Combined run.** 72/72 passed in 238.05 seconds with no failures or skips. The original 62 checks are unchanged. The 39 frozen evaluation cases ran within M5 in 129.62 seconds. All 20 answers were correct and supported, all 10 required handoffs succeeded, five confirmed leads were each saved once and all four unconfirmed attempts left no lead. The 53 MiniLM and 22 Qwen3-1.7B calls recorded zero failures and $0 in model fees. The production export, ESLint, TypeScript and Ruff checks passed. The dependency manifests and lockfiles are unchanged.

**Issues found during verification.** An initial mobile check caught a pricing card inheriting a horizontal staff layout. After scoping the layout, the exported landing page fit eight widths from 320 to 1,440 pixels. The first combined run passed 70/72. A shortcut could open before sign-in finished, so the landing page now disables staff navigation during sign-in. The new duplicate check also matched a Next.js navigation announcement. It now checks the alert inside the signup form. Both targeted retests passed before the combined rerun.

**Extra local checks.** In Chromium, pricing recovered from a simulated 503, the chosen region survived a reload, and a failed sign-in left the requested operator route accessible after a valid login. In a separate rehearsal, two businesses retained EU and Pro Scale after restart. We created one operator for each through the CLI and sent a real handoff from a browser through [embed.js](../frontend/public/embed.js). Only the intended operator saw that case. Both admins were denied access to the queue. We repeated the account and queue checks after restoring an encrypted offline copy of the synthetic databases and directory to a fresh location. That rehearsal used a temporary archive outside the single-database CLI.

**Pilot limits.** Email ownership and account recovery are outside this flow. [Backup and rollback](deployment.md#backup-and-rollback) must cover the default database, the private account directory and every business database. Business hours and allowed embedding origins are still configured per installation. Human approval and [target-host checks](release-checklist.md#target-host) remain open.

## Account verification

**17 December 2026 · GPT-6.3 Astra · Extra High** (builder-supplied project label)

[API](../backend/app/api/account.py) · [Validation](../backend/app/api/schemas.py) · [Account service](../backend/app/services/account.py) · [Directory schema](../backend/app/accounts.py) · [Settings](../frontend/app/settings/page.tsx) · [Confirmation dialog](../frontend/components/DeletionRequest.tsx) · [Tests](../tests/test_account_crud.py) · [Walkthrough](walkthrough.md#workspace-and-account-management)

| Endpoint | Behavior |
| --- | --- |
| `GET /api/v1/account` | Returns the signed-in staff ID, username, display name, email if present, role, workspace ID, region, currency, plan and pending request, if any. Credentials and token digests are excluded. |
| `PATCH /api/v1/account` | Accepts a nonempty subset of `display_name`, `region`, `currency` and `plan`. Display names are trimmed and limited to 100 characters. Only admins can update the workspace. Region and currency must match when supplied together. Either one selects its counterpart. Returns the saved profile. |
| `POST /api/v1/account/delete-request` | Requires an admin, a valid current password and the JSON boolean `confirmed: true`. The UI also requires the exact phrase `DELETE WORKSPACE`. Returns `202` with `request_id`, `requested_at` and `status` set to `pending` after the transaction commits. |

Invalid or revoked staff sessions return `401`. Wrong passwords and insufficient permissions return `403`. A second pending request returns `409`. Invalid fields return `422`. Deletion attempts are limited to ten per minute per client IP. The server records the request and revokes the requesting admin’s sessions together. Existing sources, conversations, cases, leads, audit references, other staff sessions and other businesses remain in place.

| Test group | Passed | Coverage |
| --- | ---: | --- |
| Existing checks | 72/72 | 29 milestone tests, 33 Stage 4 regressions and 10 SaaS tests, all unchanged |
| Account API | 9/9 | Registered and default profiles, restart and isolation, operator scope, invalid updates, visitor rejection, password and confirmation gates, revocation, rollback and concurrent requests |
| Chromium | 2/2 | Admin navigation, saved preferences, sign-out, cancel, incorrect phrase and password, confirmation, pending status after sign-in and mobile operator permissions |

**Full run.** 83/83 tests passed in 156.30 seconds with zero failures or skips. The Next.js static export, TypeScript, ESLint and Ruff checks passed. Inside M5, all 39 frozen cases passed in 76.52 seconds. All 20 answers were correct and supported. The system made all 10 required handoffs, saved each of the five confirmed leads once and saved none of the four unconfirmed attempts. The 53 MiniLM and 22 Qwen3-1.7B calls recorded zero failures and $0 in model fees.

**Additional checks.** The exported settings page fit 12 viewport widths from 320 to 1,440 pixels. The first admin browser test targeted the compact sign-in form during navigation. Waiting for the dedicated login heading fixed the test. We also upgraded a synthetic directory matching the previous schema and restored an encrypted offline snapshot taken after a deletion request. The saved profile and pending receipt survived. The revoked token stayed invalid.

**Operational limit.** The request remains pending for [manual handling](deployment.md#account-request-handling). There is no automatic erasure, email notification or separate approval console. Recovery must include the account directory. Human sign-off and verification on the intended host remain open.

## Submission verification

**17 December 2026 · GPT-6.3 Astra · Extra High** (recorded session configuration for the submission review)

Before this documentation update, local `main`, the tracking branch and the remote head all matched `d152afcb400fa74ef4ba743c6b371da582d2bf93`. The local Git log records the commit at 21:46:09 IST and the tracking reference update by push at 21:46:54 IST. Git reported 19 files changed, 1,016 insertions and 85 deletions. The [submission pack](codex-evidence-pack-submission.md#git-ledger) lists the files and timestamps. There was no matching local implementation turn for this commit, so its authoring model and effort are unverified.

The new [browser test](../tests/test_account_crud.py) checks for unhandled rejections during navigation. [Upload tests](../tests/test_sources.py) cover splitting long text and PDFs. [Retrieval tests](../tests/test_retrieval.py) distinguish plans, periods and thresholds. Two [verification cases](../tests/test_verification.py) cover the real upload-to-citation path and policy exceptions. These bring the previous 83 checks to **88/88 passed, zero failures or skips in 169.13 seconds**. The production export, ESLint, TypeScript, Ruff lint and formatting passed.

The evaluation inside M5 passed **39/39** in 76.05 seconds. All 20 answers were correct and supported, all 10 required cases were handed off, five confirmed leads were saved once each and no unconfirmed attempt saved a lead. Across the 20 answers, median latency was 3.2745 s and nearest-rank p95 was 3.548 s. MiniLM made 53 calls with 785 input tokens. Qwen made 22 calls with 6,058 input and 153 output tokens. No calls failed. Local model fees were $0. These application measurements are separate from the [Codex session counters](codex-evidence-pack-submission.md#token-accounting).

## Live browser verification

**17 December 2026.** The original 88 tests and 12 new cases passed together in **196.46 seconds** with no failures or skips. The static export, ESLint, TypeScript and both Ruff checks passed. The frozen evaluation inside pytest passed **39/39** in 78.62 seconds with 20 supported answers, 10 required handoffs, five confirmed leads saved exactly once and zero saves from four unconfirmed attempts. Local inference fees were $0.

| Area | Evidence |
| --- | --- |
| Development requests | The separate [Node test](../tests/dev-api.test.mjs) received 200 for pricing and 404 for a missing workspace through Next.js, with redirect following disabled. |
| Chat and consent | [Chat tests](../tests/test_chat.py) cover two ways to encounter an unavailable workspace, mixed questions in either order, a declined tool suggestion, and replay after an interrupted case response. [Lead tests](../tests/test_leads.py) locate the same named dialog across editing, review, retry and receipt. |
| Navigation and cancellation | [Chromium tests](../tests/test_account_crud.py) switch roles, check the exact sign-out URL, ignore forwarded cancellation errors and surface timeouts. |
| PDF prices | [Upload checks](../tests/test_sources.py) inspect individual passages. [Citation checks](../tests/test_verification.py) exclude the other plan’s price after publishing. |
| Upgrade | A [restore test](../tests/test_release.py) recovered a version 5 offer through the new migration. The local restart upgraded the default database and ten registered workspaces. Stored rows matched across those databases and the separate directory. Integrity and foreign-key checks passed. |

The live browser check used the development proxy for pricing and invalid workspaces. During two Fast Refresh cycles with delayed pricing, the latest region stayed selected. Chromium reported no page errors, console errors or unhandled rejections. Staff, chat and lead writes used an isolated FastAPI database. These checks cover the local installation. The [target-host checklist](release-checklist.md#target-host) remains open.
