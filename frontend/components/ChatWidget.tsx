"use client";

import { ArrowUp, Headphones, MailPlus, MessagesSquare, RotateCcw } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import { api, ApiError, describe } from "@/lib/api";
import type { Citation, Turn, Visitor } from "@/lib/contracts";
import CitationPanel from "./CitationPanel";
import LeadConfirmation from "./LeadConfirmation";

type Request = { message: string; request_id: string };
type Exchange = Request & { result: Turn };
const ESCALATE = "Talk to a person";
const subscribe = () => () => {};

function chatText(text: string) {
  // Contacts belong in the private review form, including while the chat request is pending.
  return text.replace(/[^\s@<>]+@[^\s@<>]+|(?<!\w)[+(]?\d(?:[ ().-]*\d){6,}(?!\w)/g, "[contact removed]");
}

export default function ChatWidget() {
  // A static export can appear before React is listening for the first keystroke.
  const ready = useSyncExternalStore(subscribe, () => true, () => false);
  const [history, setHistory] = useState<Exchange[]>([]);
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<Request | null>(null);
  const [failure, setFailure] = useState("");
  const [expired, setExpired] = useState(false);
  const [followUp, setFollowUp] = useState(false);
  const [source, setSource] = useState<{turn: string; citation: Citation; token: string} | null>(null);
  const visitor = useRef<Visitor | null>(null);
  const busy = useRef(false);
  const timeline = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const log = timeline.current!;
    log.scrollTop = log.scrollHeight;
    if (ready && !pending) input.current?.focus();
  }, [ready, pending, history, failure]);

  async function conversation() {
    visitor.current ??= await api<Visitor>("/conversations", {method:"POST", body:"{}"}, "");
    return visitor.current;
  }

  async function send(request: Request) {
    if (busy.current) return;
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
    if (message.trim() && !pending) send({message:chatText(message.trim()), request_id:crypto.randomUUID()});
  }

  function restart() {
    visitor.current = null;
    setFollowUp(false);
    setPending(null);
    setFailure("");
    setExpired(false);
    setHistory([]);
    setMessage("");
  }

  return (
    <main className="chat-widget">
      <header>
        <div className="chat-symbol"><MessagesSquare size={21} /></div>
        <h1>Support chat</h1>
        <button className="quiet" disabled={!ready || !!pending} onClick={() => send({
          message:ESCALATE, request_id:crypto.randomUUID(),
        })}><Headphones size={16} /> {ESCALATE}</button>
      </header>
      <div className="timeline" role="log" aria-label="Messages" ref={timeline}>
        <div className="bubble">Hi! What can I help you with? I’ll link the sources I use.</div>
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
        <button type="button" className="follow-up" disabled={!ready || !!pending} onClick={() => setFollowUp(true)}>
          <MailPlus size={15} /> Request follow-up
        </button>
        <form onSubmit={submit}>
          <input aria-label="Your question" placeholder="Ask a question…" maxLength={2000}
            ref={input} value={message} onChange={(event) => setMessage(event.target.value)} disabled={!ready || !!pending} />
          <button aria-label="Send message" disabled={!message.trim() || !!pending}><ArrowUp size={21}/></button>
        </form>
        <p>Powered by CiteHandoff AI</p>
      </footer>
      {source && <CitationPanel {...source} close={() => setSource(null)} />}
      {followUp && <LeadConfirmation conversation={conversation} close={() => setFollowUp(false)} restart={restart} />}
    </main>
  );
}
