"use client";

import { ChartNoAxesColumn, RefreshCw } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { api, describe, isAbortError } from "@/lib/api";
import type { UsageReport } from "@/lib/contracts";

function dateOffset(days: number) {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0,10);
}

function dollars(value: number | null) {
  if (value === null) return "Unavailable";
  if (value > 0 && value < 1) return "<$0.000001";
  return value === 0 ? "$0.00" : `$${(value / 1000000).toFixed(6)}`;
}

function Breakdown({data}: {data: UsageReport}) {
  const reasons = Object.entries(data.handoffs_by_reason);
  return (
    <>
      <div className="activity-line" aria-label="Business activity">
        <span><b>{data.conversations}</b> Conversations</span>
        <span><b>{reasons.reduce((sum, [,count]) => sum + count, 0)}</b> Handoffs</span>
        <span><b>{data.leads}</b> Leads</span>
        <span><b>{data.off_hours_leads}</b> Off-hours leads</span>
      </div>
      {reasons.length > 0 && <p className="reason-line">Handoffs by reason · {reasons.map(([code,count]) =>
        `${code.replaceAll("_", " ")} (${count})`).join(" · ")}</p>}
      <dl className="cost-grid">
        <div><dt>Live chat</dt><dd>{dollars(data.chat_cost_microusd)}</dd></div>
        <div><dt>Per conversation</dt><dd>{dollars(data.cost_per_conversation_microusd)}</dd></div>
        <div><dt>Source indexing</dt><dd>{dollars(data.index_cost_microusd)}</dd></div>
        <div><dt>Evaluations</dt><dd>{dollars(data.eval_cost_microusd)}</dd></div>
      </dl>
      {data.incomplete_calls > 0 && <p className="usage-warning" role="status">
        Missing usage or pricing for {data.incomplete_calls} calls. Affected costs are unavailable.
      </p>}
      {data.usage.length ? (
        <div className="usage-scroll">
          <table aria-label="Daily model usage">
            <thead><tr><th>UTC date</th><th>Model</th><th>Calls</th>
              <th>Input tokens</th><th>Output tokens</th><th>Cost (USD)</th></tr></thead>
            <tbody>{data.usage.map(row => (
              <tr key={row.date + row.model}>
                <td>{row.date}</td><td>{row.model}</td><td>{row.calls}</td>
                <td>{row.input_tokens ?? "Unavailable"}</td>
                <td>{row.output_tokens ?? "Unavailable"}</td>
                <td>{dollars(row.cost_microusd)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : <p className="report-empty">No model calls in this selection.</p>}
    </>
  );
}

export default function CostSummary({revision}: {revision: number}) {
  const [filters, setFilters] = useState(() => ({from:dateOffset(-6), to:dateOffset(1), model:""}));
  const [models, setModels] = useState(["all-MiniLM-L6-v2","Qwen3-1.7B"]);
  const [report, setReport] = useState<UsageReport | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({from:filters.from,to:filters.to});
    if (filters.model) params.set("model", filters.model);
    api<UsageReport>(`/metrics?${params}`, {signal: controller.signal}).then(data => {
      if (controller.signal.aborted) return;
      setReport(data);
      setError("");
      setModels(previous => [...new Set([...previous,...data.usage.map(row => row.model)])]);
    }).catch(reason => {
      if (!controller.signal.aborted && !isAbortError(reason)) setError(describe(reason));
    });
    return () => controller.abort();
  }, [filters, revision]);

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const from = String(form.get("from"));
    const to = String(form.get("to"));
    setReport(null);
    if (to <= from) {
      setError("Choose an end date after the start date.");
      return;
    }
    setError("");
    setFilters({from, to, model:String(form.get("model"))});
  }

  return (
    <section className="panel report-panel" aria-label="Usage and costs">
      <h2><ChartNoAxesColumn size={20}/> Usage and costs</h2>
      <p>USD · UTC dates · The model filter changes costs and calls. Activity counts include every model.</p>
      <form className="cost-filters" onSubmit={apply}>
        <label>From<input type="date" name="from" defaultValue={filters.from} required /></label>
        <label>To (exclusive)<input type="date" name="to" defaultValue={filters.to} required /></label>
        <label>Model<select name="model" defaultValue="">
          <option value="">All models</option>
          {models.map(name => <option key={name}>{name}</option>)}
        </select></label>
        <button className="primary"><RefreshCw size={15}/> Apply filters</button>
      </form>
      {error ? <p className="error" role="alert">{error}</p> : report ? <Breakdown data={report} /> :
        <p className="report-empty" role="status">Loading usage…</p>}
    </section>
  );
}
