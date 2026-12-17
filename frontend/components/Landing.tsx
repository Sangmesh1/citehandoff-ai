"use client";

import { ArrowRight, BookOpenCheck, ChartNoAxesCombined, Check, ChevronDown, FileCheck2, Handshake, Headphones, Inbox, Menu, MessagesSquare, Settings, ShieldCheck, UserRoundCheck } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";
import ChatWidget from "./ChatWidget";
import Landscape from "./Landscape";
import { Plans } from "./Plans";
import SignIn from "./SignIn";
import "./public.css";

const destinations = [
  [BookOpenCheck, "Admin sources", "/admin/sources/"],
  [Headphones, "Handoff queue", "/operator/handoffs/"],
  [Inbox, "Lead inbox", "/operator/leads/"],
  [ChartNoAxesCombined, "Evaluation dashboard", "/operator/dashboard/"],
  [Settings, "Account settings", "/settings/"],
] as const;

const steps = [
  [FileCheck2, "Publish trusted sources", "Review your FAQs and documents before publishing. Only approved, current passages can appear in answers."],
  [MessagesSquare, "Answer with citations", "Search by keywords and meaning. Visitors can open the original passage behind every factual answer."],
  [UserRoundCheck, "Bring in a person", "When evidence is weak, your team gets the question and context. Follow-up details are saved only after confirmation."],
] as const;

function WorkspaceLinks() {
  return destinations.map(([Icon, label, href]) => (
    <Link key={href} href={href} prefetch={false}><Icon size={18}/>{label}</Link>
  ));
}

export default function Landing() {
  const menu = useRef<HTMLDetailsElement>(null);
  const preview = useRef<HTMLDivElement>(null);
  // Protect the role-based redirect from a second navigation during sign-in.
  const [signingIn, setSigningIn] = useState(false);

  function tryChat() {
    preview.current?.scrollIntoView({block:"center", behavior:"smooth"});
    preview.current?.querySelector("input")?.focus({preventScroll:true});
  }

  return (
    <div className="marketing">
      <header className="masthead container" inert={signingIn}>
        <nav aria-label="Main">
          <a href="#how">How it works</a>
          <a href="#pricing">Pricing</a>
          <details ref={menu} onKeyDown={e => {
            if (e.key === "Escape" && menu.current) menu.current.open = false;
          }} onClick={e => {
            if ((e.target as Element).closest("a")) e.currentTarget.open = false;
          }} onBlur={e => {
            if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false;
          }}>
            <summary aria-label="Workspace menu"><span>Workspace</span><ChevronDown size={15}/><Menu size={22}/></summary>
            <div>
              <a href="#how" className="mobile-item">How it works</a>
              <a href="#pricing" className="mobile-item">Pricing</a>
              <Link href="/login/" prefetch={false} className="mobile-item">Staff login</Link>
              <WorkspaceLinks/>
            </div>
          </details>
        </nav>
        <div className="entry">
          <Link href="/login/" prefetch={false}>Staff login</Link>
          <Link className="cta small" href="/signup/" prefetch={false}>Sign up <ArrowRight size={16}/></Link>
        </div>
      </header>
      <main>
        <section className="hero">
          <Landscape/>
          <div className="container hero-content">
            <div className="pitch">
              <span className="tag"><ShieldCheck size={17}/> Grounded customer support</span>
              <h1>AI support that<br/><em>cites its sources.</em></h1>
              <p>Give customers answers backed by your docs, hand off uncertain questions to a human, and capture leads with clear consent.</p>
              <div className="actions">
                <Link href="/signup/" className="cta" prefetch={false}>Start for free <ArrowRight size={19}/></Link>
                <button className="cta outline" onClick={tryChat}><MessagesSquare size={19}/> Try live chat</button>
              </div>
              <div className="reassurance">
                <span><Check size={16}/> No credit card</span>
                <span><Check size={16}/> No paid AI APIs</span>
              </div>
            </div>
            <div ref={preview} className="preview-wrap" id="preview"><ChatWidget showcase/></div>
          </div>
        </section>
        <section className="container band process" id="how">
          <p className="eyebrow">How it works</p>
          <h2>From question to resolution</h2>
          <div className="steps">
            {steps.map(([Icon,title,body], i) => (
              <article key={title}>
                <div><Icon size={25}/></div><span>0{i + 1}</span>
                <h3>{title}</h3><p>{body}</p>
              </article>
            ))}
          </div>
        </section>
        <Plans/>
        <section className="container band team" id="staff">
          <div>
            <p className="eyebrow">Team workspace</p>
            <h2>Already on the team?</h2>
            <p>Sign in with your admin or operator account.</p>
            <nav aria-label="Staff tools" inert={signingIn}><WorkspaceLinks/></nav>
          </div>
          <SignIn compact onBusyChange={setSigningIn}/>
        </section>
      </main>
      <footer className="site-end container"><span><Handshake size={18}/> CiteHandoff AI</span>
        <a href="#pricing">Pricing</a><Link href="/login/" prefetch={false}>Staff login</Link>
        <Link href="/signup/" prefetch={false}>Sign up</Link>
      </footer>
    </div>
  );
}
