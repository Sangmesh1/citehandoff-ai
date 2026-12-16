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
