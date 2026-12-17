"use client";

import { ArrowUp, ArrowUpRight, FileText, Headphones, MailPlus, MessagesSquare, RotateCcw, Sparkles, X } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import { api, ApiError, describe, isAbortError } from "@/lib/api";
import { redactContacts } from "@/lib/contacts";
import type { Citation, Turn, Visitor } from "@/lib/contracts";
import CitationPanel from "./CitationPanel";
import LeadConfirmation from "./LeadConfirmation";

type Request = { message: string; request_id: string };
type Exchange = Request & { result: Turn };
const ESCALATE = "Talk to a person";
const subscribe = () => () => {};

function SampleExchange() {
  const policy = useRef<HTMLDialogElement>(null);
  const quote = "You can return unused items within 30 days of delivery for a full refund.";
  return (
    <div className="sample">
      <div className="bubble outgoing">What’s your return policy?</div>
      <div className="bubble">
        {quote} <button className="reference" aria-label="View sample citation 1" onClick={() => policy.current?.showModal()}>1</button>
        <button className="sample-source" onClick={() => policy.current?.showModal()}>
          <FileText size={15}/> Returns policy <ArrowUpRight size={14}/>
        </button>
      </div>
      <dialog className="citation-panel" ref={policy} aria-label="Example source">
        <div className="panel-heading"><b>Returns policy · Sample source</b>
          <button aria-label="Close example" onClick={() => policy.current?.close()}><X size={18}/></button>
        </div>
        <blockquote>{quote}</blockquote>
        <p>This fictional store illustrates a citation. Live chat uses the published sources for this site.</p>
      </dialog>
    </div>
  );
}

export default function ChatWidget({ showcase = false }: { showcase?: boolean }) {
  // A static export can appear before React is listening for the first keystroke.
  const ready = useSyncExternalStore(subscribe, () => true, () => false);
  const [history, setHistory] = useState<Exchange[]>([]);
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<Request | null>(null);
  const [failure, setFailure] = useState("");
  const [expired, setExpired] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const [followUp, setFollowUp] = useState(false);
  const [source, setSource] = useState<{turn: string; citation: Citation; token: string} | null>(null);
  const visitor = useRef<Visitor | null>(null);
  const interrupted = useRef<Request | null>(null);
  const busy = useRef(false);
  const timeline = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const log = timeline.current;
    if (!log) return;
    log.scrollTop = log.scrollHeight;
    if (ready && !pending && (!showcase || history.length)) input.current?.focus({preventScroll:true});
  }, [ready, pending, history, failure, showcase]);

  async function conversation() {
    const workspace = showcase ? null : new URLSearchParams(window.location.search).get("workspace");
    try {
      visitor.current ??= await api<Visitor>("/conversations", {
        method:"POST", body:"{}",
        headers:workspace === null ? {} : {"X-CiteHandoff-Workspace":workspace},
      }, "");
    } catch (error) {
      // The same first request can come from the composer or the follow-up form.
      if (error instanceof ApiError && error.status === 404) {
        setPending(null);
        setFollowUp(false);
        setUnavailable(true);
      }
      throw error;
    }
    return visitor.current;
  }

  async function send(next: Request) {
    if (busy.current) return;
    // A cancelled response may already have committed a case. Resend the same ID.
    const request = interrupted.current?.message === next.message ? interrupted.current : next;
    interrupted.current = null;
    busy.current = true;
    setPending(request);
    setFailure("");
    setMessage("");
    try {
      const {conversation_id, token} = await conversation();
      const result = await api<Turn>("/chat", {
        method:"POST", body:JSON.stringify({conversation_id, ...request}),
      }, token);
      setHistory((current) => [...current, {...request, result}]);
      if (result.proposed_tool === "prepare_lead") setFollowUp(true);
      setPending(null);
    } catch (problem) {
      if (isAbortError(problem)) {
        interrupted.current = request;
        setPending(null);
        setMessage(request.message);
        return;
      }
      if (problem instanceof ApiError && problem.status === 401) setExpired(true);
      if (problem instanceof ApiError && [409, 422].includes(problem.status)) {
        setMessage(request.message);
        setPending(null);
      }
      setFailure(describe(problem));
    } finally {
      busy.current = false;
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // Mask before creating the pending bubble, retry state or network payload.
    if (message.trim() && !pending) send({message:redactContacts(message.trim()), request_id:crypto.randomUUID()});
  }

  function restart() {
    visitor.current = null;
    interrupted.current = null;
    setFollowUp(false);
    setPending(null);
    setFailure("");
    setExpired(false);
    setHistory([]);
    setMessage("");
  }

  const sample = showcase && !history.length && !pending;
  const Frame = showcase ? "section" : "main";
  if (unavailable) return (
    <Frame className={showcase ? "chat-widget showcase" : "chat-widget"} aria-label="Support chat">
      <div className="timeline" role="alert">
        <h2>Workspace unavailable</h2>
        <p>This chat is unavailable. Please contact the business directly for help.</p>
      </div>
    </Frame>
  );
  return (
    <Frame className={showcase ? "chat-widget showcase" : "chat-widget"} aria-label="Support chat">
      <header>
        <div className="chat-symbol">{showcase ? <Sparkles size={21}/> : <MessagesSquare size={21} />}</div>
        {showcase ? <div className="assistant-title"><strong>Support assistant</strong>
          <small><i/>{sample ? "Example chat" : "Live chat"}</small></div> : <h1>Support chat</h1>}
        <button className="quiet" disabled={!ready || !!pending} onClick={() => send({
          message:ESCALATE, request_id:crypto.randomUUID(),
        })}><Headphones size={16} /> {ESCALATE}</button>
      </header>
      <div className="timeline" role="log" aria-label="Messages" ref={timeline}>
        {sample ? <SampleExchange/> : <div className="bubble">Hi! What can I help you with? I’ll link the sources I use.</div>}
        {history.map(({message, result}) => (
          <div key={result.turn_id} className="exchange">
            <div className="bubble outgoing">{message}</div>
            <div className="bubble">
              {result.outcome === "answer" ? result.citations.map((citation) => (
                <span key={citation.claim_no}>{citation.quote} <button className="reference"
                  aria-label={`Open source ${citation.claim_no}`}
                  onClick={() => setSource({turn:result.turn_id, citation, token:visitor.current!.token})}>
                  [{citation.claim_no}]
                </button>{" "}</span>
              )) : result.reply}
              {result.handoff_id && <small>Case #{result.handoff_id.slice(0, 8)}</small>}
            </div>
          </div>
        ))}
        {pending && <div className="bubble outgoing">{pending.message}</div>}
        {pending && !failure && <p role="status">Working on your request…</p>}
        {failure && <div className="error" role="alert">{failure}
          {expired ? <button onClick={restart}>Start a new chat</button> : pending &&
            <button onClick={() => send(pending)}><RotateCcw size={14} /> Retry</button>}
        </div>}
      </div>
      <footer>
        {!sample && <button type="button" className="follow-up" disabled={!ready || !!pending} onClick={() => setFollowUp(true)}>
          <MailPlus size={15} /> Request follow-up
        </button>}
        <form onSubmit={submit}>
          <input aria-label="Your question" placeholder="Ask a question…" maxLength={2000}
            ref={input} value={message} onChange={(event) => setMessage(event.target.value)} disabled={!ready || !!pending} />
          <button aria-label="Send message" disabled={!message.trim() || !!pending}><ArrowUp size={21}/></button>
        </form>
        {!showcase && <p>Powered by CiteHandoff AI</p>}
      </footer>
      {source && <CitationPanel {...source} close={() => setSource(null)} />}
      {followUp && <LeadConfirmation conversation={conversation} close={() => setFollowUp(false)} restart={restart} />}
    </Frame>
  );
}
