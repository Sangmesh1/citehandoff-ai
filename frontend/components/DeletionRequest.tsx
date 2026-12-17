import { Clock3, ShieldAlert } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { api, describe, isAbortError } from "@/lib/api";
import type { Account, DeletionReceipt } from "@/lib/contracts";

const phrase = "DELETE WORKSPACE";

type Props = {
  account: Account;
  submitted: (receipt: DeletionReceipt) => void;
};

export default function DeletionRequest({ account, submitted }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    if (busy || data.get("phrase") !== phrase) return;
    setBusy(true);
    setError("");
    try {
      const receipt = await api<DeletionReceipt>("/account/delete-request", {
        method: "POST",
        body: JSON.stringify({ password: data.get("password"), confirmed: true }),
      });
      dialog.current?.close();
      submitted(receipt);
    } catch (problem) {
      setBusy(false);
      if (isAbortError(problem)) return;
      const password = form.querySelector<HTMLInputElement>("input[type=password]");
      if (password) password.value = "";
      setError(describe(problem));
    }
  }

  if (account.deletion_request) {
    const pending = account.deletion_request;
    return (
      <section className="panel pending">
        <h2><Clock3 size={20}/>Deletion pending review</h2>
        <p>Submitted {new Date(pending.requested_at).toLocaleString()}. Your workspace is still active.</p>
        <p>Request ID <code>{pending.request_id}</code></p>
      </section>
    );
  }
  if (account.role !== "admin") return null;
  return (
    <section className="panel danger-zone">
      <div>
        <h2><ShieldAlert size={20}/>Danger zone</h2>
        <p>Request deletion of your account and workspace. A person must review the request before any data is removed.</p>
      </div>
      <button className="request-delete" onClick={() => dialog.current?.showModal()}>
        Request deletion
      </button>
      <dialog ref={dialog} aria-labelledby="deletion-title" aria-describedby="deletion-warning"
        onCancel={event => { if (busy) event.preventDefault(); }}
        onClose={() => {
          dialog.current?.querySelector("form")?.reset();
          setConfirmed(false);
          setError("");
        }}>
        <form onSubmit={submit}>
          <h2 id="deletion-title">Request account and workspace deletion?</h2>
          <p id="deletion-warning">This submits a request for review and signs you out on all devices.
            Your workspace stays active while the request is pending.</p>
          <p>Workspace <code>{account.workspace_id}</code></p>
          <label htmlFor="current-password">Current password</label>
          <input id="current-password" type="password" autoComplete="current-password"
            name="password" required maxLength={1024} disabled={busy}/>
          <label htmlFor="delete-phrase">Type <strong>{phrase}</strong> to confirm</label>
          <input id="delete-phrase" name="phrase" autoComplete="off" spellCheck={false}
            onChange={event => setConfirmed(event.target.value === phrase)} required disabled={busy}/>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="settings-actions">
            <button type="button" disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button>
            <button className="submit-delete" disabled={busy || !confirmed}>
              {busy ? "Submitting…" : "Submit request"}
            </button>
          </div>
        </form>
      </dialog>
    </section>
  );
}
