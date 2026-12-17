# Deploy and recover CiteHandoff AI

[Local setup](../README.md#run-locally-on-windows) · [Release checklist](release-checklist.md) · [Human review sheet](human-review.md)

**Fee boundary.** The default uses an existing computer and no paid model service. Hardware, electricity and connectivity are outside this estimate. Cloud eligibility, capacity and allowances can change. Stay local whenever zero-fee operation cannot be confirmed.

## Local pilot

Follow the [Windows quick start](../README.md#run-locally-on-windows). One Uvicorn worker serves `frontend/out/` and `/api/v1` on loopback. Keep one database per business on persistent local disk. Leave `tests/fixtures/support-v1.json` at its repository path for the evaluator. Only the static export belongs in the public web root. Keep the repository, model cache, SQLite files and backups private.

Set variables in the server process environment before starting FastAPI. Use the same database path for staff creation, migration and backup. Never put secrets in browser settings, Git or logs.

**Upgrading from schema 5.** Take a [backup of all workspaces](#backup-and-rollback) before restarting FastAPI. Startup applies [migration 006](../backend/app/migrations/006_follow_up_offers.sql) to the default database and registered workspaces. It requires SQLite 3.35 or later for `DROP COLUMN`. The CLI can still restore encrypted version 5 snapshots to a fresh path. The new PDF splitting rules apply during upload. To separate prices in an existing PDF, upload it as a new version, check the preview and publish it.

| Variable | Use |
| --- | --- |
| `CITEHANDOFF_DB` | Absolute database path. Defaults to `backend/data/citehandoff.db`. |
| `CITEHANDOFF_WIDGET_ORIGINS` | Comma-separated parent origins including scheme and port. No paths or wildcards. The app's own origin is allowed by default. |
| `CITEHANDOFF_BUSINESS_TIMEZONE` and `CITEHANDOFF_BUSINESS_HOURS` | IANA zone and a JSON weekly schedule. Defaults are UTC and Monday–Friday 09:00–17:00. Omitted days are closed. Split overnight intervals at midnight. |
| `CITEHANDOFF_PREVIEW_SECRET` | Random secret of at least 32 bytes. Persist it to keep unconfirmed previews valid across restarts. Otherwise a new startup key invalidates them. |
| `CITEHANDOFF_BACKUP_KEY` | Separate Fernet key, required for backup and restore. Keep a recoverable copy outside the host, separate from snapshots. |
| `CITEHANDOFF_QWEN_PORT` | Leave unset for MiniLM selection. Set only when llama.cpp is listening on loopback. A failed configured selector causes a handoff. |

To test embedding, serve a separate test page from `http://127.0.0.1:5500`. Set these example values in the FastAPI terminal before starting it.

```powershell
$env:CITEHANDOFF_WIDGET_ORIGINS = "http://127.0.0.1:5500"
$env:CITEHANDOFF_BUSINESS_TIMEZONE = "Asia/Kolkata"
```

Place this line on the test page. For public use, replace the script origin with the app's HTTPS origin and allow the actual parent site's HTTPS origin on the server.

```html
<script defer src="http://127.0.0.1:8000/embed.js"></script>
```

## Business workspaces

The default business uses `CITEHANDOFF_DB`. The landing page's live chat and the script above use that business. Public signup creates a separate database for each new business. Publish an FAQ on **Sources**, copy the workspace ID and check **Open your live widget** before embedding. Replace `WORKSPACE_ID` with that 32-character ID in both examples below.

```html
<script defer src="http://127.0.0.1:8000/embed.js" data-workspace="WORKSPACE_ID"></script>
```

To add an operator, run this from `backend` with the original `CITEHANDOFF_DB` setting, an unused username and a unique password when prompted.

```powershell
.\.venv\Scripts\python.exe -m app.cli create-staff reviewer2 --role operator --workspace WORKSPACE_ID
```

Sign in at `/login/` as the operator and check a synthetic handoff from that widget. The workspace ID is public. The server checks staff tokens and roles separately. The time zone, business hours, embedding allowlist and local inference capacity are shared across this installation. The pricing region only selects currency and rates.

Before opening registration to the public, review disk capacity, signup throttling, allowed origins and the handling of account email addresses. The pilot validates email format only. It has no email ownership check, self-service password reset or billing.

### Account request handling

The account directory contains personal information. Protect it alongside the business databases, including on installations with only the default business. On startup the app adds the profile and deletion request tables to existing directories. The default business uses the directory key `default`. Its public widget still uses the original embed without a workspace ID.

The server records one pending deletion request per workspace and revokes every session of the requesting admin. The admin can sign in again to check progress. Other staff continue to work. No notification, automatic deletion or review console is included. Assign a trusted administrator to check `deletion_requests` in the private `directory.db` using read-only access. Match the workspace ID, requester’s staff ID, request ID and time before handling a request under the business’s review process. Preserve audit records and account for backups during review.

## Optional Qwen and full tests

From the repository root on Windows, run `.\backend\.venv\Scripts\python.exe -m playwright install chromium`. Follow [local passage selection](walkthrough.md#local-passage-selection) for the pinned llama.cpp CPU build and Qwen3-1.7B Q4_K_M weights. The suite starts and stops its own server if the port is unset. Set `CITEHANDOFF_LLAMA_SERVER` for a non-default executable path. To serve with Qwen, start the documented server separately, set `CITEHANDOFF_QWEN_PORT` to its port and restart FastAPI. Keep it private.

## Optional Oracle Always Free pilot

1. **Check the tenancy first.** Use an unupgraded [Oracle Free Tier account](https://www.oracle.com/cloud/free/faq/) with a free Linux image in its home region. Card verification may apply. Avoid trial-only resources and paid upgrades. Capacity can run out and idle instances can be reclaimed. Recheck the [Always Free allowances](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) and [outbound transfer pricing](https://www.oracle.com/cloud/price-list/) against all resources in the account.
2. **Size one Arm VM.** The planned `VM.Standard.A1.Flex` with 2 OCPUs and 8 GB RAM uses 1,488 OCPU-hours and 5,952 GB-hours over 31 days. The checked free allowances were 1,500 and 9,000 respectively. A 50 GB boot disk plus a 50 GB data volume uses 100 of 200 GB. Monitor total outbound traffic against the first 10 TB per month. Throttle requests and uploads. Stop before exhausting any allowance.
3. **Install the candidate.** Mount the data volume at `/srv/citehandoff-data`. Make it writable only by the service account and require that mount before startup. Use a clean checkout with Python 3.12, FTS5 and uv for Linux Arm64. Copy the matching locally built `frontend/out/` into that checkout. Run the following as the service account from the repository root. Create accounts only on a fresh database.

```bash
export CITEHANDOFF_DB=/srv/citehandoff-data/citehandoff.db
uv sync --project backend --locked --python 3.12 --no-dev
cd backend
.venv/bin/python -m app.cli prepare-search
.venv/bin/python -m app.cli migrate
.venv/bin/python -m app.cli create-staff owner --role admin
.venv/bin/python -m app.cli create-staff reviewer --role operator
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

4. **Serve over HTTPS.** Run the last command under a service manager with `backend` as the working directory and the same environment and mount. Start with MiniLM. Optional Qwen needs a native Arm64 llama.cpp build. Proxy the entire site to `127.0.0.1:8000`, preserve the host, forwarding and frame headers, and allow multipart overhead above the 5 MiB file limit. Expose HTTPS on 443, restrict SSH to the administrator and reserve port 80 for certificate validation and redirects. Keep app and model ports private.
5. **Avoid domain fees.** For an eligible public IP, use the [Let's Encrypt Certbot IP guide](https://letsencrypt.org/2026/03/11/shorter-certs-certbot) with the `shortlived` profile. Serve the challenge from the proxy, configure its certificate paths, automate renewal and reload the proxy after renewal. [IP certificates last 160 hours](https://letsencrypt.org/2026/01/15/6day-and-ip-general-availability.html). Verify renewal and a trusted HTTPS connection before accepting visitors. If any requirement fails, keep the pilot local.

## Backup and rollback

**Include the account directory in every backup.** The CLI below snapshots one database. Stop the service and other writers, then take an encrypted, off-host copy of `CITEHANDOFF_DB` and its entire adjacent `<database filename>.workspaces/` folder together, including any SQLite sidecar files. By default, `citehandoff.db.workspaces/directory.db` holds registration details, display names, workspace preferences and deletion requests. Each `<workspace_id>.db` holds that business's staff and support records. Keep the folder private and preserve its name relative to the database. Rehearse recovery to a fresh location, verify pending requests and make sure a restore cannot reactivate revoked sessions. On multi-business installations, sign into two different businesses and confirm each can see only its own sources and cases before resuming service.

Generate a Fernet key once and inject it through the server environment. The [local rehearsal](walkthrough.md#back-up-and-restore) includes a disposable-key example. A lost key makes encrypted snapshots unusable. Keep the current key for recovery.

From `backend` on Windows, with the intended database and key set, use unique paths for each run. On Linux use `.venv/bin/python` and Linux paths.

```powershell
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
.\.venv\Scripts\python.exe -m app.cli backup ".\backups\$stamp.enc"
.\.venv\Scripts\python.exe -m app.cli restore ".\backups\$stamp.enc" ".\data\recovery\$stamp.db"
```

Schedule **daily encrypted backups** to an existing off-host machine. Check that the transfer completed and rehearse a restore to an unused path. The CLI refuses to overwrite existing files. Keep restored plaintext on protected storage. Verify sources, an existing citation and an identical confirmed retry in a test conversation. It must return the original receipt without a duplicate.

If a release fails, stop accepting writes and preserve the failed database. Restore the last known-good build, matching export and compatible snapshot to a fresh path. Point `CITEHANDOFF_DB` at the recovered file. Reconcile leads and cases created after the snapshot before resuming traffic. Repeat the [host checks](release-checklist.md#target-host) and record the decision.
