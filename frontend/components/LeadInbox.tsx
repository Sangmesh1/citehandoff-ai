"use client";

import { Clock3, Inbox, Mail, Moon, Phone, RefreshCw } from "lucide-react";
import { useEffect, useReducer, useState } from "react";
import { api, describe, isAbortError } from "@/lib/api";
import type { LeadList } from "@/lib/contracts";

const filters = { all: "All requests", true: "Off-hours", false: "Business hours" };
type Filter = keyof typeof filters;
const time = new Intl.DateTimeFormat(undefined, {
  month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short",
});

export default function LeadInbox() {
  const [filter, setFilter] = useState<Filter>("all");
  const [list, setList] = useState<LeadList | null>(null);
  const [error, setError] = useState("");
  const [refreshId, refresh] = useReducer((id: number) => id + 1, 0);
  const [cursor, setCursor] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams();
    if (filter !== "all") params.set("off_hours", filter);
    if (cursor) params.set("cursor", cursor);
    api<LeadList>(`/leads?${params}`, {signal: controller.signal}).then((page) => {
      if (controller.signal.aborted) return;
      setList((previous) => cursor && previous
        ? {items: [...previous.items, ...page.items], next_cursor: page.next_cursor}
        : page);
      setError("");
    }).catch((reason) => {
      if (!controller.signal.aborted && !isAbortError(reason)) setError(describe(reason));
    });
    return () => controller.abort();
  }, [filter, cursor, refreshId]);

  function show(next: Filter) {
    setFilter(next);
    setList(null);
    setError("");
    setCursor(null);
    refresh();
  }

  return (
    <main className="dashboard">
      <div className="panel-heading">
        <h1>Lead inbox</h1>
        <button className="quiet" onClick={() => show(filter)}><RefreshCw size={16} /> Refresh</button>
      </div>
      <p>Confirmed follow-up requests, newest first. Times are shown in your local time zone.</p>
      <div className="switch inbox-filters" role="group" aria-label="Filter by business hours">
        {(Object.keys(filters) as Filter[]).map((key) => (
          <button key={key} aria-pressed={filter === key} onClick={() => show(key)}>{filters[key]}</button>
        ))}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <section className="panel inbox" aria-label="Confirmed requests">
        {!list && !error && <p className="case-empty" role="status">Loading requests…</p>}
        {list?.items.length === 0 && (
          <div className="inbox-empty">
            <Inbox size={32} />
            <h2>{filter === "all" ? "No confirmed requests yet" : "No matching requests"}</h2>
            <p>{filter === "all" ? "Requests will appear here after a visitor confirms." : "Try another hours filter."}</p>
          </div>
        )}
        {list?.items.map((lead) => (
          <article key={lead.lead_id} className="lead-row">
            <div className="lead-contact">
              <span>{lead.contact_method === "email" ? <Mail size={19} /> : <Phone size={19} />}</span>
              <div>
                <small>{lead.contact_method === "email" ? "Email" : "Phone"} · #{lead.lead_id.slice(0,8)}</small>
                <h2>{lead.contact_value}</h2>
              </div>
            </div>
            <p>{lead.request}</p>
            <div className="lead-time">
              {lead.off_hours ? (
                <span className="badge case-open"><Moon size={13}/> Off-hours</span>
              ) : (
                <span className="badge case-resolved"><Clock3 size={13}/> Business hours</span>
              )}
              <time dateTime={lead.created_at}>{time.format(new Date(lead.created_at))}</time>
            </div>
          </article>
        ))}
        {list?.next_cursor && <button className="quiet more" disabled={cursor === list.next_cursor}
          onClick={() => setCursor(list.next_cursor)}>Load more</button>}
      </section>
    </main>
  );
}
