"use client";

import { BookOpen, Check, ChevronRight, Inbox, LogOut, MessagesSquare, RefreshCw, UserCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useReducer, useState, type FormEvent } from "react";
import { api, describe } from "@/lib/api";
import type { CaseDetail, CaseList, Status } from "@/lib/contracts";
import { setSession, useSession } from "@/lib/session";

const states = {open:"Open", in_progress:"In progress", resolved:"Resolved"};
const reasons: Record<string,string> = {
  requested:"Person requested", ambiguous:"More detail needed", missing:"Missing evidence",
  stale:"Withdrawn source", conflict:"Conflicting evidence", low_confidence:"Low confidence",
  citation_failed:"Citation check failed", dependency_failed:"Service unavailable",
};

function CaseReview({id, operator, refresh, changed}: {
  id: string; operator: string; refresh: () => void; changed: (status: Status) => void;
}) {
  const [item, setItem] = useState<CaseDetail | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api<CaseDetail>(`/handoffs/${id}`, {signal:controller.signal}).then(setItem)
      .catch((reason) => { if (!controller.signal.aborted) setError(describe(reason)); });
    return () => controller.abort();
  }, [id]);

  async function update(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!item || busy) return;
    const status = item.status === "open" ? "in_progress" : "resolved";
    setBusy(true);
    setError("");
    try {
      await api(`/handoffs/${id}`, {
        method:"PATCH",
        body:JSON.stringify({expected_status:item.status, status, resolution:status === "resolved" ? note.trim() : null}),
      });
      changed(status);
    } catch (problem) {
      setError(describe(problem));
      refresh();
    } finally {
      setBusy(false);
    }
  }

  if (!item) return <p className="case-empty" role="status">{error || "Loading case…"}</p>;
  return (
    <section className="panel case-review" aria-label="Case details">
      <div className="panel-heading">
        <div><h2>Case #{id.slice(0,8)}</h2><p>{reasons[item.reason]}</p></div>
        <span className={`badge case-${item.status}`}>{states[item.status]}</span>
      </div>
      <section className="transcript">
        <h3><MessagesSquare size={18}/> Conversation</h3>
        {item.history.map((exchange, index) => (
          <div key={index}>
            <p><b>Visitor</b>{exchange.question}</p>
            <p><b>Assistant</b>{exchange.reply}</p>
          </div>
        ))}
      </section>
      <section className="case-evidence">
        <h3><BookOpen size={18}/> Retrieved evidence ({item.hits.length})</h3>
        {item.hits.length === 0 && <p>No passages were retrieved for this request.</p>}
        {item.hits.map((hit) => (
          <details key={hit.passage_id}>
            <summary><ChevronRight size={16}/>{hit.section} · Passage {hit.passage_id}</summary>
            <p>{hit.body}</p>
          </details>
        ))}
      </section>
      <form onSubmit={update}>
        {error && <p className="error" role="alert">{error}</p>}
        {item.status === "open" ? (
          <button className="primary" disabled={busy}><UserCheck size={17}/> Claim case</button>
        ) : item.status === "resolved" ? (
          <><h3><Check size={18}/> Resolution</h3><p className="resolution">{item.resolution}</p></>
        ) : item.assignee_id !== operator ? (
          <p>Another operator is handling this case.</p>
        ) : (
          <>
            <label htmlFor="resolution">Resolution note</label>
            <textarea id="resolution" value={note} required maxLength={4000} rows={3}
              placeholder="Record the outcome and any gaps in the sources."
              onChange={(event) => setNote(event.target.value)} />
            <button className="primary" disabled={busy || !note.trim()}><Check size={17}/> Resolve case</button>
          </>
        )}
      </form>
    </section>
  );
}

export default function HandoffQueue() {
  const staff = useSession();
  const router = useRouter();
  const [status, setStatus] = useState<Status>("open");
  const [list, setList] = useState<CaseList | null>(null);
  const [pages, setPages] = useState(1);
  const [selected, select] = useState("");
  const [error, setError] = useState("");
  const [revision, refresh] = useReducer((v: number) => v+1, 0);

  useEffect(() => {
    if (staff?.role !== "operator") {
      router.replace("/");
      return;
    }
    const controller = new AbortController();
    async function load() {
      const result: CaseList = {items:[],next_cursor:null};
      for (let i=0; i<pages; i++) {
        const params = new URLSearchParams({status});
        if (result.next_cursor) params.set("cursor", result.next_cursor);
        const page = await api<CaseList>(`/handoffs?${params}`, {signal:controller.signal});
        result.items.push(...page.items);
        result.next_cursor = page.next_cursor;
        if (!page.next_cursor) break;
      }
      if (!controller.signal.aborted) {
        setList(result);
        setError("");
      }
    }
    load().catch((reason) => { if (!controller.signal.aborted) setError(describe(reason)); });
    const interval = window.setInterval(refresh, 15000);
    return () => { controller.abort(); window.clearInterval(interval); };
  }, [staff, router, status, revision, pages]);

  if (staff?.role !== "operator") return null;
  const current = list?.items.find((item) => item.id === selected) ?? list?.items[0];

  function show(next: Status, id = "") {
    setStatus(next);
    setPages(id ? pages : 1);
    select(id);
    setList(null);
    refresh();
  }

  async function logout() {
    try {
      await api("/sessions/current", {method:"DELETE"});
      setSession(null);
    } catch (reason) {
      setError(describe(reason));
    }
  }

  return (
    <div className="workspace">
      <header>
        <span className="account">{staff.username}<span>Operator</span></span>
        <button className="quiet" onClick={logout}><LogOut size={17}/> Sign out</button>
      </header>
      <main className="dashboard">
        <div className="panel-heading">
          <h1>Handoffs</h1>
          <button className="quiet" onClick={refresh}><RefreshCw size={16}/> Refresh</button>
        </div>
        <p>Review the conversation and its sources before resolving a request.</p>
        {error && <p role="alert" className="error">{error}</p>}
        <div className="columns">
          <section className="panel queue" aria-label="Handoff queue">
            <div className="switch">
              {(Object.keys(states) as Status[]).map((value) => (
                <button key={value} aria-pressed={status===value} onClick={() => show(value)}>{states[value]}</button>
              ))}
            </div>
            {list?.items.map((item) => (
              <button key={item.id} className="case-item" aria-pressed={current?.id === item.id}
                onClick={() => select(item.id)}>
                <div><strong>{reasons[item.reason]}</strong>
                  <small>#{item.id.slice(0,8)}{item.assignee_id===staff.staff_id && " · Assigned to you"}</small>
                </div>
                <ChevronRight size={17}/>
              </button>
            ))}
            {!current && <p className="case-empty">{list ? "No cases in this queue." : "Loading cases…"}</p>}
            {list?.next_cursor && <button className="quiet more" onClick={() => setPages(pages+1)}>Load more</button>}
          </section>
          {current ? (
            <CaseReview key={current.id+current.status} id={current.id} operator={staff.staff_id} refresh={refresh}
              changed={(next) => show(next, current.id)} />
          ) : (
            <div className="panel placeholder">
              <div><Inbox size={37} /></div>
              <h3>{list ? "No cases to review" : "Checking the queue…"}</h3>
              <p>Choose a queue to inspect the conversation and supporting evidence.</p>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
