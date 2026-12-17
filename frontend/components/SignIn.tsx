"use client";

import { ArrowRight, Eye, EyeOff, LockKeyhole, ShieldCheck, UserRound } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useSyncExternalStore, type FormEvent } from "react";
import { api, describe } from "@/lib/api";
import type { Session } from "@/lib/contracts";
import { setSession } from "@/lib/session";

function SourceIllustration() {
  return (
    <div className="illustration" aria-hidden="true">
      <svg viewBox="0 0 620 640" fill="none">
        <g stroke="#a6bdff" strokeWidth="1.3" opacity=".65">
          <ellipse cx="310" cy="322" rx="388" ry="185" transform="rotate(-35 310 322)" />
          <ellipse cx="310" cy="322" rx="400" ry="196" transform="rotate(-35 310 322)" />
        </g>
        <g fill="#e6ff96">
          <path d="M142 86Q143 112 168 113Q143 115 142 140Q139 115 115 113Q139 112 142 86Z"/>
          <circle cx="524" cy="130" r="6"/>
          <circle cx="106" cy="514" r="5"/>
        </g>
        <path d="M499 473Q500 505 534 506Q500 509 499 542Q496 509 463 506Q496 505 499 473Z" fill="white"/>
        <g stroke="#111e64" strokeWidth="3.5" strokeLinejoin="round">
          <g transform="rotate(-16 290 331)">
            <rect x="153" y="172" width="269" height="332" rx="19" fill="#152575"/>
            <rect x="145" y="161" width="269" height="332" rx="19" fill="#99a7ff"/>
          </g>
          <g transform="rotate(-5 300 328)">
            <rect x="171" y="155" width="263" height="337" rx="19" fill="#d7dcff"/>
          </g>
          <g transform="rotate(8 300 320)">
            <path d="M201 133H388L449 194V453Q449 472 430 472H201Q182 472 182 453V152Q182 133 201 133Z" fill="#fffef9"/>
            <path d="M388 133V178Q388 194 404 194H449Z" fill="#b7c6ff"/>
            <path d="M224 206h91M224 231h61" strokeWidth="12" strokeLinecap="round"/>
            <rect x="217" y="272" width="194" height="25" rx="4" stroke="none" fill="#ddfb86"/>
            <rect x="217" y="303" width="146" height="25" rx="4" stroke="none" fill="#ddfb86"/>
            <path d="M226 284h172M226 315h126M226 357h173M226 387h151M226 417h87" strokeWidth="5" strokeLinecap="round"/>
          </g>
          <g transform="rotate(-9 172 232)">
            <path d="M108 176h94q18 0 18 18v65q0 18-18 18h-32l-35 23v-23h-27q-18 0-18-18v-65q0-18 18-18Z" fill="#182a81"/>
            <path d="M101 167h94q18 0 18 18v65q0 18-18 18h-32l-35 23v-23h-27q-18 0-18-18v-65q0-18 18-18Z" fill="#c1ceff"/>
            <path d="M113 196h29v26l-15 18h-14l13-19h-13Zm42 0h29v26l-15 18h-14l13-19h-13Z" stroke="none" fill="#16265d"/>
          </g>
          <circle cx="431" cy="416" r="63" fill="#1a2c85"/>
          <circle cx="425" cy="408" r="63" fill="#ddfb86"/>
          <path d="m397 406 18 19 38-39" strokeWidth="12" strokeLinecap="round"/>
        </g>
      </svg>
    </div>
  );
}

const subscribe = () => () => {};

type SignInProps = { compact?: boolean; onBusyChange?: (busy: boolean) => void };

export default function SignIn({ compact = false, onBusyChange }: SignInProps) {
  const router = useRouter();
  const ready = useSyncExternalStore(subscribe, () => true, () => false);
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setBusy(true);
    onBusyChange?.(true);
    const form = new FormData(event.currentTarget);
    const username = String(form.get("username")).trim();
    try {
      const session = await api<Session>("/sessions", {
        method: "POST",
        body: JSON.stringify({ username, password: form.get("password") }),
      });
      setSession({ ...session, username: session.username ?? username });
      const next = new URLSearchParams(window.location.search).get("next");
      const operator = next === "/operator/dashboard/" || next === "/operator/leads/" ? next : "/operator/handoffs/";
      const home = session.role === "operator" ? operator : "/admin/sources/";
      router.replace(next === "/settings/" ? next : home);
    } catch (problem) {
      setSession(null);
      setError(describe(problem));
      setBusy(false);
      onBusyChange?.(false);
    }
  }

  const form = (
    <form onSubmit={submit}>
      {compact ? <h2>Staff sign in</h2> : <h1>Staff sign in</h1>}
      <p>Manage sources or review support requests.</p>
      <label htmlFor="username">Username</label>
      <div className="input-with-icon">
        <UserRound size={19} />
        <input disabled={!ready} id="username" name="username" autoComplete="username" required maxLength={100}
          placeholder="Enter your username" />
      </div>
      <label htmlFor="password">Password</label>
      <div className="input-with-icon">
        <LockKeyhole size={19} />
        <input id="password" name="password" type={visible ? "text" : "password"}
          required placeholder="Enter your password" autoComplete="current-password" maxLength={1024} />
        <button type="button" aria-label={visible ? "Hide password" : "Show password"}
          onClick={() => setVisible(!visible)}>
          {visible ? <EyeOff size={19} /> : <Eye size={19} />}
        </button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary" disabled={!ready || busy}>
        {busy ? "Signing in…" : "Sign in"} <ArrowRight size={19} />
      </button>
      <div className="access"><ShieldCheck size={17} /> New business? <a href="/signup/">Sign up free</a></div>
    </form>
  );
  if (compact) return <section className="signin">{form}</section>;
  return (
    <main className="login">
      <section className="signin">{form}</section>
      <SourceIllustration />
    </main>
  );
}
