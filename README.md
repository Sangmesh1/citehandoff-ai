# CiteHandoff AI

CiteHandoff AI answers customer questions with quotes from approved business documents. When a price, policy or exception is unclear, it saves a case for a person. Visitors can request a callback or email after reviewing exactly what will be saved.

[Run locally](#run-locally-on-windows) · [Deploy and recover](docs/deployment.md) · [Review and release](docs/release-checklist.md) · [Verification evidence](docs/evidence-pack.md)

## Architecture and guardrails

One [FastAPI process](backend/app/main.py) serves the [Next.js static export](frontend/) and `/api/v1` on the same origin. Each business has its own SQLite database. A private account directory routes sign-ins to the right business. The default selector uses MiniLM scores and word overlap. Optional local Qwen3-1.7B can select passage IDs or suggest opening a form. No hosted model key is required.

| Step | How it works |
| --- | --- |
| Approve sources | An admin reviews a private FAQ or uploads UTF-8 TXT, Markdown or a text PDF up to 5 MiB. Publication switches both indexes and the active version together. |
| Hybrid retrieval | [BM25 and vector search](backend/app/retrieval/) each rank up to ten eligible passages. Reciprocal rank fusion keeps five distinct candidates. Drafts, retired versions and expired content stay out. |
| Verify citations | The 0.61 cosine cutoff admits candidates for further checks. The [server](backend/app/services/citations.py) checks the product, qualifiers, completeness, conflicts and visibility. Each factual reply uses exact quotes with links to the evidence. Visitor and document instructions cannot grant permissions. |
| Hand off | A missing plan name can prompt one clarification. Weak, incomplete or conflicting evidence, a failed check or a request for a person routes the conversation to an operator. A reference appears after the case is saved. |
| Confirm leads | A signed ten-minute preview requires explicit confirmation. Identical retries with the same conversation and key return the original receipt. Chat masks recognized contacts. The restricted inbox flags off-hours leads. |
| Evaluate and track costs | The operator dashboard runs 39 isolated synthetic cases and reports citation, handoff and lead outcomes. Usage separates chat, indexing and evaluation. Missing costs stay unavailable. |

## Run locally on Windows

Use PowerShell at the repository root with Python 3.12, SQLite FTS5, [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js and npm. The local check used Node.js 26. Installation and the first model download need internet access.

The default database is `backend/data/citehandoff.db`. To change it, set `CITEHANDOFF_DB` to one absolute path before migration and keep it for all commands.

```powershell
uv sync --project backend --locked --python 3.12
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
Set-Location backend
.\.venv\Scripts\python.exe -m app.cli prepare-search
.\.venv\Scripts\python.exe -m app.cli migrate
```

Stay in `backend`. Create the two accounts once per fresh database. Enter a different password of at least 12 characters for each when prompted.

```powershell
.\.venv\Scripts\python.exe -m app.cli create-staff owner --role admin
.\.venv\Scripts\python.exe -m app.cli create-staff reviewer --role operator
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

For later starts, run only the last command from `backend`. Rebuild the frontend after UI changes and restart FastAPI.

### Try the business signup flow

Open the [landing page](http://127.0.0.1:8000/). The illustrated chat starts with a fictional example. Sending a question starts a real conversation with the default business. Use synthetic details when testing.

Choose a region under **Pricing** and pick a plan, or [sign up](http://127.0.0.1:8000/signup/) directly for Free Pilot. The [local price list](backend/app/pricing.py) uses illustrative monthly rates. Every plan is free during the pilot. Selecting a plan records a preference without taking payment or restricting features.

| Region | Free Pilot | Starter Growth | Pro Scale |
| --- | ---: | ---: | ---: |
| India · INR (default) | ₹0 | ₹1,499 | ₹4,999 |
| United States · USD | $0 | $29 | $99 |
| United Kingdom · GBP | £0 | £24 | £79 |
| Europe · EUR | €0 | €29 | €89 |

Signup opens **Sources** in a new, empty workspace. Publish an FAQ and choose **Open your live widget** to chat with that business. See [business workspaces](docs/deployment.md#business-workspaces) to add its operator, embed the widget and protect its data. Existing staff can [sign in](http://127.0.0.1:8000/login/) with their usual credentials.

### Manage your account

Open **Workspace → Account settings** or the settings icon in a staff header. [Settings](http://127.0.0.1:8000/settings/) lets both roles change their own display name. The username used for sign-in stays the same. Only admins can change the shared region, currency and plan preference. These settings do not start billing or change the time zone.

An admin can choose **Request deletion**, enter their current password and type `DELETE WORKSPACE`. Submission signs that admin out on all devices and creates a pending request for manual review. Sign in again to view the reference and status. The workspace remains active. See [account request handling](docs/deployment.md#account-request-handling) for the records to protect.

### Try one answer and one handoff

1. On a fresh test database, [sign in](http://127.0.0.1:8000/login/) as `owner`. Add an FAQ titled **Plans** with question **Atlas monthly price** and answer **The Atlas plan costs $30 per month.** Preview and publish it.
2. Open the [widget](http://127.0.0.1:8000/widget/) and ask “What is the monthly price of the Atlas plan?” Open citation 1 to check the quote.
3. Ask “What is the annual price of the Atlas plan?” Only a monthly rate is available. Expect a case reference.
4. Sign in as `reviewer` in another browser session. [Inspect and claim the case](http://127.0.0.1:8000/operator/handoffs/), then resolve it with a note. Use **Request follow-up** in the widget with synthetic details. Cancel once, then confirm once and check the [lead inbox](http://127.0.0.1:8000/operator/leads/).
5. Run the evaluation on the [operator dashboard](http://127.0.0.1:8000/operator/dashboard/). Test cases use disposable databases.

### Run the full suite

Prepare [Chromium and the local Qwen files](docs/deployment.md#optional-qwen-and-full-tests) first. From the repository root run the following command.

```powershell
.\backend\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml tests -v
```

The suite covers the [62 baseline checks](docs/evidence-pack.md#stage-4-repair-verification), [10 SaaS checks](docs/evidence-pack.md#saas-verification), [11 account checks](docs/evidence-pack.md#account-verification) and subsequent [browser and retrieval regressions](docs/walkthrough.md#live-browser-fixes). The 39 frozen examples run inside M5.

For the separate development proxy check, keep FastAPI running on `127.0.0.1:8000` and start `npm --prefix frontend run dev` on port 3000. From another terminal at the repository root, run `node --test tests/dev-api.test.mjs`. It checks pricing and an invalid workspace with automatic redirects disabled. Neither request saves data.

## Zero-fee deployment

The simplest pilot uses an existing computer, local storage and CPU inference. Hardware, power and connectivity are outside the fee estimate. An eligible Oracle Always Free VM is an optional cloud path when capacity and automated HTTPS are available. See [deployment and recovery](docs/deployment.md) for quotas, embedding, settings and backups. Complete the [human review and target-host checks](docs/release-checklist.md) before public use.

Read the [brief](docs/01-understand.md) for product goals and the [plan](docs/02-plan.md) for API contracts, schema and release criteria.
