"use client";

import { ArrowRight, Check, CircleCheck, Mail, MailPlus, Phone, RotateCcw } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError, describe, isAbortError } from "@/lib/api";
import type { LeadFields, LeadPreview, LeadReceipt, Visitor } from "@/lib/contracts";

type Props = {
  conversation: () => Promise<Visitor>;
  close: () => void;
  restart: () => void;
};

const empty: LeadFields = { contact_method: "email", contact_value: "", request: "" };

export default function LeadConfirmation({ conversation, close, restart }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [key] = useState(() => crypto.randomUUID());
  const [draft, setDraft] = useState(empty);
  const [review, setReview] = useState<LeadPreview | null>(null);
  const [receipt, setReceipt] = useState<LeadReceipt | null>(null);
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(false);
  const [expired, setExpired] = useState(false);
  const [error, setError] = useState("");
  const email = draft.contact_method === "email";
  const headers = { "Idempotency-Key": key };

  useEffect(() => {
    const panel = dialog.current!;
    panel.showModal();
    return () => panel.close();
  }, []);

  function edit() {
    setReview(null);
    setRetry(false);
    setError("");
  }

  async function preview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || review) return;
    setBusy(true);
    setError("");
    try {
      const {conversation_id, token} = await conversation();
      const result = await api<LeadPreview>("/leads/preview", {
        method: "POST", headers, signal: AbortSignal.timeout(15000),
        body: JSON.stringify({conversation_id, ...draft}),
      }, token);
      setReview(result);
      setDraft({contact_method: result.contact_method, contact_value: result.contact_value, request: result.request});
    } catch (problem) {
      if (isAbortError(problem)) return;
      if (problem instanceof ApiError && problem.status === 401) setExpired(true);
      setError(problem instanceof ApiError && problem.status === 422
        ? `Check the ${email ? "email address" : "phone number"} and request, then try again.`
        : describe(problem));
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (!review || busy) return;
    setBusy(true);
    setError("");
    try {
      const {conversation_id, token} = await conversation();
      const result = await api<LeadReceipt>("/leads", {
        method: "POST", headers, signal: AbortSignal.timeout(15000),
        body: JSON.stringify({conversation_id, ...review, confirmed: true}),
      }, token);
      if (result?.status !== "saved" || !result.lead_id) throw new Error("Missing receipt");
      setReceipt(result);
      setReview(null);
      setDraft(empty);
    } catch (problem) {
      if (isAbortError(problem)) return;
      if (problem instanceof ApiError && problem.status === 422) {
        edit();
        setError("The review has expired or changed. Please review your details again.");
      } else if (problem instanceof ApiError && problem.status === 401) {
        setExpired(true);
        setError("Your chat session has expired.");
      } else if (problem instanceof ApiError && problem.status === 409) {
        setError(problem.message);
        setRetry(false);
      } else {
        // Keep the reviewed fields, signature and key together across uncertain writes.
        setRetry(true);
        setError("We couldn't verify the save. Retry to check the same request.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog ref={dialog} className="lead-dialog" aria-label="Follow-up request"
      onCancel={(event) => { event.preventDefault(); if (!busy) close(); }}>
      {receipt ? (
        <div className="lead-receipt" role="status">
          <CircleCheck size={38} />
          <h2>Request saved</h2>
          <p>Support can now see your follow-up request.</p>
          <strong>Reference #{receipt.lead_id.slice(0, 8)}</strong>
          <button className="primary" onClick={close}>Done</button>
        </div>
      ) : (
        <>
          <div className="panel-heading">
            <h2 aria-live="polite" aria-atomic="true"><MailPlus size={19} />{review ? "Review request" : "Request follow-up"}</h2>
            <button className="quiet" disabled={busy} onClick={close}>{retry ? "Close" : "Cancel"}</button>
          </div>
          {error && <p className="error" role="alert">{error}</p>}
          {expired ? (
            <button className="primary" onClick={restart}>Start a new chat</button>
          ) : review ? (
            <>
              <p>Confirm to share these details with the support team.</p>
              <dl>
                <dt>{review.contact_method === "email" ? "Email address" : "Phone number"}</dt>
                <dd>{review.contact_value}</dd>
                <dt>Your request</dt>
                <dd>{review.request}</dd>
              </dl>
              <div className="lead-actions">
                {!retry && <button disabled={busy} onClick={edit}>Edit</button>}
                <button className="primary" disabled={busy} onClick={confirm}>
                  {busy ? "Checking…" : retry ? <><RotateCcw size={16} /> Retry</> : <><Check size={17} /> Confirm and save</>}
                </button>
              </div>
            </>
          ) : (
            <form onSubmit={preview}>
              <p>How should support contact you?</p>
              <div className="switch" role="group" aria-label="Contact method">
                <button type="button" disabled={busy} aria-pressed={email}
                  onClick={() => !email && setDraft({...draft, contact_method:"email", contact_value:""})}>
                  <Mail size={15} /> Email
                </button>
                <button type="button" disabled={busy} aria-pressed={!email}
                  onClick={() => email && setDraft({...draft, contact_method:"phone", contact_value:""})}>
                  <Phone size={15} /> Phone
                </button>
              </div>
              <label htmlFor="lead-contact">{email ? "Email address" : "Phone number"}</label>
              <input id="lead-contact" type={email ? "email" : "tel"} required maxLength={254}
                disabled={busy} value={draft.contact_value} autoComplete="off"
                placeholder={email ? "you@example.com" : "Include the country code"}
                onChange={(event) => setDraft({...draft, contact_value:event.target.value})} />
              <label htmlFor="lead-request">Your request</label>
              <textarea id="lead-request" required maxLength={2000} rows={3} disabled={busy}
                placeholder="What would you like to discuss?" value={draft.request}
                onChange={(event) => setDraft({...draft, request:event.target.value})} />
              <p className="lead-hint">You’ll review your details before anything is saved.</p>
              <button className="primary" disabled={busy || !draft.request.trim() || !draft.contact_value.trim()}>
                {busy ? "Checking…" : "Review request"} <ArrowRight size={16} />
              </button>
            </form>
          )}
        </>
      )}
    </dialog>
  );
}
