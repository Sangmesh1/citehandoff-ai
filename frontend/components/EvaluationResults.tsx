"use client";

import { BookOpenCheck, CircleCheck, FlaskConical, Headphones, Play, Quote, UserCheck } from "lucide-react";
import { useEffect, useReducer, useState } from "react";
import { api, describe, isAbortError } from "@/lib/api";
import type { Evaluation, Runs, RunStatus } from "@/lib/contracts";
import CostSummary from "./CostSummary";

export function DashboardReports() {
  const [revision, refresh] = useReducer((n: number) => n + 1, 0);
  return <><EvaluationResults onFinish={refresh} /><CostSummary revision={revision} /></>;
}

function Scores({ result }: { result: Evaluation }) {
  const metrics = result.metrics;
  if (!metrics) return null;
  const {citation_support: citations, handoff_recall: handoffs,
    answer_resolution: answers, lead_integrity: leads} = metrics;
  const cards = [
    {name:"Citation support", icon:Quote, score:citations.supported, total:citations.claims, rate:citations.rate, goal:1, unit:"claims"},
    {name:"Handoff recall", icon:Headphones, score:handoffs.routed, total:handoffs.required, rate:handoffs.rate, goal:1, unit:"required"},
    {name:"Answer resolution", icon:BookOpenCheck, score:answers.correct, total:answers.answerable, rate:answers.rate, goal:0.85, unit:"questions"},
    {name:"Lead integrity", icon:UserCheck, score:leads.saved_once, total:leads.confirmed, rate:leads.rate, goal:1, unit:"confirmed"},
  ];
  return (
    <>
      <div className="score-grid">
        {cards.map(({name, icon: Icon, score, total, rate, goal, unit}) => (
          <article key={name} className={rate === null ? "no-sample" : rate < goal ||
            (unit === "confirmed" && leads.unconfirmed_saves > 0) ? "below-goal" : ""}>
            <h3><Icon size={17} />{name}</h3>
            <strong>{rate === null ? "Unavailable" : `${Math.round(rate * 1000) / 10}%`}</strong>
            <span>{score} / {total} {unit}</span>
            {rate !== null && <progress aria-label={name} max="1" value={rate} />}
            <small>Target {goal * 100}%</small>
          </article>
        ))}
      </div>
      <p className="score-note">Unconfirmed saves <b>{leads.unconfirmed_saves}</b>
        {result.failures.length === 0 && cards.every(c => c.total > 0) && leads.unconfirmed_saves === 0 &&
          <span><CircleCheck size={15}/> No case failures</span>}
      </p>
      {result.failures.length > 0 && <details className="failure-list" open>
        <summary>Cases to review ({result.failures.length})</summary>
        <ul>{result.failures.map(item => <li key={item.case_id}>
          <b>{item.case_id}</b> {item.code.replaceAll("_"," ")}
        </li>)}</ul>
      </details>}
    </>
  );
}

export default function EvaluationResults({onFinish}: {onFinish: () => void}) {
  const [history, setHistory] = useState<Runs | null>(null);
  const [id, select] = useState("");
  const [report, setReport] = useState<Evaluation | null>(null);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);
  const [revision, refresh] = useReducer((n: number) => n + 1, 0);
  const current = id || history?.items[0]?.run_id;
  const visible = report?.run_id === current ? report : null;
  const active = history?.items.find(run => ["queued","running"].includes(run.status));

  useEffect(() => {
    const controller = new AbortController();
    api<Runs>("/evals/runs", {signal: controller.signal})
      .then(list => { if (!controller.signal.aborted) setHistory(list); })
      .catch(reason => {
        if (!controller.signal.aborted && !isAbortError(reason)) setError(describe(reason));
      });
    return () => controller.abort();
  }, [revision]);

  useEffect(() => {
    if (!current) return;
    const controller = new AbortController();
    let timer: number | undefined;
    async function poll() {
      try {
        const next = await api<Evaluation>(`/evals/runs/${current}`, {signal:controller.signal});
        if (controller.signal.aborted) return;
        setReport(next);
        setError("");
        if (next.status === "queued" || next.status === "running") {
          timer = window.setTimeout(poll, 1200);
        } else {
          setHistory(old => old && ({...old, items:old.items.map(r =>
            r.run_id === current ? {...r,status:next.status} : r)}));
          onFinish();
        }
      } catch (reason) {
        if (!controller.signal.aborted && !isAbortError(reason)) setError(describe(reason));
      }
    }
    poll();
    return () => {controller.abort(); window.clearTimeout(timer);};
  }, [current, revision, onFinish]);

  async function start() {
    setStarting(true);
    setError("");
    try {
      const queued = await api<{run_id:string;status:RunStatus}>("/evals/runs", {
        method:"POST", body:JSON.stringify({suite:"support-v1"}),
      });
      select(queued.run_id);
      setReport({...queued, error_code:null, failures:[], metrics:null});
      refresh();
    } catch (reason) {
      if (isAbortError(reason)) return;
      setError(describe(reason));
      select("");
      refresh();
    } finally {
      setStarting(false);
    }
  }

  async function more() {
    try {
      const page = await api<Runs>(`/evals/runs?cursor=${history?.next_cursor}`);
      setHistory(old => old && ({items:[...old.items, ...page.items],next_cursor:page.next_cursor}));
    } catch (reason) {
      if (!isAbortError(reason)) setError(describe(reason));
    }
  }

  const running = starting || !!active || visible?.status === "running" || visible?.status === "queued";
  return (
    <section className="panel report-panel" aria-label="Evaluation results">
      <div className="panel-heading">
        <div><h2><FlaskConical size={20}/> Evaluation results</h2>
          <p>support-v1 · 39 cases · Isolated test database</p></div>
        <button className="primary" disabled={running || !history} onClick={start}>
          <Play size={15}/>{running ? "Evaluating…" : "Run evaluation"}
        </button>
      </div>
      {!!history?.items.length && <div className="run-picker">
        <label htmlFor="evaluation">Run</label>
        <select id="evaluation" value={current} disabled={running} onChange={e => select(e.target.value)}>
          {history.items.map(run => <option key={run.run_id} value={run.run_id}>
            {new Date(run.created_at).toLocaleString()} · {run.model} · #{run.run_id.slice(0,8)}
          </option>)}
        </select>
        {history.next_cursor && <button className="quiet" disabled={running} onClick={more}>Load older runs</button>}
        {visible && <span className={`badge run-${visible.status}`}>{visible.status}</span>}
      </div>}
      {error && <div className="error" role="alert">{error} <button onClick={refresh}>Reload</button></div>}
      {!history?.items.length && !running && !error && <p className="report-empty" role="status">
        {history ? "No evaluation runs yet. Run the suite to measure support quality." : "Loading runs…"}
      </p>}
      {running && <p className="report-empty" role="status">Checking the frozen cases. Results will appear here.</p>}
      {!running && visible?.status === "failed" && <p className="error" role="alert">
        Evaluation failed · {visible.error_code?.replaceAll("_"," ")}
      </p>}
      {!running && visible?.status === "completed" && <Scores result={visible}/>}
    </section>
  );
}
