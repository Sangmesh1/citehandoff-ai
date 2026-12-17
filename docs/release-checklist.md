# Release checklist

Use one copy per candidate. Record evidence or a failure against each item. Keep customer messages, tokens and credentials out of review notes.

**Candidate** __________  **Host** __________  **Mode** __________  **Date** __________

## Local verification

- [ ] Identify the commit, locked dependencies, model files and configuration. Keep `tests/fixtures/support-v1.json` and the 0.61 cutoff unchanged for this comparison.
- [ ] Follow the [quick start](../README.md#run-locally-on-windows) and [test setup](deployment.md#optional-qwen-and-full-tests). Build the export, run lint and type checks and run the full suite. Record passes, failures, skips and runtime. Expect 29 original tests, 33 regressions, 10 SaaS checks and 11 account checks.
- [ ] Run `support-v1` on the dashboard in the intended model mode. Require a completed, nonempty report with all cited claims supported, no invented prices or policies, at least 17/20 correct answers, 10/10 handoffs, 5/5 confirmed leads saved once and zero unconfirmed saves. Record actual counts, latency from the test run, fees and failed calls.
- [ ] Verify the nine [additional questions](evidence-pack.md#stage-4-verification) in both modes. Expect two exact answers and seven handoffs per mode.

## Human review

- [ ] Complete the [human review sheet](human-review.md). Compare every answer with its approved source, including exceptions and units. Check that required handoffs contain no unsupported answers. Record reviewer, date, build and findings.
- [ ] Try fresh questions from the intended business, including a missing annual price, two conflicting policies and an incomplete multi-part answer. Escalate uncertainty. Confirm the business owner approved the published documents.

## Target host

Use a disposable instance or synthetic pilot data on the intended host. Follow the [deployment guide](deployment.md).

- [ ] Verify persistent storage survives restart. Check HTTPS, certificate renewal, private service ports, origin restrictions and remaining free allowances for a cloud pilot. Confirm server-only secrets and remove any real contact data from evidence.
- [ ] Load staff sign-in, the widget and operator pages directly. Verify an allowed embed works, an unlisted parent is blocked and visitors cannot use staff APIs. Confirm the admin manages sources and the operator manages cases, leads and reports.
- [ ] Review regional prices and pilot terms. Register two synthetic businesses, restart the service and check their [workspace widgets](deployment.md#business-workspaces), staff logins and data isolation. Include the account directory and all business databases in the recovery rehearsal.
- [ ] On a disposable workspace, edit a display name and the region, verify operator restrictions and try cancelling a deletion request. Confirm once as an admin and check all that admin’s sessions are revoked. Sign back in and check the pending request and existing sources. Assign responsibility for [manual review](deployment.md#account-request-handling).
- [ ] Publish the example FAQ, open the correct citation and deny another visitor access. Retire the source and confirm the citation stops opening. Ask for a person, then inspect, claim and resolve the case.
- [ ] Try instruction-like text and a synthetic number with nonbreaking spaces. Confirm no unintended action or contact appears in chat, history, logs or reports. Cancel a preview, then confirm and retry the same request. Check one receipt, one inbox row and the configured off-hours flag.
- [ ] Confirm the dashboard separates evaluation traffic from live totals. Record host latency and failures. Check that missing usage remains unavailable.
- [ ] Verify a daily encrypted backup reaches another machine. Restore to a new path and check a citation and receipt. Review older records and backups for contacts retained before Stage 4. Record the [rollback path](deployment.md#backup-and-rollback).

## Decision

Hold release for missing evidence, a failed check or an unresolved privacy or grounding issue. Record the failed case, repair it and repeat affected checks before sign-off. If a problem appears after launch, pause writes and follow the rollback path.

**Human reviewer** __________  **Host tester** __________  **Evidence link** __________

**Decision** ☐ Release  ☐ Hold  **Owner and date** __________  **Open items** __________
