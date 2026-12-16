# CiteHandoff AI — Evidence pack

This log records project decisions and the files changed at each stage. The builder supplied **GPT-6.3 Astra · Extra High** for both entries. This label describes the project work. The runtime models are listed separately in the plan.

| Stage | Task | Model | Reasoning Effort | Key Decisions | Artifacts Created |
| --- | --- | --- | --- | --- | --- |
| 1 | Understand | GPT-6.3 Astra | Extra High | Cite approved passages, hand off doubtful answers, require confirmation for follow-up and measure accuracy and cost. | [01-understand.md](01-understand.md), [walkthrough.md](walkthrough.md), [AGENTS.md](../AGENTS.md) |
| 2 | Plan | GPT-6.3 Astra | Extra High | Use one SQLite database per business, verify citations against the current turn, deduplicate lead retries and plan five milestones with automated tests and a zero-fee deployment option. | [02-plan.md](02-plan.md), [evidence-pack.md](evidence-pack.md), [.gitignore](../.gitignore), [walkthrough.md](walkthrough.md) (updated) |

Stage 1 set targets. Stage 2 specified contracts and planned tests. Implementation, deployment and measured evaluation results are still ahead.
