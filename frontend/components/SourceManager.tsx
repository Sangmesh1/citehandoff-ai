"use client";

import {
  BookOpen, ChevronDown, ChevronRight, CircleHelp, CloudUpload, FileText, Layers,
  CheckCircle2, Plus, X,
} from "lucide-react";
import { useRouter } from "next/navigation";
import StaffHeader from "./StaffHeader";
import { useEffect, useReducer, useRef, useState, type FormEvent } from "react";
import { api, describe, isAbortError } from "@/lib/api";
import { setSession, useSession } from "@/lib/session";
import type { Draft, Preview, Publication, Source, SourceList } from "@/lib/contracts";

function DraftEditor({ parent, onCancel, onSave }: {
  parent: Source | null;
  onCancel: () => void;
  onSave: (source: Source) => void;
}) {
  const [faq, setFaq] = useState(false);
  const [title, setTitle] = useState(parent?.title ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function choose(next?: File) {
    if (!next) return;
    setError("");
    if (!/\.(txt|md|markdown|pdf)$/i.test(next.name) || next.size > 5 * 1024 * 1024 || !next.size) {
      setFile(null);
      setError("Choose a nonempty TXT, Markdown or text PDF file up to 5 MiB.");
      return;
    }
    setFile(next);
    if (!title || title === file?.name.replace(/\.[^.]+$/, "")) {
      setTitle(next.name.replace(/\.[^.]+$/, "").slice(0, 250));
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    if (!faq && !file) return setError("Choose a file to upload.");
    if (!title.trim()) return setError("Enter a source title.");
    const date = String(data.get("expiry") || "");
    const expires_at = date ? new Date(date).toISOString() : null;
    const metadata = { title: title.trim(), source_id: parent?.source_id, expires_at };
    setBusy(true);
    setError("");
    try {
      let draft: Draft;
      if (faq) {
        draft = await api<Draft>("/sources/faqs", {
          method: "POST",
          body: JSON.stringify({ ...metadata, question: data.get("question"), answer: data.get("answer") }),
        });
      } else {
        const upload = new FormData();
        upload.set("file", file!);
        upload.set("title", metadata.title);
        if (expires_at) upload.set("expires_at", expires_at);
        if (parent) upload.set("source_id", parent.source_id);
        draft = await api<Draft>("/sources/uploads", { method: "POST", body: upload });
      }
      form.reset();
      setTitle("");
      setFile(null);
      onSave({ ...draft, title: metadata.title, expires_at });
    } catch (problem) {
      setError(describe(problem));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel editor" aria-label="Add source">
      <div className="panel-heading">
        <h2>{parent ? "New revision" : "Add source"}</h2>
        {parent && <button className="quiet" onClick={onCancel} disabled={busy}><X size={15} /> Cancel</button>}
      </div>
      <form onSubmit={submit}>
        <fieldset disabled={busy}>
          <div className="switch">
            <button type="button" aria-pressed={!faq} onClick={() => { setFaq(false); setError(""); }}>
              <CloudUpload size={17} /> Upload file
            </button>
            <button type="button" aria-pressed={faq} onClick={() => { setFaq(true); setError(""); }}>
              <CircleHelp size={17} /> Write FAQ
            </button>
          </div>
          <label htmlFor="title">Source title</label>
          <input id="title" required maxLength={250} value={title} readOnly={!!parent}
            onChange={(event) => setTitle(event.target.value)} placeholder="e.g. Studio support guide" />
          <div hidden={faq}>
            <label className={dragging ? "drop active" : "drop"}
              onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                if (!busy) choose(event.dataTransfer.files[0]);
              }}>
              <input type="file" aria-label="Choose file" accept=".txt,.md,.markdown,.pdf"
                onChange={(event) => { choose(event.target.files?.[0]); event.target.value = ""; }} />
              {file ? <FileText size={23} /> : <CloudUpload size={24} />}
              <span>{file ? file.name : <><strong>Choose a file</strong> or drop it here</>}</span>
              <small>{file ? "Choose another file to replace it" : "TXT, Markdown or text PDF · up to 5 MiB"}</small>
            </label>
          </div>
          <div hidden={!faq}>
            <label htmlFor="question">Question</label>
            <input id="question" name="question" required={faq} placeholder="What are your support hours?" />
            <label htmlFor="answer">Answer</label>
            <textarea id="answer" name="answer" required={faq} rows={3} placeholder="Enter the approved wording" />
          </div>
          <details>
            <summary><ChevronDown size={15} /> Optional expiry</summary>
            <label htmlFor="expiry">Expires at (local time)</label>
            <input id="expiry" type="datetime-local" name="expiry" />
          </details>
          {error && <p role="alert" className="error">{error}</p>}
          <button className="primary">{busy ? "Saving…" : "Save draft"}<Plus size={18} /></button>
        </fieldset>
      </form>
    </section>
  );
}

function displayState(source: Source, now: number) {
  if (source.state !== "retired" && source.expires_at && Date.parse(source.expires_at) <= now) {
    return "expired";
  }
  return source.state;
}

function StatusBadge({ source, now }: { source: Source; now: number }) {
  const status = displayState(source, now);
  return <span className={`badge ${status}-state`}>{status[0].toUpperCase() + status.slice(1)}</span>;
}

function SourcePreview({ source, onRevise, canPublish, onChange, refresh }: {
  source: Source;
  onRevise: () => void;
  canPublish: boolean;
  onChange: (result: Publication) => void;
  refresh: () => void;
}) {
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  const [approved, setApproved] = useState(false);
  const [confirmRetire, setConfirmRetire] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    api<Preview>(`/sources/versions/${source.version_id}`, { signal: controller.signal })
      .then((data) => {
        if (controller.signal.aborted) return;
        setPreview(data);
        if (data.state !== source.state) refresh();
      })
      .catch((reason) => {
        if (!controller.signal.aborted && !isAbortError(reason)) setError(describe(reason));
      });
    return () => controller.abort();
  }, [source.version_id, source.state, refresh]);

  async function change(action: "publish" | "retire") {
    setBusy(true);
    setError("");
    try {
      const result = await api<Publication>(`/sources/versions/${source.version_id}/${action}`, {
        method: "POST",
        body: JSON.stringify(action === "publish" ? { approved, expected_revision: source.revision } : {}),
      });
      onChange(result);
    } catch (reason) {
      setError(describe(reason));
      refresh();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="preview-content">
      <div className="panel-heading">
        <h3>{source.title}</h3>
        <button className="quiet" onClick={onRevise} disabled={busy}><Plus size={16} /> New revision</button>
      </div>
      <p className="meta">Revision {source.revision}
        {preview && ` · ${preview.passages.length} passage${preview.passages.length === 1 ? "" : "s"}`}
        {source.expires_at && ` · Expires ${new Date(source.expires_at).toLocaleString()}`}
      </p>
      {!preview && !error && <p aria-live="polite">Loading passages…</p>}
      {preview?.passages.map((passage, index) => (
        <article key={passage.id}>
          <span className="ordinal">{String(index + 1).padStart(2, "0")}</span>
          <div><h4>{passage.section}</h4><p>{passage.body}</p></div>
        </article>
      ))}
      {error && <p role="alert" className="error">{error}</p>}
      {preview?.state === source.state && (
        <div className="review-actions">
          {source.state === "draft" && (canPublish ? (
            <>
              <label>
                <input type="checkbox" checked={approved} disabled={busy}
                  onChange={(event) => setApproved(event.target.checked)} />
                I approve this revision for search.
              </label>
              <button className="primary" disabled={!approved || busy} onClick={() => change("publish")}>
                <CheckCircle2 size={17} /> {busy ? "Indexing…" : "Publish"}
              </button>
            </>
          ) : <p>Only the latest unexpired draft can be published.</p>)}
          {source.state === "retired" && <p>This revision is kept for review and excluded from search.</p>}
          {source.state === "published" && (confirmRetire ? (
            <>
              <p>Remove this revision from search?</p>
              <button className="quiet" disabled={busy} onClick={() => setConfirmRetire(false)}>Cancel</button>
              <button className="retire" disabled={busy} onClick={() => change("retire")}>
                {busy ? "Retiring…" : "Confirm retirement"}
              </button>
            </>
          ) : <button className="retire" onClick={() => setConfirmRetire(true)}>Retire</button>)}
        </div>
      )}
    </div>
  );
}

export default function SourceManager() {
  const router = useRouter();
  const staff = useSession();
  const [sources, setSources] = useState<Source[]>([]);
  const [selection, select] = useState<string | null>(null);
  const [parent, setParent] = useState<Source | null>(null);
  const [pages, setPages] = useState(1);
  const [more, setMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [now, setNow] = useState(() => Date.now());
  const [generation, refresh] = useReducer((count: number) => count + 1, 0);
  const editor = useRef<HTMLDivElement>(null);
  const selected = sources.find((source) => source.version_id === selection) ?? sources[0];

  useEffect(() => {
    if (!staff || staff.role !== "admin") {
      router.replace("/login/?next=/admin/sources/");
      return;
    }
    const controller = new AbortController();
    async function load() {
      const items: Source[] = [];
      let cursor: string | null = null;
      for (let n = 0; n < pages; n++) {
        const path: string = cursor ? `/sources?cursor=${encodeURIComponent(cursor)}` : "/sources";
        const page: SourceList = await api(path, { signal: controller.signal });
        if (controller.signal.aborted) return;
        items.push(...page.items);
        cursor = page.next_cursor;
        if (!cursor) break;
      }
      if (controller.signal.aborted) return;
      setError("");
      setSources(items);
      setMore(!!cursor);
      setNow(Date.now());
    }
    load()
      .catch((reason) => {
        if (!controller.signal.aborted && !isAbortError(reason)) setError(describe(reason));
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    const timer = window.setInterval(refresh, 30000);
    window.addEventListener("focus", refresh);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [router, staff, pages, generation]);

  if (staff?.role !== "admin") return null;

  async function signOut() {
    try {
      await api("/sessions/current", { method: "DELETE" });
      setSession(null);
    } catch (reason) {
      setError(describe(reason));
    }
  }

  function saved(draft: Source) {
    setParent(null);
    select(draft.version_id);
    setSources((current) => [draft, ...current]);
    setNotice(`Saved “${draft.title}” as a private draft.`);
    refresh();
  }

  function changed(result: Publication) {
    setSources((current) => current.map((source) => {
      if (source.version_id === result.version_id) return { ...source, state: result.state };
      if (result.state === "published" && source.source_id === selected.source_id && source.state === "published") {
        return { ...source, state: "retired" };
      }
      return source;
    }));
    setNotice(result.state === "published"
      ? `Published “${selected.title}”. Indexed ${result.indexed} passage${result.indexed === 1 ? "" : "s"}.`
      : `Retired “${selected.title}” from search.`);
    refresh();
  }

  const heading = selected?.state === "draft" ? "Draft preview" : "Source preview";
  return (
    <div className="workspace">
      <StaffHeader staff={staff} signOut={signOut} />
      <main className="dashboard">
        <h1>Sources</h1>
        <p>Review and publish the documents and FAQs used for search.</p>
        {staff.workspace_id && (
          <p className="workspace-id">
            <a href={`/widget/?workspace=${staff.workspace_id}`} target="_blank" rel="noreferrer">Open your live widget ↗</a>
            <span>Workspace ID <code>{staff.workspace_id}</code></span>
          </p>
        )}
        {error && <p role="alert" className="error">{error}</p>}
        <div className="columns">
          <div ref={editor} className="sidebar">
            <DraftEditor key={parent?.version_id || "new"} parent={parent}
              onCancel={() => setParent(null)} onSave={saved} />
            <section className="panel drafts" aria-label="Source library">
              <h2><Layers size={18} /> Source library</h2>
              {!sources.length && <p>{loading ? "Loading sources…" : "Your sources will appear here."}</p>}
              {sources.map((source) => (
                <button key={source.version_id} className="draft"
                  aria-pressed={selected?.version_id === source.version_id}
                  onClick={() => { select(source.version_id); setNotice(""); }}>
                  <FileText size={18} /><span className="source-title">{source.title}</span>
                  <small>Rev {source.revision}</small>
                  <StatusBadge source={source} now={now} />
                  <ChevronRight size={16} />
                </button>
              ))}
              {more && <button className="quiet more" disabled={loading}
                onClick={() => { setLoading(true); setPages((count) => count + 1); }}>Load more</button>}
            </section>
          </div>
          <section className="panel preview" aria-label={heading}>
            <div className="panel-heading">
              <h2><BookOpen size={19} /> {heading}</h2>
              {selected && <StatusBadge source={selected} now={now} />}
            </div>
            {notice && <p className="notice" role="status">{notice}</p>}
            {selected ? <SourcePreview key={selected.version_id + selected.state} source={selected}
              onChange={changed} refresh={refresh}
              canPublish={displayState(selected, now) === "draft" && !sources.some(
                (s) => s.source_id === selected.source_id && s.revision > selected.revision
              )}
              onRevise={() => {
                setParent(selected);
                editor.current?.scrollIntoView({ block: "start" });
              }} /> : (
              <div className="placeholder">
                <div><FileText size={40} strokeWidth={1.5} /></div>
                <h3>{loading ? "Loading…" : "No source selected"}</h3>
                <p>Save a source or choose a revision to review its text and section order.</p>
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
