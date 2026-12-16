"use client";

import {
  BookOpen, ChevronDown, ChevronRight, CircleHelp, CloudUpload, FileText, Layers,
  LockKeyhole, LogOut, Plus, X,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, describe } from "@/lib/api";
import { setSession, useSession } from "@/lib/session";
import type { Draft, Preview, Source, SourceList } from "@/lib/contracts";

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

function DraftPreview({ source, onRevise }: { source: Source; onRevise: () => void }) {
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api<Preview>(`/sources/versions/${source.version_id}`, { signal: controller.signal })
      .then(setPreview)
      .catch((reason) => { if (!controller.signal.aborted) setError(describe(reason)); });
    return () => controller.abort();
  }, [source.version_id]);

  return (
    <div className="preview-content">
      <div className="panel-heading">
        <h3>{source.title}</h3>
        <button className="quiet" onClick={onRevise}><Plus size={16} /> New revision</button>
      </div>
      <p className="meta">Revision {source.revision}
        {preview && ` · ${preview.passages.length} passage${preview.passages.length === 1 ? "" : "s"}`}
        {source.expires_at && ` · Expires ${new Date(source.expires_at).toLocaleString()}`}
      </p>
      {error && <p role="alert" className="error">{error}</p>}
      {!preview && !error && <p role="status">Loading passages…</p>}
      {preview?.passages.map((passage, index) => (
        <article key={passage.id}>
          <span className="ordinal">{String(index + 1).padStart(2, "0")}</span>
          <div><h4>{passage.section}</h4><p>{passage.body}</p></div>
        </article>
      ))}
    </div>
  );
}

export default function SourceManager() {
  const router = useRouter();
  const staff = useSession();
  const [sources, setSources] = useState<Source[]>([]);
  const [selected, setSelected] = useState<Source | null>(null);
  const [parent, setParent] = useState<Source | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const editor = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!staff || staff.role !== "admin") {
      router.replace("/");
      return;
    }
    const controller = new AbortController();
    api<SourceList>("/sources?state=draft", { signal: controller.signal })
      .then((page) => {
        setSources(page.items);
        setCursor(page.next_cursor);
        setSelected(page.items[0] ?? null);
      })
      .catch((reason) => { if (!controller.signal.aborted) setError(describe(reason)); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [router, staff]);

  if (staff?.role !== "admin") return null;

  async function loadMore() {
    if (!cursor) return;
    setLoading(true);
    setError("");
    try {
      const page = await api<SourceList>(`/sources?state=draft&cursor=${encodeURIComponent(cursor)}`);
      setSources((current) => [...current, ...page.items]);
      setCursor(page.next_cursor);
    } catch (reason) {
      setError(describe(reason));
    } finally {
      setLoading(false);
    }
  }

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
    setSelected(draft);
    setSources((current) => [draft, ...current]);
    setNotice(`Saved “${draft.title}” as a private draft.`);
  }

  return (
    <div className="workspace">
      <header>
        <span className="account">{staff.username} <span>Admin</span></span>
        <button className="quiet" onClick={signOut}><LogOut size={17} /> Sign out</button>
      </header>
      <main className="dashboard">
        <h1>Sources</h1>
        <p>Add documents and FAQs, then check the extracted text.</p>
        {error && <p role="alert" className="error">{error}</p>}
        <div className="columns">
          <div ref={editor} className="sidebar">
            <DraftEditor key={parent?.version_id || "new"} parent={parent}
              onCancel={() => setParent(null)} onSave={saved} />
            <section className="panel drafts" aria-label="Saved drafts">
              <h2><Layers size={18} /> Saved drafts</h2>
              {!sources.length && <p>{loading ? "Loading drafts…" : "Your drafts will appear here."}</p>}
              {sources.map((source) => (
                <button key={source.version_id} className="draft"
                  aria-pressed={selected?.version_id === source.version_id}
                  onClick={() => { setSelected(source); setNotice(""); }}>
                  <FileText size={18} /><span>{source.title}</span>
                  <small>Rev {source.revision}</small><ChevronRight size={16} />
                </button>
              ))}
              {cursor && <button className="quiet more" onClick={loadMore} disabled={loading}>Load more</button>}
            </section>
          </div>
          <section className="panel preview" aria-label="Draft preview">
            <div className="panel-heading">
              <h2><BookOpen size={19} /> Draft preview</h2>
              <span className="badge"><LockKeyhole size={13} /> Private</span>
            </div>
            {notice && <p className="notice" role="status">{notice}</p>}
            {selected ? <DraftPreview key={selected.version_id} source={selected} onRevise={() => {
              setParent(selected);
              editor.current?.scrollIntoView({ block: "start" });
            }} /> : (
              <div className="placeholder">
                <div><FileText size={40} strokeWidth={1.5} /></div>
                <h3>{loading ? "Loading…" : "No draft selected"}</h3>
                <p>Save a source or choose a draft to review its text and section order.</p>
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
