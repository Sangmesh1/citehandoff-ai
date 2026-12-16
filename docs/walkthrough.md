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
