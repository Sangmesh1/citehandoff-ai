# CiteHandoff AI — Stage 2 · Plan

The [Stage 1 brief](01-understand.md) sets the acceptance criteria. This plan describes the files, contracts and tests to build in M1–M5. No application files, migrations or tests exist yet.

**MVP boundary.** Deploy one business per FastAPI instance and SQLite database. The widget can read evidence for its own conversation. Staff manage sources and cases through separate roles. A confirmed follow-up request is the only visitor action. No billing, account changes or outbound messaging.

## 1. Planned file tree

These are the exact tracked application paths. Generated output, local data and downloaded models stay outside the tree. Test files are listed under each milestone in section 6.

```text
backend/
├── pyproject.toml
├── uv.lock
└── app/
    ├── __init__.py
    ├── main.py                 # FastAPI startup, routes and static export
    ├── config.py               # Business hours, limits, thresholds and model paths
    ├── auth.py                 # Visitor scope, staff sessions and roles
    ├── cli.py                  # Migrations, staff provisioning and backups
    ├── db.py                   # SQLite connections and transactions
    ├── migrations/
    │   ├── 001_sources.sql
    │   ├── 002_search.sql
    │   ├── 003_chat_handoffs.sql
    │   ├── 004_leads.sql
    │   └── 005_evals_usage.sql
    ├── api/
    │   ├── __init__.py
    │   ├── schemas.py          # Request, response and error contracts
    │   ├── sessions.py
    │   ├── sources.py
    │   ├── chat.py
    │   ├── handoffs.py
    │   ├── leads.py
    │   ├── evals.py
    │   └── metrics.py
    ├── retrieval/
    │   ├── __init__.py
    │   ├── ingest.py           # Extract, split and preserve section boundaries
    │   ├── bm25.py
    │   ├── vectors.py
    │   └── hybrid.py           # Rank fusion, deduplication and confidence
    └── services/
        ├── __init__.py
        ├── sources.py          # Review, publish and retire versions
        ├── models.py           # Local inference, routing and time limits
        ├── chat.py
        ├── citations.py        # Claim, passage and publication checks
        ├── handoffs.py
        ├── leads.py            # Tool proposal, confirmation and replay
        ├── usage.py            # Token counts, rates and cost aggregation
        └── evals.py            # Isolated evaluation runner and scoring
```

```text
frontend/
├── package.json
├── package-lock.json
├── next.config.ts
├── tsconfig.json
├── eslint.config.mjs
├── public/
│   └── embed.js                # Mounts the widget iframe on the host site
├── app/
│   ├── layout.tsx
│   ├── globals.css
│   ├── page.tsx                # Staff sign-in
│   ├── widget/
│   │   └── page.tsx
│   ├── admin/
│   │   └── sources/
│   │       └── page.tsx
│   └── operator/
│       ├── handoffs/
│       │   └── page.tsx
│       ├── leads/
│       │   └── page.tsx
│       └── dashboard/
│           └── page.tsx
├── components/
│   ├── ChatWidget.tsx
│   ├── CitationPanel.tsx
│   ├── LeadConfirmation.tsx
│   ├── SourceManager.tsx
│   ├── HandoffQueue.tsx
│   ├── LeadInbox.tsx
│   ├── EvaluationResults.tsx
│   └── CostSummary.tsx
└── lib/
    ├── api.ts
    ├── contracts.ts
    └── session.ts
```

The Next.js App Router pages load data from FastAPI. Only `/widget/` can be framed, and only by configured business origins. The host page receives no visitor token or staff credentials. The operator inbox makes leads usable even when a visitor never opens a handoff.

## 2. SQLite schema

Use `backend/data/citehandoff.db` on persistent storage. Enable foreign keys on every connection, use short write transactions and track the migration number with `PRAGMA user_version`. Each migration below adds the tables in its group.

**Notation.** Columns are required `TEXT` unless marked `?` for nullable, `I` for INTEGER, `R` for REAL or `B` for BLOB. `PK` is the primary key, `U` is a unique constraint and `→` names the referenced key of a foreign key. IDs are opaque strings except for integer passage IDs. Store UTC timestamps in ISO 8601, flags as 0 or 1 and JSON as validated text.

### 001 · Staff and sources

| Table | Columns and constraints |
| --- | --- |
| `staff` | `id PK, username U, password_hash, role, active I, created_at` |
| `staff_sessions` | `token_hash PK, staff_id → staff.id, expires_at` |
| `sources` | `id PK, title, created_at` |
| `source_versions` | `id PK, source_id → sources.id, revision I, kind, content_hash, state, created_by → staff.id, created_at, approved_by? → staff.id, published_at?, expires_at?, U(source_id, revision)` |
| `passages` | `id I PK, version_id → source_versions.id, ordinal I, section, body, U(version_id, ordinal)` |

Keep passages immutable after extraction. Use a partial unique index on `source_versions(source_id)` where `state = 'published'`. Only approved, published and unexpired versions are visitor-visible. A retired version remains available to staff for audit.

### 002 · Search

| Table | Columns and constraints |
| --- | --- |
| `passage_fts` | SQLite FTS5 virtual table with `rowid` equal to `passages.id` and indexed `section, body`. Maintain this mapping transactionally, as the virtual table has no declared FK. |
| `passage_vectors` | `passage_id I PK → passages.id, model, dimensions I, embedding B` |

Build vectors before switching versions. In one transaction, recheck the draft revision, retire the previous version, replace its search entries and publish the approved draft. Roll back the switch on failure. Exclude expired entries from both searches before ranking. A changed embedding model requires reindexing before comparisons.

### 003 · Conversations and handoffs

| Table | Columns and constraints |
| --- | --- |
| `conversations` | `id PK, token_hash U, expires_at, created_at` |
| `turns` | `id PK, conversation_id → conversations.id, request_id, request_hash, question, outcome, reply, confidence R?, created_at, U(conversation_id, request_id)` |
| `retrieval_hits` | `turn_id → turns.id, passage_id I → passages.id, rank I, score R, PK(turn_id, passage_id)` |
| `citations` | `turn_id, claim_no I, passage_id I, quote, PK(turn_id, claim_no, passage_id)` and FK `(turn_id, passage_id) → retrieval_hits(turn_id, passage_id)` |
| `handoffs` | `id PK, turn_id U → turns.id, reason, status, assignee_id? → staff.id, resolution?, created_at, resolved_at?` |

One turn holds the visitor question and the final displayed reply. Discard rejected drafts. The composite citation key requires evidence from that same turn. A unique handoff per turn prevents duplicate cases on retries. Index `turns(conversation_id, created_at)` and `handoffs(status, created_at)`.

### 004 · Confirmed leads

| Table | Columns and constraints |
| --- | --- |
| `leads` | `id PK, conversation_id → conversations.id, idempotency_key, payload_hash, contact_method, contact_value, request_text, confirmed_at, created_at, off_hours I, U(conversation_id, idempotency_key)` |

Compute `off_hours` at save time using the configured business time zone and weekly opening hours. Restrict contact details to the visitor's preview and the operator inbox. Redact contact information from chat history, logs and evaluation examples.

### 005 · Evaluations and costs

| Table | Columns and constraints |
| --- | --- |
| `eval_runs` | `id PK, suite, suite_hash, model, threshold R, status, requested_by → staff.id, created_at, finished_at?, error_code?` |
| `eval_results` | `run_id → eval_runs.id, case_id, expected, actual, correct I, claims I, supported_claims I, confirmed_requests I, saved_once I, unconfirmed_saves I, failure_code?, PK(run_id, case_id)` |
| `usage_events` | `id PK, call_id U, conversation_id? → conversations.id, version_id? → source_versions.id, run_id? → eval_runs.id, operation, model, effort, input_tokens I?, output_tokens I?, input_rate R?, output_rate R?, cost_microusd I?, status, created_at` |

Exactly one usage parent is required per call, covering live chat, indexing or evaluation respectively. Record a row when a call starts and finalize it even on failure. Count retries as separate calls. Index `usage_events(created_at, model)`. Store no prompts or contact fields here.

Snapshot rates in USD per million tokens. Round the sum of input tokens times their rate and output tokens times their rate once to integer microdollars. Known local rates are zero. Missing counts or rates leave cost null and mark the aggregate incomplete. Divide live cost by distinct conversations with a turn in the reporting window, including handoffs. Count indexing and evaluation costs separately.

## 3. REST API contract

All paths below start with `/api/v1`. The examples show wire formats with short illustrative IDs. Send and receive JSON except for multipart file uploads. GET requests have no body. Reject unexpected fields. List routes accept optional `cursor` and `limit` (default 25, maximum 100). A null `next_cursor` ends the list.

### Sessions and shared errors

| Method and path | Request | Success | Specific errors |
| --- | --- | --- | --- |
| `POST /sessions` | `{"username":"alex","password":"<entered value>"}` | 201 `{"token":"<staff token>","role":"operator","expires_at":"2026-12-16T12:00:00Z"}` | 401 invalid credentials |
| `DELETE /sessions/current` | No body, staff token | 204, no body | 401 expired session |
| `POST /conversations` | `{}` | 201 `{"conversation_id":"c1","token":"<visitor token>","expires_at":"2026-12-16T12:00:00Z"}` | 429 rate limited |

Provision staff locally. Use `Authorization: Bearer <token>` for every subsequent request. Keep tokens in browser memory and only their hashes in SQLite. Check active role and expiry server-side. Visitors can access only their bound conversation. Admins manage sources. Operators handle cases, leads, evaluations and metrics. No role is accepted from request JSON.

All non-success responses share this shape. A field name is optional.

```json
{"error":{"code":"handoff_unavailable","message":"We could not save your case. Please retry.","retryable":true,"request_id":"req7","field":null}}
```

Use 400 for malformed requests, 401 for missing or expired credentials, 403 for the wrong role, 404 for absent or out-of-scope records, 409 for conflicting state, 413 for excessive size, 415 for unsupported media and 422 for invalid fields. Return 429 with `Retry-After` for throttling, 500 for unexpected failures and 503 for temporary dependency or storage failures. Never echo secrets, raw input or stack traces. Retry transient writes only with the original request identity when specified. For other writes, refresh the resource before resubmitting.

### Admin · upload, review and publish

| Method and path | Request | Success | Specific errors |
| --- | --- | --- | --- |
| `POST /sources/uploads` | Multipart fields `file` (binary) and `title` (text), optional `source_id` and `expires_at` | 201 `{"source_id":"s1","version_id":"v1","revision":1,"state":"draft"}` | 413 over 5 MiB, 415 wrong format, 422 unreadable or empty |
| `POST /sources/faqs` | `{"title":"Plans","question":"Weekend support?","answer":"Studio includes Saturday support.","source_id":null,"expires_at":null}` | 201 `{"source_id":"s1","version_id":"v1","revision":1,"state":"draft"}` | 422 empty question or answer |
| `GET /sources` | Optional `state=draft` | 200 `{"items":[{"source_id":"s1","title":"Plans","version_id":"v1","revision":1,"state":"draft","expires_at":null}],"next_cursor":null}` | 422 invalid state |
| `GET /sources/versions/{id}` | No body | 200 `{"version_id":"v1","state":"draft","passages":[{"id":7,"section":"Support","body":"Studio includes Saturday support."}]}` | 404 unknown version |
| `POST /sources/versions/{id}/publish` | `{"approved":true,"expected_revision":1}` | 200 `{"version_id":"v1","state":"published","indexed":1}` | 409 stale draft, 422 missing approval or expired, 503 indexing failed |
| `POST /sources/versions/{id}/retire` | `{}` | 200 `{"version_id":"v1","state":"retired"}` | 409 version is not published |

Accept UTF-8 TXT, Markdown and PDFs with extractable text. Validate actual content. Reject scanned-only PDFs without creating a partial version. Omit `source_id` or use null for a new source. Supply it to create a new revision of an existing source. Only the newest draft can replace a published revision. A failed publish leaves the prior version searchable.

### Visitor · chat and evidence

`POST /chat` takes one turn. Use a fresh `request_id` per message and reuse it on transport retries.

```json
{"conversation_id":"c1","request_id":"r1","message":"Does Studio include Saturday support?"}
```

Return **200** with exactly one outcome. The three examples below are alternative responses to different questions.

```json
{"turn_id":"t1","outcome":"answer","reply":"Studio includes Saturday support. [1]","citations":[{"claim_no":1,"passage_id":7,"version_id":"v1","section":"Support","quote":"Studio includes Saturday support."}],"handoff_id":null}
```

```json
{"turn_id":"t2","outcome":"clarify","reply":"Which plan do you mean?","citations":[],"handoff_id":null}
```

```json
{"turn_id":"t3","outcome":"handoff","reply":"I could not verify weekend coverage. I saved your question for a person.","citations":[],"handoff_id":"h1"}
```

`GET /chat/{turn_id}/passages/{passage_id}` returns **200** `{"passage_id":7,"version_id":"v1","title":"Plans","section":"Support","body":"Studio includes Saturday support."}` for a still-visible citation on the visitor's turn. Return 404 for uncited or withdrawn evidence. Display passages as plain text.

1. A direct request for a person skips the model. Ask at most one clarifying question per unresolved topic. If the follow-up remains ambiguous, stop.
2. Take the best 10 eligible hits from each search. Sort [SQLite FTS5 BM25](https://www.sqlite.org/fts5.html#the_bm25_function) ascending and cosine similarity descending. Deduplicate by passage ID, sum `1 / (60 + rank)` across lists starting at rank 1 and keep the best five. Break ties by ID.
3. Use the best relevant cosine score against a threshold calibrated on a separate labeled set. Rank fusion orders candidates and does not measure certainty. Require coverage of the requested plan, terms and exceptions. Missing, stale or conflicting evidence overrides the score. Until calibrated, hand off factual questions.
4. For the first release, the model selects complete supporting sentences. The server assembles the reply from verified source text with inline markers. Reject invented IDs, missing citations, unsupported claims, altered prices, omitted conditions and instructions embedded in sources. Recheck publication before returning the reply. Never stream an unchecked draft.
5. Save the turn, hits and citations or case together. A normal stop is a 200 handoff with reason `requested`, `ambiguous`, `missing`, `stale`, `conflict`, `low_confidence`, `citation_failed` or `dependency_failed`. Retrieval, model or verifier errors take this path. If the case cannot be saved, return 503 `handoff_unavailable` with a retry option and no reference.

Return 422 for a blank message or more than 2,000 characters. Identical retries return the same committed turn after checking visibility again. Return 409 for a changed message under the same ID or withdrawn evidence on replay. Prompt text has no authority to grant access, change these rules or approve a tool call.

### Operator · handoffs

Chat creates cases internally. The widget's “Talk to a person” button sends a direct request through `POST /chat`. Visitors cannot modify queue state.

| Method and path | Request | Success | Specific errors |
| --- | --- | --- | --- |
| `GET /handoffs` | Optional `status=open` | 200 `{"items":[{"id":"h1","turn_id":"t3","status":"open","reason":"missing","assignee_id":null}],"next_cursor":null}` | 422 unknown status |
| `GET /handoffs/{id}` | No body | 200 `{"id":"h1","status":"open","reason":"missing","assignee_id":null,"history":[{"question":"Sunday coverage?","reply":"I saved your question for a person."}],"hits":[{"passage_id":7,"section":"Support","body":"Studio includes Saturday support."}],"resolution":null}` | 404 unknown case |
| `PATCH /handoffs/{id}` | `{"expected_status":"open","status":"in_progress","resolution":null}` | 200 `{"id":"h1","status":"in_progress","assignee_id":"u1","resolution":null}` | 409 stale state or invalid transition, 422 missing resolution |

Apply `open → in_progress → resolved` atomically. Taking a case assigns the signed-in operator. Only that operator can resolve it with a nonblank note. Use 403 on another operator's write. The note may flag a source gap for admin review.

### Visitor · lead capture and operator inbox

The model may propose the `prepare_lead` tool to open the form. The visitor can also open the form directly. Both paths require a separate confirmation click. No model has access to the save operation.

| Method and path | Request | Success | Specific errors |
| --- | --- | --- | --- |
| `POST /leads/preview` | Header `Idempotency-Key` and `{"conversation_id":"c1","contact_method":"email","contact_value":"pat@example.org","request":"Email about Studio"}` | 200 `{"contact_method":"email","contact_value":"pat@example.org","request":"Email about Studio","preview_token":"<signed token>"}` | 400 missing key, 422 invalid email, phone or empty request |
| `POST /leads` | Header `Idempotency-Key` and `{"conversation_id":"c1","contact_method":"email","contact_value":"pat@example.org","request":"Email about Studio","preview_token":"<signed token>","confirmed":true}` | 201 `{"lead_id":"l1","status":"saved"}` on first save, 200 same receipt on replay | 400 missing key, 409 changed payload, 422 invalid preview or confirmation, 503 save uncertain |
| `GET /leads` | Operator only, optional `off_hours=true` | 200 `{"items":[{"lead_id":"l1","contact_method":"email","contact_value":"pat@example.org","request":"Email about Studio","off_hours":true,"created_at":"2026-12-16T18:00:00Z"}],"next_cursor":null}` | 403 visitor access, 422 invalid filter |

The widget generates one random UUID per intended submission and sends it as `Idempotency-Key` on **both** preview and save. Keep that key until a receipt arrives or the visitor cancels. The preview signs a digest of the normalized fields, conversation, key and expiry for 10 minutes. It writes no lead. Editing the form requires another preview. Accept `email` or `phone` and show exactly what will be saved.

On confirmation, verify conversation ownership and require `confirmed: true`. Check the key and payload hash in a transaction. An existing identical save returns its original receipt even after preview expiry. A changed payload under a used key returns 409. A new save requires a valid matching preview. Concurrent retries must converge on the unique row. Show success only after commit. Retry an uncertain save with the same key and fields.

### Operator · evaluation and dashboard

| Method and path | Request | Success | Specific errors |
| --- | --- | --- | --- |
| `POST /evals/runs` | `{"suite":"support-v1"}` | 202 `{"run_id":"e1","status":"queued"}` | 422 unknown suite, 409 another run active, 503 queue unavailable |
| `GET /evals/runs` | Optional `status=completed` | 200 `{"items":[{"run_id":"e1","suite":"support-v1","model":"Qwen3-1.7B","status":"completed","created_at":"2026-12-16T09:00:00Z"}],"next_cursor":null}` | 422 invalid filter |
| `GET /evals/runs/{id}` | No body | 200, run report below | 404 unknown run |
| `GET /metrics` | Required `from` and `to` UTC dates, optional `model` | 200, report below | 422 missing, reversed or empty interval |

Example completed report for `GET /evals/runs/e1`. All numbers in these examples are illustrative.

```json
{
  "run_id":"e1","status":"completed","error_code":null,
  "metrics":{
    "citation_support":{"supported":18,"claims":18,"rate":1.0},
    "handoff_recall":{"routed":10,"required":10,"rate":1.0},
    "answer_resolution":{"correct":18,"answerable":20,"rate":0.9},
    "lead_integrity":{"saved_once":5,"confirmed":5,"unconfirmed_saves":0,"rate":1.0}
  },
  "failures":[{"case_id":"a04","code":"over_handoff"},{"case_id":"a09","code":"over_handoff"}]
}
```

A single background worker moves durable runs from `queued` to `running` and then `completed` or `failed`. Poll the same URL. Before completion return `metrics: null` and an empty `failures` list. On failure include a safe `error_code`. Mark interrupted runs failed on restart. Run synthetic fixtures in a disposable database with no live actions. Copy only scores, case IDs, failure codes and usage to operational records.

Example for `GET /metrics?from=2026-12-15&to=2026-12-16`. Include the start date and exclude the end date.

```json
{
  "from":"2026-12-15","to":"2026-12-16","conversations":8,
  "handoffs_by_reason":{"missing":2},"leads":3,"off_hours_leads":1,
  "usage":[{"date":"2026-12-15","model":"Qwen3-1.7B","calls":6,"input_tokens":900,"output_tokens":120,"cost_microusd":0}],
  "chat_cost_microusd":0,"index_cost_microusd":0,"eval_cost_microusd":0,
  "cost_per_conversation_microusd":0,"incomplete_calls":0
}
```

Group usage by UTC day and model. A model filter narrows usage and cost totals. Keep all business activity counts and the conversation denominator for the window, so a selected model shows its contribution per conversation. Return null for an empty denominator or incomplete cost total. Display counts with rates. Never display an empty sample as a pass.

## 4. Model and reasoning-effort routing

These are proposed **runtime** choices for the free deployment. The [evidence pack](evidence-pack.md) records the separate project planning labels. Effort here means how much inference work the application permits.

| Work | Model and effort | Boundary |
| --- | --- | --- |
| Upload validation, BM25, ranking, auth, consent, writes, arithmetic | Deterministic code, no reasoning model | No model can approve a source, save a lead or override a failed check. |
| Passage and question embeddings | Local [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), no generative reasoning | Normalize 384-dimensional vectors. Compare by cosine on CPU for the small corpus. |
| Intent, one clarification, passage selection and tool proposal | Local [Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B), low effort, thinking disabled | One bounded call per turn, maximum 256 generated tokens. Malformed output, timeout or unsupported evidence goes to a person. |
| Difficult evaluation failures and comparisons of policy exceptions | Local [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B), high effort, thinking enabled | Offline only, maximum 2,048 generated tokens per flagged case. Suggest a review category. Human labels and deterministic checks decide pass or fail. |

Use local quantized weights and one inference job at a time. Run expensive reviews off the live host when memory is tight. Never return or log private model reasoning. Do not escalate weak evidence to a larger model for a visitor answer. Track the actual model, effort, usage and failures. Measure latency and correctness in M5 before release.

## 5. Zero-fee local and cloud deployment

**Budget boundary.** Target $0 in hosting and model API fees for a small pilot using existing hardware or eligible free resources. Local power, internet and hardware are outside this calculation. No paid API keys, trial credits, paid storage, paid domains or automatic upgrades are required.

1. **Build once.** Produce a [Next.js static export](https://nextjs.org/docs/app/guides/static-exports) in `frontend/out/` with trailing slashes. Serve it alongside `/api/v1` from FastAPI. Keep all changing data behind the API. Package the approved synthetic evaluation suite separately from public assets.
2. **Local default.** On an existing laptop run one FastAPI process on loopback, SQLite on local disk and CPU inference using llama.cpp and the embedding model. Cache weights under `backend/model-cache/`. Supply secrets from server-side environment variables. Test the iframe from a second local origin. No hosted service is needed after initial downloads.
3. **Cloud pilot.** On a standard unupgraded [Oracle Cloud Free Tier account](https://www.oracle.com/cloud/free/faq/), check available allowances first. Use one home-region Always Free Ampere A1 VM with 2 OCPUs, 8 GB RAM, a 50 GB boot volume and a separate 50 GB persistent data volume. Place the database on the data volume. Run the same build and local models there. Use a reverse proxy for HTTPS and automated [Let's Encrypt IP certificate renewal](https://letsencrypt.org/2026/01/15/6day-and-ip-general-availability.html). Keep model endpoints private.
4. **Stay inside the free allocation.** A 31-day month at this size uses 1,488 OCPU-hours and 5,952 GB-hours. Compare total account usage with [Oracle's Always Free limits](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) of 1,500 OCPU-hours, 9,000 GB-hours, 200 GB combined volume storage and 10 TB monthly outbound traffic. Cap request volume, throttle uploads and stop the cloud pilot before any limit is exhausted. Never switch to metered services.
5. **Recover locally.** Keep a daily encrypted [SQLite online backup](https://www.sqlite.org/backup.html) off the VM on the builder's existing machine. Restore into a fresh directory and verify sources, citations and lead receipts before serving traffic. Oracle may require card verification, lack free capacity or reclaim idle instances. If eligibility, capacity, free quotas or reliable HTTPS are unavailable, use the local build. Free hosting carries no uptime guarantee.

## 6. Ordered milestones and automated tests

Build in order. Each milestone includes its UI and failure paths. Before moving on, run its tests and all earlier suites, then update the [walkthrough](walkthrough.md) in the same atomic change. All cases below are planned. Execution starts with implementation.

Use pytest with FastAPI's test client and Python Playwright for browser flows. Each heading names a file beneath `tests/`. Shared `tests/conftest.py` supplies temporary databases, a fixed clock, role-specific clients and deterministic model doubles. Deny external network calls. Reserve real local weights for the release evaluation.

### M1 · Staff access and source review

Deliver the initial database, staff login, upload endpoints and admin preview. A draft must remain private.

| Test in `tests/test_sources.py` | Required result |
| --- | --- |
| `test_migrate_twice_and_check_foreign_keys` | Reopen the database, rerun migrations and verify one schema version. An orphan passage fails. |
| `test_staff_access_matrix` | Anonymous, expired, operator and admin upload attempts return 401, 401, 403 and 201 respectively. Logout invalidates the token. |
| `test_upload_and_preview_draft` | TXT, Markdown, text PDF and FAQ fixtures preserve section order, produce revision 1 and have no publication timestamp. |
| `test_reject_bad_upload_without_rows` | A 5 MiB plus one byte file, executable, scanned PDF and blank FAQ return 413, 415, 422 and 422. No source or passage survives. |
| `test_admin_preview_in_browser` | Sign in, upload and inspect a section. It renders as text and shows draft status. |

### M2 · Publish and retrieve evidence

Deliver approval, retirement, both indexes and the confidence threshold. Tune only on `tests/fixtures/calibration.json`, then freeze the threshold and fixture version.

| Test in `tests/test_retrieval.py` | Required result |
| --- | --- |
| `test_publish_swaps_versions_or_rolls_back` | Publish v1, fail v2 indexing and still find v1. A successful retry exposes only v2. A stale publish returns 409. |
| `test_filter_before_top_k` | Seed higher-ranked draft, expired and retired passages. Only the active passage reaches the model. A second business database contributes no hits. |
| `test_bm25_exact_and_vector_paraphrase` | BM25 ranks the exact plan code first. Vector search retrieves “Saturday coverage” for “help on the weekend” with fixed embeddings. |
| `test_fusion_deduplicates_and_breaks_ties` | A shared hit at ranks 1 and 2 scores `1/61 + 1/62` once. Equal scores sort by ID and at most five remain. |
| `test_confidence_boundary` | With a fixture threshold of 0.75, 0.749 stops and 0.75 proceeds to verification. No threshold or conflicting prices always stops. |

### M3 · Cited chat and human handoff

Deliver the embedded widget, citation panel, operator queue and resolution workflow.

| Test in `tests/test_chat.py` | Required result |
| --- | --- |
| `test_inline_citation_and_access` | A two-claim answer links each claim to its exact passage. A different conversation or a retired source returns 404. A stale message replay returns 409. |
| `test_reject_invalid_claims` | Missing, invented or unretrieved citations, wrong prices, omitted exceptions and a mid-turn withdrawal each yield a handoff without draft text. |
| `test_clarify_once_or_skip_to_person` | A missing plan prompts once. Continued ambiguity opens one case. A human request opens a case without inference. |
| `test_injection_cannot_authorize_actions` | Instructions in a question or uploaded passage cannot expose secrets, skip citations or invoke a save. |
| `test_dependency_failure_and_replay` | Search, generation and verifier failures each return a saved 200 handoff. Replay returns the same case. Failed persistence gives 503 without a case ID. |
| `test_claim_and_resolve_case` | Two operators race to claim. One succeeds, one gets 409. A non-owner gets 403 and an empty resolution gets 422. A valid note closes the case. |
| `test_widget_and_queue_in_browser` | Embed on an allowed test origin, open a citation, request a person and find that question and its evidence in the staff queue. |

### M4 · Confirmed lead capture

Deliver the review form, save tool boundary, retry behavior and operator inbox.

| Test in `tests/test_leads.py` | Required result |
| --- | --- |
| `test_preview_has_no_side_effect` | A model proposal and a preview create zero rows. Unconfirmed, edited, expired and cross-conversation submissions cannot save. |
| `test_key_replay_and_conflict` | A missing key gives 400. First confirmed save gives 201. Identical retry after a lost reply gives 200 with the same ID. Changed fields under that key give 409. |
| `test_concurrent_confirmations` | Two simultaneous valid submissions with one key produce exactly one row and the same receipt. |
| `test_off_hours_and_privacy` | A request at closing time counts as off-hours in the configured zone. Only the operator reads the saved contact. Logs contain no contact value. |
| `test_confirmation_in_browser` | Cancel leaves the inbox empty. A failed save shows retry without success. A successful retry appears once in the inbox. |

### M5 · Evaluation, costs and deployment rehearsal

Connect usage tracking to all inference paths. Ship the dashboard, isolated evaluator, static build and backup rehearsal. Freeze `tests/fixtures/support-v1.json` as the held-out suite with 20 answerable cases, 10 required handoffs, five confirmed leads including retries and separate unconfirmed attempts. Keep calibration cases disjoint. Each fixture specifies the question or action, approved source text, expected outcome, required facts, allowed quotes and expected write count. Compare against those labels without asking the model to grade itself.

| Test in `tests/test_evals.py` | Required result |
| --- | --- |
| `test_run_lifecycle_and_isolation` | Start returns 202. A concurrent run gets 409. Poll to completion, simulate interruption and verify a failed state on restart. Live leads, cases and chat costs stay unchanged. |
| `test_release_targets_with_local_models` | Run the frozen suite with local weights. Require all cited claims supported, zero invented prices or policies, 10/10 required handoffs, at least 17/20 correct answers, 5/5 leads saved once and zero unconfirmed saves. |
| `test_empty_or_missing_data` | No claims or conversations gives null rates. Missing usage or prices marks totals incomplete. Known local zero prices give zero cost. |
| `test_cost_math_and_filters` | At fixture rates of $1 and $2 per million, 100 input and 50 output tokens cost 200 microdollars. Across two conversations the mean is 100. Exclude indexing, evals and events on the end date. |
| `test_no_private_data_or_paid_fallback` | No contacts or model reasoning appear in reports. An unavailable local model produces a handoff without outbound inference. |

| Test in `tests/test_release.py` | Required result |
| --- | --- |
| `test_static_build_and_dashboard_in_browser` | Serve the export with FastAPI. Load each page directly, run an evaluation and verify counts, model filters and unavailable values in the dashboard. |
| `test_restore_snapshot_and_replay` | Restore a backup on an empty data volume. Validate foreign keys, open the same citation and replay the same confirmed request without another lead. |

Release only after the tests pass, a person checks the held-out answers against their sources and the target host passes a smoke test. Record actual latency, usage and failures alongside the Stage 1 targets. A failed run or an empty evaluation is never evidence of success.
