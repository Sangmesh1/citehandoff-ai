"use client";

import { BookOpen, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, describe, isAbortError } from "@/lib/api";
import type { Citation, CitedPassage } from "@/lib/contracts";

export default function CitationPanel({ turn, citation, token, close }: {
  turn: string; citation: Citation; token: string; close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [source, setSource] = useState<CitedPassage | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const panel = dialog.current!;
    const controller = new AbortController();
    panel.showModal();
    api<CitedPassage>(`/chat/${turn}/passages/${citation.passage_id}`, {signal: controller.signal}, token)
      .then((data) => { if (!controller.signal.aborted) setSource(data); })
      .catch((reason) => {
        if (!controller.signal.aborted && !isAbortError(reason)) setError(describe(reason));
      });
    return () => { controller.abort(); panel.close(); };
  }, [turn, citation.passage_id, token]);

  return (
    <dialog className="citation-panel" aria-label="Source passage" ref={dialog} onCancel={close}>
      <div className="panel-heading">
        <h2><BookOpen size={18} /> Source [{citation.claim_no}]</h2>
        <button aria-label="Close source" onClick={close}><X size={20} /></button>
      </div>
      {error ? <p role="alert" className="error">{error}</p> : source ? (
        <>
          <h3>{source.title}</h3>
          <p>{source.section}</p>
          <blockquote>{source.body}</blockquote>
        </>
      ) : <p role="status">Checking source…</p>}
    </dialog>
  );
}
