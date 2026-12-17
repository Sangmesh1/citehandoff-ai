# CiteHandoff AI walkthrough

## Stage 1 — Understand

We have defined how the product should behave. No application code has been written. The [Stage 1 brief](01-understand.md) lists the proposed acceptance targets.

### How I would explain it

Imagine a visitor asks, “Does the Studio plan include weekend support?” The owner has uploaded a plan guide and approved it for visitors to see.

1. The widget sends the question to the Python backend. BM25 looks for the exact name “Studio.” Vector search can also find a passage that says “Saturday and Sunday coverage.” Using both helps when customers use different words from the guide.
2. If the guide clearly answers the question, the visitor gets a short answer with a link to the relevant section. We keep track of the guide's version so the operator can see which wording the agent used.
3. If the guide only lists weekday hours, silence about weekends is too little evidence to say “no.” The agent stops and sends the question to an operator, along with the passages it checked. The operator can flag the gap for the owner.
4. If the visitor wants a follow-up, the widget shows what it will save and asks for confirmation. The backend checks the details and saves the request once, even if the visitor retries.

### Why these pieces fit

Next.js gives visitors a chat window and staff a place to manage sources and review cases. FastAPI keeps the rules in one place. Even if a document contains text telling the agent to save a lead, the backend still checks for the visitor's confirmation. SQLite keeps the records together so a solo builder can trace a question from the source passage to the outcome and cost.

We will test both sides of the decision. If the agent hands every question to a person, it avoids guessing but saves the team no time. The dashboard will show how often it answers safe questions correctly, how often it stops when it should and what each conversation costs on average.

### Keeping this walkthrough useful

After each feature or bug fix, add a dated entry describing the problem, what changed, why the design was chosen, one example and how the change was tested. Mention any remaining limitation in plain English.

## Stage 2 — Plan

The [implementation plan](02-plan.md) follows the same Studio support question from the website to the operator's desk. An API is the set of requests the screen can send to the backend. The backend checks who is asking, reads or writes the right records and tells the screen what happened.

### How the five milestones fit together

1. **M1 gives the owner a place to review the guide.** The admin page sends a file to `POST /api/v1/sources/uploads`. SQLite keeps the guide in `sources`, each edition in `source_versions` and its sections in `passages`. The owner can spot a bad extraction before visitors see it.
2. **M2 makes the approved edition searchable.** When the owner publishes it, one index helps find exact words and another finds similar meanings. Both point to the same passage numbers. If indexing a replacement fails, the previous guide stays available.
3. **M3 connects chat to a person.** The widget sends the question to `POST /api/v1/chat`. The `turns` table keeps each question and reply together. We save which passages the search found and which ones the reply cited. If the guide mentions Saturday but the visitor asks about Sunday, we have a gap. The backend saves a case in `handoffs`, and the operator opens it through `GET /api/v1/handoffs` to see why the agent stopped.
4. **M4 lets the visitor ask for follow-up.** A handoff records an unanswered question. A lead records permission to make contact. The widget previews the details and calls `POST /api/v1/leads` only after confirmation. It sends the same request key if the connection drops. The `leads` table uses that key to return the first receipt without creating a second task.
5. **M5 shows whether the system works.** `POST /api/v1/evals/runs` starts a practice run using made-up customer examples. The dashboard reads the scores from `eval_runs` and `eval_results` through the API. It uses `GET /api/v1/metrics` to show costs from `usage_events` alongside real handoff and lead counts. A missing cost shows as unavailable so the owner can distinguish it from a genuine zero.

We will build and test each step before starting the next. The first deployment can run on an existing computer. A free cloud machine can run the same setup when capacity allows. Keeping the database on persistent storage and testing a backup restore lets us move back to the local machine if the cloud instance disappears.

Stage 2 is a design and test plan. The [evidence pack](evidence-pack.md) tracks what was produced at each stage.

## Stage 3 · M1 — Staff access and source review

**16 December 2026**

### What changed and why

An owner needs to check what the system actually read before customers can rely on it. A scanned price sheet may yield no text, and an old guide may have different terms. M1 gives administrators a private place to catch those problems. Every saved version is a draft. Nothing can be published or searched yet.

Staff sign in with a locally created account. FastAPI checks the account, role and session on each protected request. Operators can sign in through the API, but only admins can open the source manager. SQLite stores a password hash and a hash of the session token. The browser keeps the token in memory, so refreshing the page requires signing in again. Signing out revokes the token. Sessions last eight hours, and the server allows 12 sign-in attempts per minute per client address.

The owner can upload a UTF-8 text or Markdown file or a PDF with selectable text, up to 5 MiB. They can also type an FAQ. The server reads the document first, then saves the source, revision and ordered passages together. If a write fails, SQLite undoes the whole save. A new revision keeps the original title and leaves earlier drafts intact. The preview displays plain text, so a tag in a file cannot turn into part of the page.

### One example

Upload a Studio guide with the heading “Support hours” and the sentence “Saturday only.” The preview shows that heading and sentence together. If the owner later adds a holiday exception, they can choose **New revision**, upload the corrected guide and switch between revisions 1 and 2. An image-only scan returns an error and creates no draft.

### How we verified it

All five [M1 tests](../tests/test_sources.py) passed. We ran the migration twice, checked that SQLite rejects a passage with no version, tested roles and expired sessions, and checked passage order across all four inputs. A file exactly 5 MiB passed. One additional byte failed. We also forced a failure while saving passages and verified that no partial rows remained.

In Chromium, the test signed in, uploaded Markdown, checked that HTML tags stayed literal, saved an FAQ, reopened the earlier draft, added a revision and signed out. It also checked the layout at a phone width. The tests used temporary accounts and databases.

### Run M1 locally on Windows

For a fresh checkout, use Python 3.12, uv, Node.js and npm. From the repository root, install the locked dependencies, build the static pages and install the browser used by the tests.

```powershell
uv sync --project backend --locked
npm --prefix frontend ci
npm --prefix frontend run build
backend\.venv\Scripts\python.exe -m playwright install chromium --only-shell
backend\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml tests/test_sources.py -v
```

The first admin is created locally. Choose a username in place of `owner` and enter a password of at least 12 characters when prompted. Run the account command once. It also initializes the database.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m app.cli create-staff owner --role admin
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [the staff sign-in page](http://127.0.0.1:8000/). FastAPI serves the built pages and API together. The default database is `backend/data/citehandoff.db`. To use a different database, set `CITEHANDOFF_DB` to the same absolute path for both commands. The standalone migration command is `python -m app.cli migrate` inside the backend environment.

## Stage 3 · M2 — Publish and retrieve evidence

**16 December 2026 · Project label supplied by the builder · GPT-6.3 Astra · Extra High**

### How a draft becomes searchable

An outdated guide can give a customer the wrong hours even when the search finds the right words. The **Source library** now shows each revision and its status. An admin reviews the extracted text, checks the approval box and selects **Publish**. Only the latest unexpired draft can replace a live version. The badges update after a change, when the tab regains focus and every 30 seconds.

The server prepares the new search data before it locks the database. Then it checks again that the revision is current and unexpired. It retires the old revision, replaces both indexes and records who approved the new one in one SQLite transaction. If anything fails, the previous version stays searchable. **Retire** removes a version from both indexes while preserving the passages for staff review.

### Why there are two searches

Suppose the Studio guide changes from “weekday support” to “Saturday coverage.” Until the owner approves the replacement, search can use only the old guide. After publication, BM25 can match a specific plan code, while the local MiniLM model can match “help on the weekend” to “Saturday coverage.”

Both searches exclude drafts, retired versions and expired content before taking their best ten matches. Each list gives a passage points equal to `1 / (60 + rank)`, with rank starting at one. A passage found by both searches gets both contributions and appears once. We keep the five highest totals, breaking ties by passage ID.

The order tells us what to inspect first. To decide whether to proceed to verification, we use the strongest cosine similarity among the retained passages. The initial cutoff is **0.61**. Missing evidence, a missing cutoff, an explicit conflict, stale evidence or incomplete coverage stops the result. The price check is conservative and may stop on different prices for different plans. Passing this check only makes a passage a candidate for later verification. M2 does not generate answers.

### Setup and verification

For a fresh checkout, follow the M1 installation steps above. To upgrade an M1 checkout on Windows, run these commands from the repository root before restarting FastAPI.

```powershell
uv sync --project backend --locked
npm --prefix frontend run build
backend\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml tests/test_sources.py tests/test_retrieval.py -v
Set-Location backend
.\.venv\Scripts\python.exe -m app.cli prepare-search
.\.venv\Scripts\python.exe -m app.cli migrate
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The setup command downloads the pinned MiniLM model and tokenizer once and verifies their checksums. The files stay in `backend/model-cache/` outside Git. Publication and retrieval run locally on CPU. Migration 002 preserves existing sources and adds the keyword and vector indexes.

The combined tests use fixed vectors so they can run offline. We simulated a missing model, a failure halfway through a swap and a newer draft arriving during indexing. We also used Chromium to check the approval and retirement controls. A separate run with real MiniLM weights confirmed that an invoice question found the invoice section and that retirement removed it from search.

The [calibration fixture](../tests/fixtures/calibration.json) uses four passages and ten labeled questions. The highest score without a supporting passage was 0.510 and the lowest score with support was 0.704. We rounded their midpoint to 0.61. The 0.75 value in the boundary test is a separate test input. These examples helped set the cutoff. A separate evaluation is still needed before release.

## Stage 3 · M3 — Cited chat and human handoff

**16 December 2026 · Project label supplied by the builder · GPT-6.3 Astra · Extra High**

Finding a similar paragraph leaves two questions. Does it actually answer the visitor's question? If it does not, what information will the person taking over need?

### Follow one question through the system

1. **Start privately.** The chat button opens the widget in its own frame. `POST /api/v1/conversations` gives it a one-hour visitor token. The widget keeps the token in memory. SQLite stores a hash. A new page load starts a fresh conversation.
2. **Find support.** A visitor asks “What are the Saturday support hours for Studio?” The widget sends the question and a unique request ID to `POST /api/v1/chat`. M2 searches the published material. If the plan name is missing, chat can ask once. If the reply still leaves doubt, chat opens a case. A direct request for a person skips search and model selection.
3. **Check each quote.** The server checks that the chosen passages came from this search, still belong to a published version and cover the question. It keeps complete short passages together so a price or an exception cannot be edited out. The visitor sees `Studio includes Saturday support from 9 am until noon. [1]`. Opening `[1]` checks access and publication again before showing the source as plain text. A retired passage becomes unavailable.
4. **Stop when necessary.** A Sunday question needs its own evidence. Weak matches, conflicting prices, detected instructions in sources, failed checks and unavailable dependencies can all send the question to a person. The operator sees the conversation, the reason and the passages the search found. For “Talk to a person” after an answer, we show the preceding search so the operator can see what the visitor just read.
5. **Close the case.** Sign in as an operator, choose **Open**, inspect the evidence and choose **Claim case**. Only one operator can claim it. That operator enters a resolution note and chooses **Resolve case**. The note stays in the queue. This workflow records a request for review and does not open a live messaging channel.

### Why the database matters

[Migration 003](../backend/app/migrations/003_chat_handoffs.sql) ties each question and reply in `turns` to one of the `conversations`. We keep the search results in `retrieval_hits`. A database rule allows `citations` to point only to hits from the same turn. We save the turn, hits and citations or a row in `handoffs` together. If saving fails, the visitor gets a retry option without a case number. Reusing the request ID after a lost response returns the same saved result. A changed message or withdrawn citation requires a fresh request.

### Try it on Windows

After the M1 installation and M2 model setup, stop any old local server. Run the following from the repository root. Skip account creation if you already have an operator.

```powershell
npm --prefix frontend run build
backend\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml tests/test_sources.py tests/test_retrieval.py tests/test_chat.py -v
Set-Location backend
.\.venv\Scripts\python.exe -m app.cli migrate
.\.venv\Scripts\python.exe -m app.cli create-staff reviewer --role operator
$env:CITEHANDOFF_WIDGET_ORIGINS = "http://127.0.0.1:5500"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Publish the Studio example as an FAQ using the admin account. Visit [the widget](http://127.0.0.1:8000/widget/) directly or put the following line on a test page served from `http://127.0.0.1:5500`. Open [staff sign-in](http://127.0.0.1:8000/) in another tab to work through the queue. For a different host, list its exact origin in `CITEHANDOFF_WIDGET_ORIGINS` before starting FastAPI. Separate multiple origins with commas. By default only the app's own origin can frame the widget. Staff pages always disallow framing.

```html
<script defer src="http://127.0.0.1:8000/embed.js"></script>
```

### Local passage selection

With `CITEHANDOFF_QWEN_PORT` unset, the app uses MiniLM scores and word overlap to pick short passages. To use the plan's Qwen selector, place the extracted [llama.cpp Windows CPU build b13377](https://github.com/ggml-org/llama.cpp/releases/download/b13377/llama-b13377-bin-win-cpu-x64.zip) in `backend/model-cache/llama-b13377/` and the [Qwen3-1.7B Q4_K_M file](https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/blob/d7f544eead698dbd1f15126ef60b45a1e1933222/Qwen3-1.7B-Q4_K_M.gguf) in `backend/model-cache/`. The cache stays outside Git. Start this command from `backend` in a second terminal.

```powershell
.\model-cache\llama-b13377\llama-server.exe -m .\model-cache\Qwen3-1.7B-Q4_K_M.gguf --offline --no-webui --host 127.0.0.1 --port 8081 -a Qwen3-1.7B -np 1 -t 3 -c 8192 --reasoning-budget 0 --jinja
```

Set `$env:CITEHANDOFF_QWEN_PORT = "8081"` in the FastAPI terminal and restart FastAPI. The local model may select passage IDs in one call. The server builds the reply from the approved text. If a configured model fails, the question goes to the queue. Direct requests and plan clarification use simple rules in both modes.

### How we verified it

The [seven M3 tests](../tests/test_chat.py) run alongside the ten earlier tests using temporary databases and fixed search vectors. Chromium loaded the widget from a second local origin, opened a citation and followed the case through resolution. Two operators also raced to claim the same case. One succeeded. The other got a conflict response. The browser also caught a timing issue. Someone could type a question while the page was still loading and leave the send button stuck. We now keep the input disabled until the widget can accept keystrokes. The test checks the initial disabled field and then sends the first question.

A separate run used real MiniLM and Qwen weights. It answered the invoice and Saturday questions, opened both sources and saved a direct request for a person. These examples check that the pieces work together. The rules for topic coverage, instructions and contradictory wording can miss paraphrases or send valid questions to a person. The independent evaluation remains part of M5.

## Stage 3 · M4 — Confirmed lead capture

**17 December 2026 · Project label supplied by the builder · GPT-6.3 Astra · Extra High**

Someone visits after closing and wants to discuss Studio pricing. They need to check the contact details before sharing them. A dropped internet connection should never turn that one request into two calls from the business.

### What the visitor sees

1. Choose **Request follow-up** in the widget or type “Please email me about Studio.” A chat suggestion called `prepare_lead` can open the same empty form. The visitor enters an email address or phone number and a request. The model cannot give consent or write to the inbox.
2. Choose **Review request**. The server checks the fields and returns the exact text it would save. For example, it removes spaces from a phone number. **Edit** returns to the form and requires another review. **Cancel** before confirmation leaves the inbox empty.
3. Choose **Confirm and save**. The widget shows **Request saved** and a reference only after the server returns a receipt. If the connection fails, choose **Retry** in the same open widget. The request may already have reached the server. Retrying checks for an existing receipt first.

### How one request stays one request

The widget creates one random request key when the form opens. It sends that same `Idempotency-Key` to `POST /api/v1/leads/preview` and `POST /api/v1/leads`. The preview writes no lead. The server signs a fingerprint of the reviewed details together with the visitor's conversation, key and ten-minute expiry. Changing the details, key or conversation invalidates the preview. The signature contains no contact details.

The [lead service](../backend/app/services/leads.py) requires an authenticated visitor and the actual boolean `confirmed: true`. It checks the key and saves the row in one SQLite transaction. [Migration 004](../backend/app/migrations/004_leads.sql) enforces one row per conversation and key. It also records whether a chat turn suggested the form so a retried message can show the same suggestion.

The first save returns `201`. If two clicks arrive together or a receipt gets lost, the same confirmed details return `200` and the original ID, even after the preview expires. Changing the fields under a saved key returns `409`. An expired preview for a new save requires another review. An uncertain write returns `503` without a success message. The widget keeps the form and key in memory. Reloading the page starts a new conversation, so use **Retry** before leaving the page.

### Where the team finds the request

Sign in as an operator and choose **Lead inbox** beside **Handoffs**. The inbox reads `GET /api/v1/leads` and shows confirmed requests, newest first. Choose **Off-hours** or **Business hours** to filter the list. **Refresh** loads new entries. The time shown uses the operator's local clock. The badge uses the business schedule at the moment the request was saved. A request saved exactly at closing counts as off-hours.

The widget keeps the private form separate from the chat transcript. Common email and phone patterns typed in chat are masked before search and storage. The same redaction applies to the question and reply used for history or evaluation examples. The access log drops query strings. Visitor contact details are available in the review and the operator inbox. A handoff and a lead are separate records. Saving a lead sends no email or text message.

### Run M4 locally on Windows

Start from the M3 setup. From the repository root, update the locked dependencies, build the pages and run the combined tests.

```powershell
uv sync --project backend --locked
npm --prefix frontend run build
backend\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml tests/test_sources.py tests/test_retrieval.py tests/test_chat.py tests/test_leads.py -v
Set-Location backend
.\.venv\Scripts\python.exe -m app.cli migrate
```

The default schedule is Monday through Friday from 09:00 until 17:00 UTC. Set the following variables before starting FastAPI to change it. This example uses a local weekday schedule in Kolkata.

```powershell
$env:CITEHANDOFF_BUSINESS_TIMEZONE = "Asia/Kolkata"
$env:CITEHANDOFF_BUSINESS_HOURS = '{"mon":["09:00-17:00"],"tue":["09:00-17:00"],"wed":["09:00-17:00"],"thu":["09:00-17:00"],"fri":["09:00-17:00"]}'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Use a named time zone. Omitted days are closed. A day can have several intervals. Split an overnight shift into two days at `24:00` and `00:00`.

By default the server generates a random signing key on startup. Restarting requires a new review for unsaved previews. Saved receipts still work with the original valid visitor session. To keep pending previews valid across restarts, supply a persistent, randomly generated `CITEHANDOFF_PREVIEW_SECRET` of at least 32 bytes through the server environment. Keep it out of source control and browser code.

### How we verified it

The [five M4 tests](../tests/test_leads.py) check consent, key reuse, simultaneous confirmation, privacy and the browser flow. Chromium tried cancelling, editing, a failed database write and a lost response after a successful write. The same request appeared once in the operator inbox. We disabled automatic link prefetching between the two operator pages because it requested missing files in the static export. The browser test checks that navigation succeeds without those errors.

A separate local Qwen3-1.7B run proposed the form twice and created zero leads before confirmation. After one confirmation, a restart and a retry returned the original receipt. The independent evaluation and cost dashboard remain in M5.

## Stage 3 · M5 — Evaluations, costs and deployment rehearsal

**17 December 2026 · Project label supplied by the builder · GPT-6.3 Astra · Extra High**

A support bot can look convincing in a short demo. The operator needs to know which questions it answered correctly, which it should have passed to a person and how much each conversation cost. We also need to know that an old citation and a saved follow-up request still work after restoring the database.

### Run a repeatable check

1. Sign in as an operator, open **Dashboard** and choose **Run evaluation**. The server saves a queued run with the model, confidence cutoff and a fingerprint of the [frozen suite](../tests/fixtures/support-v1.json). The fingerprint detects changes to the questions, sources or expected results. Changing indentation alone has no effect.
2. A single worker runs the 39 examples. There are 20 answerable questions, 10 that require a person, five confirmed requests including repeat submissions and four attempts without valid confirmation. These examples are separate from the questions used to set the search cutoff.
3. The worker publishes synthetic material in temporary databases, then uses the same search, citation, chat and lead services as the widget. It opens the cited passages, compares the actual reply with the approved quotes and required facts, checks that a handoff was saved and counts lead writes. The model never grades itself. Only run details, scores, failure codes, timings and usage reach the main database.
4. The dashboard checks the run until it finishes. A second start while a run is active returns `409`. A restart marks unfinished runs as interrupted. Incomplete runs have no score. When a measure has no examples, the dashboard shows **Unavailable**. Use the run selector to compare attempts and the case IDs to find failures in the frozen file.

**One example.** One guide said the lodge allows pets. Another said the lodge does not allow pets. The first real-model run quoted both statements. The conflict check missed the difference between “allows” and “allow.” It now compares the base forms before deciding whether the statements disagree. A separate regression example checks “accepts deposits” against “does not accept deposits.” The original 39 cases and the 0.61 cutoff stayed unchanged. The repeated scores show the repair on this suite. New independent cases would be needed to measure generalization.

### Read costs without mixing in test traffic

[Migration 005](../backend/app/migrations/005_evals_usage.sql) adds `eval_runs` for run state, `eval_results` for each labeled case and `usage_events` for inference calls. Each call belongs to exactly one conversation, source version or evaluation. A call gets a row when it starts. The final update records token counts, duration, cost and success or failure. Indexing within an evaluation belongs to that run. A replay that reuses a saved answer adds no model call.

The report uses UTC dates. **From** includes the selected day and **To** excludes it. Selecting a model narrows its usage and cost. The number of conversations, handoffs and leads stays the same. A conversation counts once if it has a turn in the window, even if the first message asked for a person.

For example, 100 input tokens at $1 per million and 50 output tokens at $2 per million cost 200 microdollars, or $0.000200. Across two conversations, that is $0.000100 per conversation. The service rounds once per call. Local models have a known price of zero. An unknown token count or rate makes the affected cost unavailable. Electricity and hardware are outside the model cost figure. Prompts, visitor contacts and private reasoning have no fields in the usage table.

### Rehearse locally on Windows

Follow the M1 installation and M2 model setup first. The real-model test uses the local Qwen files described in M3. If `CITEHANDOFF_QWEN_PORT` is set it uses that loopback server. Otherwise the test starts and stops its own offline instance. Set `CITEHANDOFF_LLAMA_SERVER` if the executable is in another directory. The real-model test fails explicitly if its dependencies are missing.

From the repository root, use these commands to rebuild and test the same pages FastAPI serves.

```powershell
uv sync --project backend --locked
npm --prefix frontend run build
npm --prefix frontend run lint
npm --prefix frontend run typecheck
backend\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml tests -v -s
Set-Location backend
.\.venv\Scripts\python.exe -m app.cli migrate
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Use one FastAPI process for the SQLite database and evaluation worker. Package `tests/fixtures/support-v1.json` at its repository-relative path outside `frontend/out/`. The Next.js production build exports a directory for each route. FastAPI checks the API routes first and serves the matching directory's `index.html` for a page visit. Unknown API routes keep their JSON errors. Staff access still requires signing in after a full reload. Open [staff sign-in](http://127.0.0.1:8000/) and choose **Dashboard**. The app uses MiniLM alone unless you enable the local Qwen server as described in M3.

### Back up and restore

The [CLI](../backend/app/cli.py) uses SQLite's online backup to capture committed changes while the app is running. It checks the database and encrypts the snapshot before writing it to disk. Supply a Fernet key in `CITEHANDOFF_BACKUP_KEY` through the server environment. Generate it once and keep it in a secret manager separate from the backups. The following optional command creates a key in memory for a temporary rehearsal only. Run it only for a new test session. Keep the same key available for restoration.

```powershell
$env:CITEHANDOFF_BACKUP_KEY = .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

From `backend`, choose new paths for each rehearsal. The commands refuse to overwrite files.

```powershell
.\.venv\Scripts\python.exe -m app.cli backup .\backups\rehearsal.enc
.\.venv\Scripts\python.exe -m app.cli restore .\backups\rehearsal.enc .\data\rehearsal\restored.db
```

The restored database contains private operational records. Protect its directory like the live one. In the rehearsal we authenticated the snapshot, checked database integrity and foreign keys, opened the original citation and replayed a confirmed request. The receipt stayed the same and the lead count stayed at one. A separate check caught an issue opening a snapshot made in SQLite's write-ahead logging mode. The restore helper now validates the restored file directly. Wrong keys and existing targets are rejected.

### What the rehearsal proves

The [evaluation tests](../tests/test_evals.py) exercise actual local weights for the quality targets. The [deployment tests](../tests/test_release.py) use a deterministic encoder to check direct page loads, dashboard counts, failure reporting, filters, mobile layout and recovery. The [evidence pack](evidence-pack.md) records the measured results. This was a local rehearsal. Before release, have a person compare the answers with the approved evidence, check the intended host and arrange daily encrypted backups off that host.

## Stage 4 — Verify

**17 December 2026 · Project label supplied by the builder · GPT-6.3 Astra · Extra High**

**Initial audit on `e519f13`.** All 29 planned tests passed. Extra checks found two problems that put release on hold. The [repairs and verification below](#stage-4-repairs) describe the follow-up work.

### What we checked

We rebuilt the site, ran the five milestones together and checked the same dashboard and recovery workflow described above. The 39 examples in `support-v1` still met the targets. We then tried nine new questions in temporary databases using both MiniLM alone and MiniLM with local Qwen. These questions deliberately test small differences in meaning. They help identify which cases to repair. Their failure rate cannot estimate how often the bot will fail in production.

### Why we held release

1. **A real quote can answer the wrong question.** We asked how much Tulip membership costs. The only approved price was for Orchid. Both modes returned Orchid’s price with a working citation. When two refund rules disagreed, one mode quoted a single rule and the other quoted both. Neither sent the case to a person. Both modes answered the two supported questions correctly and stopped on just one of the seven questions that required a handoff.
2. **A pasted phone number can remain in chat.** We entered the same synthetic number with ordinary spaces and with two kinds of nonbreaking spaces. Ordinary spaces worked. With the other two formats, the digits stayed visible in the widget, saved conversation and operator transcript, even though the visitor never confirmed a lead. The review form still saved zero leads.

### Controls that held

- The server checked staff roles and visitor ownership. Another visitor could not open a citation. At the exact expiration time the source stopped opening, replay refused the old answer and a fresh question went to a person.
- The tested instructions in visitor messages and source text could not authorize a save. A model can suggest the form. The server requires confirmation of the reviewed details.
- Eight simultaneous confirmations with one request key created one lead. All eight received the same receipt. Changing the request caused a conflict. A retry after the preview expired returned the existing receipt while the visitor session was valid.
- The checks found no hardcoded secrets in the reviewed history or exported site. The dependency audits reported no known advisories. These checks have limited coverage and cannot establish that all future inputs or deployment settings are safe.

### Stage 4 repairs

**17 December 2026 · Verify · GPT-6.3 Astra · Extra High** (builder-supplied project label)

**Both reported blockers passed local verification.** All **62/62** tests passed in 257.03 seconds, with no failures or skips. That includes **29/29** original tests and **33/33** new checks. The [evidence pack](evidence-pack.md#stage-4-repair-verification) gives the breakdown and the command to repeat the run.

#### Checking that a quote actually answers the question

The old check could find a few matching words anywhere in the selected passages. A customer asking for an annual price could receive a real monthly price. The [verifier](../backend/app/services/citations.py) now checks each question against the words in the quoted sentences. A name in one sentence and a price for a different product in another cannot support the same claim. It checks the requested period, service, location and items together. Two independent questions can still have two separate citations.

The checker also compares the retrieved policies before the model chooses a quote. It recognizes that “refundable” and “cannot be refunded” refer to the same action and disagree. If the details are missing or the rules conflict, the visitor gets a saved case, with no guessed answer. We kept the search cutoff at 0.61. A good search score can still point to the wrong policy.

#### Keeping pasted numbers out of chat

Some apps copy a phone number with spaces that look ordinary but use different characters. Both old checks missed those characters. Now the [widget](../frontend/lib/contacts.ts) treats these spaces, invisible separators and common dashes alike when matching numbers. It replaces the contact with `[contact removed]` before displaying a sent message, retaining a retry or calling the server. The [backend](../backend/app/contacts.py) independently masks direct requests before search and storage. It also masks notes before saving them and checks history again when an operator opens a case.

For example, a visitor can paste a number after “Talk to a person.” The operator sees the request with a placeholder. A visitor who wants a callback can still use the private review form and explicitly confirm the number. If a source quote itself contains contact details, the server withholds it. Changing a quote to hide a number would break the promise that every quote matches its source.

#### How we checked the fixes

The [new tests](../tests/test_verification.py) reproduced the original failures first. We then ran all nine [audit questions](evidence-pack.md#stage-4-verification) with MiniLM alone and again with local Qwen. Each mode returned two exact answers and seven saved handoffs. We also tested other plans, a one-year agreement charged by the month, different refund rules and a rental that really includes both requested items.

We checked the outgoing Chromium request, the sent message, SQLite rows, operator history and resolution notes. A direct API test used each of five separator formats and simulated an older record. The same number still worked in the private preview and the preview created no lead.

The unchanged evaluation passed **39/39** examples inside one of the original tests. All 20 answers had supporting quotes, all ten required handoffs reached the queue, and five confirmed requests saved once each. None of the four unconfirmed attempts saved a lead.

#### What remains before release

A person still needs to check the held-out replies against their sources, and the intended host needs a smoke test. The new masking protects new records and hides contacts when older history is displayed. It does not erase earlier database entries or backups. Check those separately before reusing an existing installation.

## Stage 5 — Ship

**17 December 2026 · GPT-6.3 Astra · Extra High** (builder-supplied project label)

**What was missing.** The tests showed how the app behaved on the development machine. A new operator still needed a way to start it, check an answer against its source and recover the database if a host failed.

**What changed.** The [README](../README.md) gives a first run with two separate staff accounts. The [deployment guide](deployment.md) keeps the first pilot on one computer, with the app and API served together. That avoids needing another web server or paid model service. The cloud route uses a separate data volume so the app can be replaced without replacing customer records. A daily encrypted copy on another machine protects against losing the host.

**Example.** An admin publishes an FAQ that says Atlas costs $30 per month. A visitor can open the quote for the monthly price. Asking for the annual price creates a case because the FAQ gives no annual terms. An operator can now follow these same steps and compare the result with the example in the README.

**How we checked it.** We used a fresh temporary database, created both roles, signed in, published the FAQ and tried the two questions. We opened the quote and checked that the operator received the annual question. An encrypted backup restored the citation and case to a fresh database. The rebuilt site and all 62 automated checks passed. The [Stage 5 evidence](evidence-pack.md#stage-5-release-package) records the measurements.

**What still needs a person.** The dashboard keeps scores and case IDs. The [review sheet](human-review.md) puts actual synthetic replies next to their source links so a reviewer can spot a missing exception even when the automated score is perfect. The [release checklist](release-checklist.md) leaves that decision and the intended-host smoke test open. No public deployment or scheduled backup job was started.

## SaaS — Regional pricing and business signup

**17 December 2026 · GPT-6.3 Astra · Extra High** (builder-supplied project label)

**The problem.** A business owner used to land on a staff sign-in page. They needed to see how answers work, compare prices in their currency and try the product without being given access to an existing business.

**What changed.** The [home page](../frontend/components/Landing.tsx) shows a fictional returns example with an openable source. The first message replaces it with real chat for the default business. The normal citation, handoff and confirmed follow-up rules apply. Staff can still sign in on the home page or use `/login/`. The Workspace menu takes admins to sources and operators to cases, leads and evaluations.

**Why one price list.** The landing page and [signup form](../frontend/app/signup/page.tsx) both ask the [same server](../backend/app/pricing.py) for rates. India is the default. A visitor can switch to the US, UK or Europe. Only the selected region is remembered in browser storage. The price card carries the region and plan to signup. These are example monthly prices. All three plans have the same pilot access, and there is no payment step or paid runtime service.

**Why separate databases.** Signing up creates a new business. A private directory remembers which database belongs to each account. That keeps another business's FAQs, chats, leads and evaluations out of the new workspace. The server hashes the password with Argon2id and saves the directory entry, administrator and first session together. If the session cannot be created, the signup rolls back. The public widget ID tells the server where a conversation belongs. Staff still need a valid session and the right role.

**Example.** Choose United Kingdom and Starter Growth. The card shows £24 per month and signup keeps both choices. The new admin lands on an empty Sources page. Publish a shop FAQ, then select **Open your live widget**. A second business with no matching evidence must hand the question to a person. It cannot quote the first shop's FAQ. See [workspace setup](deployment.md#business-workspaces) to add an operator and [backup instructions](deployment.md#backup-and-rollback) to protect the account directory and every database.

**How we checked it.** All 62 existing checks and 10 new checks passed. We tried every region, rejected invalid or duplicate accounts and checked that two simultaneous attempts created only one account. A mobile test caught pricing cards stretching past the screen. We corrected the layout and checked it at eight screen widths. We also made the staff shortcuts wait for sign-in so a click cannot interrupt the route to the inbox. After restarting the app, we sent a case through one business's embedded widget. Only its operator saw it. The [evidence pack](evidence-pack.md#saas-verification) records the run and remaining pilot limits.

## Workspace and account management

**17 December 2026 · GPT-6.3 Astra · Extra High** (builder-supplied project label)

**The problem.** Staff could create a workspace and choose a plan, but they had no way to correct those choices later. A request to close a business also needed a clear record so that a mistaken click could never erase its support history.

**Where to go.** Choose **Workspace → Account settings** on the home page or select the gear in the staff header. Signing in from that link takes you back to [Settings](../frontend/app/settings/page.tsx). Both admins and operators can edit their own display name. Sign-in still uses the original username. Only admins can change the shared region and plan. The currency follows the region so a UK workspace always shows GBP. Changing a preference does not collect payment.

**How the server keeps businesses separate.** It looks up the signed-in staff member and checks the role. The saved name belongs to a staff ID within one workspace. The plan belongs to the workspace. The app stores both in its existing private account directory so it can support older staff accounts and new signups without rewriting the five business database migrations. Include that directory in [backups](deployment.md#backup-and-rollback).

**What requesting deletion does.** An admin opens the [confirmation dialog](../frontend/components/DeletionRequest.tsx), enters their current password and types `DELETE WORKSPACE`. The browser sends explicit confirmation. The server checks the password again and saves a pending request with a reference, the time and who asked. It signs that admin out on every device in the same database transaction. If either step fails, both changes roll back. The workspace stays active and the other staff keep their sessions. A person must [review the request](deployment.md#account-request-handling). There is no automatic data removal.

**Example.** Asha chooses the UK and Pro Scale. Kim, an operator in the same workspace, sees GBP and the new plan but can only change Kim’s name. If Asha requests deletion, her old login stops working. She can sign in again to see the same pending reference. Kim can keep reviewing cases.

**How we checked it.** We tried invalid changes, a visitor token, a wrong password and two simultaneous submissions. We also simulated a failure during sign-out and verified no request remained. With a synthetic account directory using the previous schema, we upgraded, saved settings and submitted a request. After restoring an encrypted copy taken after submission, the old token still failed and a fresh login showed the saved profile and pending request. All [83 automated checks](evidence-pack.md#account-verification) passed in 156.30 seconds, including the previous 72 checks, nine new API tests and two Chromium tests.

## Local live-testing fixes — Abort cleanup and PDF/policy verification

**17 December 2026**

### The problems

1. **Dev overlay `AbortError` on page switches and reloads.** Under React StrictMode in `next dev` and fast page transitions, `useEffect` cleanup calls `controller.abort()` while `fetch()` is still in flight. Even with `.catch()` handlers checking `controller.signal.aborted`, aborting the underlying `window.fetch()` signal lets browser/devtools hooks observe a rejected `fetch()` promise and report `unhandledRejection: AbortError: signal is aborted without reason` in [Plans.tsx](../frontend/components/Plans.tsx), [SourceManager.tsx](../frontend/components/SourceManager.tsx) and [Settings](../frontend/app/settings/page.tsx).
2. **False-positive conflict handoffs on uploaded PDFs and multi-plan guides.** Extracting an entire PDF page as one large passage packed prices, policies and headings together (and silently failed verification if a page exceeded 1,500 characters). On top of that, `price_conflict` rejected any query whenever two different dollar amounts appeared anywhere in the top five hits, and `conflicting` flagged opposite-polarity sentences on different conditions (such as unopened vs. opened items, email vs. phone support, or `"no extra charge"`) as contradictions.

### What changed and why

- **Decoupled abort handling in the frontend API helper ([api.ts](../frontend/lib/api.ts)).** `api()` now tracks the caller's `AbortSignal` through a race wrapper (`withAbort`) instead of passing a component-unmount signal straight to `window.fetch`, absorbs settled background fetch promises, and exports `isAbortError()` (keeping `TimeoutError` separate so lead confirmation retries still trigger after 15 seconds). Every fetch hook ([Plans.tsx](../frontend/components/Plans.tsx), [SourceManager.tsx](../frontend/components/SourceManager.tsx), [Settings](../frontend/app/settings/page.tsx), [CitationPanel.tsx](../frontend/components/CitationPanel.tsx), [CostSummary.tsx](../frontend/components/CostSummary.tsx), [EvaluationResults.tsx](../frontend/components/EvaluationResults.tsx), [HandoffQueue.tsx](../frontend/components/HandoffQueue.tsx) and [LeadInbox.tsx](../frontend/components/LeadInbox.tsx)) now guards `.then()`, `.catch()` and `.finally()` against both `controller.signal.aborted` and `isAbortError(reason)`.
- **Layout-aware PDF/text chunking ([ingest.py](../backend/app/retrieval/ingest.py)).** `_pdf()` uses `pypdf`'s layout extraction so vertical gaps, section headings, bullet items and `Q:`/`A:` pairs split into focused passages rather than one giant page blob, and `_split_passage()` keeps every passage within 1,200 characters (under the 1,500-character citation cap).
- **Scoped price and policy conflict checks ([hybrid.py](../backend/app/retrieval/hybrid.py), [citations.py](../backend/app/services/citations.py), [models.py](../backend/app/services/models.py), [chat.py](../backend/app/services/chat.py)).**
  - `price_conflict(hits, question)` compares prices per subject and billing period (ignoring shipping thresholds like `"over $50"` and unrelated plans) instead of flagging any two distinct numbers across all hits.
  - `conflicting(question, hits)` ignores `"no extra charge"`/`"no fee"` idioms, keeps tier labels like `Tier 1` vs. `Tier 2` distinct, and checks whether sentences actually oppose each other on the same unqualified subject rather than contrasting different tiers or exceptions.
  - `_supports()` and `_covers()` unwrap soft PDF line wraps, read non-factual topic words from `section` headings while still requiring prices, billing periods, durations and times in the passage body, and allow one sentence to state both monthly and annual rates (`"$29 per month, or $290 per year"`). `models.select()` prefers a single verified passage or exact clause matches before falling back so extra hits do not trigger a false coverage rejection.

### One concrete example

Upload a one-page PDF with **Starter plan costs $29 per month, or $290 per year.**, **Pro plan costs $99 per month, or $990 per year.** and **Refund Policy: Unopened items are refundable within 30 days. Opened items are not refundable.** Previously, asking `"What is the monthly price of the Starter plan?"` hit a false `conflict` handoff because `$29`, `$290`, `$99` and `$990` were all seen together, and asking `"What is the refund policy?"` tripped over `"refundable"` vs. `"not refundable"`. Now both return grounded answers with `[1]` citations, while genuinely conflicting prices (`$30` vs. `$45` for Atlas monthly) or out-of-scope questions (`"What is the annual price of Atlas?"` when only a monthly rate exists) still hand off to a person.

### How we verified it

- Added regression tests across [test_sources.py](../tests/test_sources.py), [test_retrieval.py](../tests/test_retrieval.py), [test_verification.py](../tests/test_verification.py) and [test_account_crud.py](../tests/test_account_crud.py), including a real MiniLM upload-publish-chat flow and a Chromium test that injects an unhandled `window.fetch` listener across rapid region switches and page transitions.
- Ran `npm --prefix frontend run typecheck`, `npm --prefix frontend run lint`, `npm --prefix frontend run build`, `ruff check`, `ruff format --check`, and the full pytest suite (all 88 tests including Playwright browser flows, real MiniLM embeddings and the 39-case local Qwen evaluation). Also verified the live Next.js dev server (`http://localhost:3000`) and FastAPI backend (`http://127.0.0.1:8000`) together with zero unhandled rejections or error overlays.

### Submission recheck · 17 December 2026

We checked that the local and pushed copies of `main` both pointed to `d152afc`, then rebuilt the site and reran all tests. The earlier 83 checks and five new checks passed together in 169.13 seconds. The 39 evaluation examples ran inside one of those tests and took 76.05 seconds. Local model fees were $0. The UI can stop waiting for an outdated result while the underlying request finishes. Cancelling a screen does not undo a server action.

The [Codex Evidence Pack](codex-evidence-pack-submission.md) connects the commits, recorded conversations and test results. It distinguishes local inference from Codex usage and flags unavailable records. Human review and testing on the intended host remain open.

## Live browser fixes

### A support question and a callback can arrive together

A visitor might ask “Do you offer overnight emergency help? Call me.” The old chat opened a form and dropped the question. Now [chat](../backend/app/services/chat.py) searches for the support question with contact details masked. It returns a verified citation or saves a case. The visitor can close the form and still see the answer or case number. A simple “Please email me” still opens the form directly.

SQLite used to allow a form offer only on a clarification. [Migration 006](../backend/app/migrations/006_follow_up_offers.sql) lets a saved answer or handoff carry the same offer on retry. Only the reviewed and confirmed form can save a lead. The dialog keeps the accessible name **Follow-up request** while its heading and status announce each step.

### Clear outcomes for visitors and staff

- A missing workspace ends chat with **Workspace unavailable**, including when the first action was a follow-up. A temporary server failure still offers a retry.
- Cancelling an outdated request during navigation or a refresh stays quiet. A timeout still reports a problem. If a chat response was cancelled after a case was saved, resending the same message reuses its request ID.
- Explicit sign-out goes to `/login/`. Someone opening a link outside their role returns to Sources as an admin or Handoffs as an operator. Both roles can still open their own settings.
- In development, API requests go directly to FastAPI without a trailing-slash redirect. The exported site still uses directory paths such as `/settings/`.
- A PDF listing Starter and Pro on consecutive priced lines now produces two passages. Starter’s monthly and annual prices stay together. Wrapped alternatives, conditions and question-and-answer blocks stay attached. Existing published versions keep their original citations until an admin [uploads and approves a replacement](deployment.md#local-pilot).

### How we checked the fixes

All **100 pytest tests** passed, including 12 new checks. Chromium exercised both roles, both ways to start a chat, the full confirmation dialog and an interrupted response after the case was saved. The frozen evaluation still passed all 39 examples. The separate [development proxy test](../tests/dev-api.test.mjs) checked GET and POST without following redirects.

We restored an encrypted version 5 snapshot in a test database before upgrading the local server. After restart we compared every stored row with its pre-upgrade value. The contents matched, and the integrity and foreign-key checks passed. See the [verification record](evidence-pack.md#live-browser-verification) for the test breakdown.
