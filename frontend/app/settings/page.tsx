"use client";

import { ArrowLeft, Building2, Check, Clock3, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import DeletionRequest from "@/components/DeletionRequest";
import StaffHeader from "@/components/StaffHeader";
import { api, describe, isAbortError } from "@/lib/api";
import type { Account, DeletionReceipt } from "@/lib/contracts";
import { markets, planNames } from "@/lib/markets";
import { getSession, setSession, useSession } from "@/lib/session";
import "./settings.css";

function Preferences({ account, saved }: { account: Account; saved: (value: Account) => void }) {
  const admin = account.role === "admin";
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  async function update(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const patch: Record<string, string> = {};
    for (const key of ["display_name", "region", "plan"] as const) {
      const value = data.get(key);
      if (typeof value === "string" && value !== account[key]) patch[key] = value;
    }
    setError("");
    if (!Object.keys(patch).length) {
      setNotice("Your settings are up to date.");
      return;
    }
    setSaving(true);
    try {
      const result = await api<Account>("/account", { method: "PATCH", body: JSON.stringify(patch) });
      saved(result);
      setNotice("Changes saved.");
    } catch (problem) {
      setError(describe(problem));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={update} onChange={() => { setNotice(""); setError(""); }}>
      <fieldset disabled={saving} className="settings-grid" key={[account.display_name, account.region, account.plan].join("|")}>
        <section className="panel">
          <h2><UserRound size={20}/>Your profile</h2>
          <label htmlFor="display-name">Display name</label>
          <input id="display-name" name="display_name" required maxLength={100} autoComplete="name"
            defaultValue={account.display_name} />
          <dl>
            <div><dt>Username</dt><dd>{account.username}</dd></div>
            {account.email && <div><dt>Work email</dt><dd>{account.email}</dd></div>}
            <div><dt>Role</dt><dd className="role-tag">{admin ? "Admin" : "Operator"}</dd></div>
          </dl>
        </section>
        <section className="panel">
          <h2><Building2 size={20}/>Workspace preferences</h2>
          <label htmlFor="region">Region and currency</label>
          <select id="region" name="region" defaultValue={account.region} disabled={!admin}>
            {Object.entries(markets).map(([code, names]) =>
              <option key={code} value={code}>{names.join(" · ")}</option>)}
          </select>
          <label htmlFor="plan">Plan preference</label>
          <select id="plan" name="plan" defaultValue={account.plan} disabled={!admin}>
            {Object.entries(planNames).map(([code, name]) =>
              <option key={code} value={code}>{name}</option>)}
          </select>
          <p>{admin ? "These choices apply to everyone in this workspace. All pilot plans are free."
            : "Only an admin can change the region or plan."}</p>
        </section>
      </fieldset>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="settings-actions">
        <span role="status">{notice && <><Check size={17}/>{notice}</>}</span>
        <button className="primary" disabled={saving}>{saving ? "Saving…" : "Save changes"}</button>
      </div>
    </form>
  );
}

export default function SettingsPage() {
  const staff = useSession();
  const token = staff?.token;
  const router = useRouter();
  const [account, setAccount] = useState<Account>();
  const [receipt, setReceipt] = useState<DeletionReceipt>();
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (receipt) {
      if (token) setSession(null);
      return;
    }
    if (!token) {
      router.replace("/login/?next=/settings/");
      return;
    }
    const controller = new AbortController();
    api<Account>("/account", { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setAccount(value); })
      .catch(problem => {
        if (!controller.signal.aborted && !isAbortError(problem)) setError(describe(problem));
      });
    return () => controller.abort();
  }, [token, router, receipt, retry]);

  async function signOut() {
    try {
      await api("/sessions/current", { method: "DELETE" });
      setSession(null);
    } catch (problem) {
      setError(describe(problem));
    }
  }

  if (receipt) {
    return (
      <main className="settings receipt">
        <section className="panel" role="status">
          <Clock3 size={34}/>
          <h1>Deletion request submitted</h1>
          <p>Pending review. Your workspace and its data are still intact. You’ve been signed out on all devices.</p>
          <p>Request ID <code>{receipt.request_id}</code></p>
          <Link href="/login/?next=/settings/" prefetch={false}>Sign in to check status</Link>
        </section>
      </main>
    );
  }
  if (!staff) return null;
  const admin = staff.role === "admin";
  return (
    <div className="workspace">
      <StaffHeader staff={staff} signOut={signOut}/>
      <main className="settings">
        <Link href={admin ? "/admin/sources/" : "/operator/handoffs/"} prefetch={false}>
          <ArrowLeft size={16}/> Back to {admin ? "sources" : "handoffs"}
        </Link>
        <h1>Account settings</h1>
        <p>Manage your profile and workspace preferences.</p>
        {error && <p className="error" role="alert">{error}{" "}
          <button onClick={() => { setError(""); setRetry(retry + 1); }}>Retry</button></p>}
        {!account && !error && <p role="status">Loading account…</p>}
        {account && <>
          <Preferences account={account} saved={value => {
            if (getSession() !== staff) return;
            setAccount(value);
            setSession({ ...staff, display_name: value.display_name, region: value.region, plan: value.plan });
          }}/>
          <DeletionRequest account={account} submitted={setReceipt}/>
        </>}
      </main>
    </div>
  );
}
