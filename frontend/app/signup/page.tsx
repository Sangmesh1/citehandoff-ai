"use client";

import { ArrowRight, ChevronLeft, Eye, EyeOff, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useSyncExternalStore, type FormEvent } from "react";
import Landscape from "@/components/Landscape";
import { amount, useCatalog } from "@/components/Plans";
import { api, describe, isAbortError } from "@/lib/api";
import type { Session } from "@/lib/contracts";
import { setSession } from "@/lib/session";
import "@/components/public.css";

const subscribe = () => () => {};
function requestedPlan() {
  const plan = new URLSearchParams(window.location.search).get("plan");
  return plan === "starter" || plan === "pro" ? plan : "free";
}

export default function Signup() {
  const router = useRouter();
  const { catalog, region, selector, status } = useCatalog();
  const initial = useSyncExternalStore(subscribe, requestedPlan, () => "free");
  const [selected, select] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [show, reveal] = useState(false);
  const [problem, setProblem] = useState("");
  const plan = selected ?? initial;

  async function signup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!catalog || busy) return;
    const form = new FormData(event.currentTarget);
    const username = String(form.get("username")).trim();
    setBusy(true);
    setProblem("");
    try {
      const session = await api<Session>("/auth/signup", {
        method:"POST",
        body:JSON.stringify({ username, email:form.get("email"), password:form.get("password"), region, plan }),
      }, "");
      setSession({ ...session, username });
      router.replace("/admin/sources/");
    } catch (error) {
      if (!isAbortError(error)) setProblem(describe(error));
      setBusy(false);
    }
  }

  return (
    <main className="signup marketing">
      <Landscape/>
      <form className="join-form" onSubmit={signup}>
        <Link href="/" prefetch={false}><ChevronLeft size={16}/> Back to home</Link>
        <h1>Create your workspace</h1>
        <p>Sign up as the administrator for your business.</p>
        <fieldset disabled={busy}>
          <label htmlFor="new-user">Username</label>
          <input id="new-user" name="username" autoComplete="username" pattern="[A-Za-z0-9][A-Za-z0-9_.\-]{2,63}"
            placeholder="Your username" required maxLength={64} title="3–64 characters. Start with a letter or number. Use letters, numbers, dots, underscores or hyphens."/>
          <label htmlFor="new-email">Work email</label>
          <input type="email" id="new-email" name="email" required autoComplete="email" placeholder="you@company.com" maxLength={254}/>
          <label htmlFor="new-password">Password</label>
          <div className="input-with-icon">
            <input id="new-password" type={show ? "text" : "password"} required minLength={12} maxLength={1024}
              name="password" placeholder="At least 12 characters" autoComplete="new-password"/>
            <button type="button" onClick={() => reveal(!show)} aria-label={show ? "Hide password" : "Show password"}>
              {show ? <EyeOff size={19}/> : <Eye size={19}/>}
            </button>
          </div>
          <div className="choices">
            <div><span>Region</span>{selector}</div>
            <div><label htmlFor="plan">Plan</label>
              {catalog ? <select id="plan" required value={plan} onChange={e => select(e.target.value)}>
                {catalog.plans.map(p => <option key={p.id} value={p.id}>{p.name} · {amount(catalog, p.monthly_price)}/mo</option>)}
              </select> : status}
            </div>
          </div>
          <small><ShieldCheck size={16}/> All plans are free during the pilot. No card required.</small>
          {problem && <p className="error" role="alert">{problem}</p>}
          <button className="cta" disabled={!catalog || busy}>{busy ? "Creating…" : "Create workspace"}<ArrowRight size={18}/></button>
        </fieldset>
        <p>Already registered? <Link href="/login/" prefetch={false}>Staff login</Link></p>
      </form>
    </main>
  );
}
