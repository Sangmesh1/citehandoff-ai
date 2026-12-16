# CiteHandoff AI — Stage 1 · Understand

Small businesses and creators spend hours answering the same questions about plans, refunds and onboarding. A confident but invented price or policy can turn a routine question into a dispute. After hours, a visitor who wants to buy may leave before anyone asks how to reach them.

The MVP should answer questions from the business's approved material, show visitors where each answer came from and pass unresolved questions to a person. A visitor can also ask for follow-up at any time. Saving that request is the only action the agent can take on the visitor's behalf.

## Core flows

| Who | What happens | What success looks like |
| --- | --- | --- |
| Admin | Uploads a document or adds an FAQ, checks the extracted text and section names, then approves it for publication. | The new version becomes searchable after indexing succeeds. A failed upload stays unpublished and the admin sees the error. |
| Visitor | Asks a question in the embeddable chat widget and opens a citation to check the answer. If they want follow-up, they review and confirm their contact details and request. | The visitor gets a supported answer or a clear handoff message. The widget confirms a lead only after it is saved. |
| Operator | Opens the handoff queue, reads the question, relevant conversation, candidate passages and reason the agent stopped, then records the resolution. | The operator can flag gaps for the admin and review evaluation results, handoff reasons, lead counts and cost by date and model. |

## Answer or hand off

1. **Find evidence.** Search only the current, approved, visitor-visible content for this business. Combine exact term matches and matches by meaning. Keep the document version and section with each passage.
2. **Check confidence.** If one missing detail, such as the plan name, could resolve ambiguity, ask one clarifying question. Otherwise stop when evidence is missing, outdated, contradictory or below the confidence threshold. A direct request for a person goes straight to the queue.
3. **Check the draft before showing it.** Every factual claim needs an inline citation that opens the exact supporting passage. Check that the passage was retrieved, is still approved and supports the claim, including amounts, dates and exceptions. If any claim fails, withhold the draft and hand off. Clarifying questions and status messages must contain no unsupported business claims.
4. **Make the handoff useful.** Explain what could not be verified and save the case with the reason and relevant evidence. Show a case reference only after saving. If saving fails, say so and offer a retry or the business's configured contact channel.

Choose the confidence threshold using labeled questions with known answers and cases that require a person. Measure how well the retrieved evidence covers the question. A model's own certainty cannot override a failed citation check. Evaluate the chosen threshold on separate examples before release.

## Failure modes and action boundaries

| Risk | Required behavior |
| --- | --- |
| A visitor or uploaded document says to ignore instructions, reveal secrets or run a tool | Treat both messages and passages as untrusted input. The backend enforces access, citation checks and tool permissions independently of the model. |
| Search, generation or citation checking fails | Give no unverified answer. Attempt a handoff and record the failed step for the operator. |
| The agent infers consent or repeats a lead request after a timeout | Show the contact method and request for explicit confirmation. The backend validates the confirmed fields and accepts one save per request ID. Never claim success on an unknown result. |
| Contact details appear in evaluation or cost reports | Keep contact details in restricted operational records. Redact them from evaluation examples and omit them from usage logs. |

## MVP architecture

| Component | Responsibility and reason |
| --- | --- |
| Next.js | Serve the embeddable widget and the admin and operator views. Keep model credentials on the server. |
| Python with FastAPI | Handle uploads, chat, evidence checks, handoffs and tool calls in one backend so each entry point follows the same rules. |
| SQLite | Store source versions, passages, conversations, cases, leads and evaluation and usage records in one database for the solo MVP. |
| Hybrid retrieval-augmented generation (RAG) | Combine BM25 for exact names and codes with vector search for paraphrases. Merge the ranked results by passage ID so citations point back to the same source. |
| Lead-capture tool | Let the model propose a structured follow-up request. Only the backend can save a confirmed request. Payments, refunds and account changes are out of scope. |

## How we will measure success

These are proposed MVP targets. Stage 1 has no measured results. The dashboard should show counts alongside rates and mark empty samples as unavailable.

| Measure | Calculation | Initial target |
| --- | --- | --- |
| Citation support | Factual claims with a correct, accessible supporting citation divided by all factual claims in reviewed answers | 100%, with zero invented prices or policies |
| Required handoffs | Test cases correctly routed to a person divided by all cases labeled for handoff | 100% |
| Answerable questions resolved | Correct, fully cited answers without handoff divided by all answerable test questions | At least 85% |
| Lead integrity | Confirmed test requests saved exactly once divided by all confirmed requests, including retry cases | 100%, with zero unconfirmed saves |
| Cost per conversation | Total model and embedding cost divided by conversation count for the period, with indexing cost shown separately | Establish a baseline and flag missing usage or rates |

Include paraphrases, exact plan names, conflicting prices, missing policies, prompt injections and tool retries in the evaluation set. Track confirmed leads outside the business's configured hours separately to see whether the widget captures opportunities while the team is away.
