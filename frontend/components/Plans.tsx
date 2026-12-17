"use client";

import { ArrowRight, Check, ChevronDown, Globe2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { api } from "@/lib/api";

const markets = {
  IN: ["India", "INR"], US: ["United States", "USD"],
  GB: ["United Kingdom", "GBP"], EU: ["Europe", "EUR"],
};
type Region = keyof typeof markets;
type Tier = "free" | "starter" | "pro";
type Catalog = {
  region: Region;
  currency: string;
  symbol: string;
  plans: { id: Tier; name: string; monthly_price: number }[];
};

const tiers = {
  free: ["Try the complete support flow.", "Publish your first FAQ", "Preview the chat widget", "Check replies and citations"],
  starter: ["For a growing support team.", "Manage a source library", "Review human handoffs", "Collect confirmed leads"],
  pro: ["For teams managing more volume.", "Review evaluation results", "Track usage by model", "Monitor costs and off-hours leads"],
};

const subscribe = () => () => {};
function preference() {
  const query = new URLSearchParams(window.location.search);
  let value = query.get("region");
  try { value ??= localStorage.getItem("citehandoff-region"); } catch { /* Storage is optional. */ }
  return value && Object.hasOwn(markets, value) ? value as Region : "IN";
}

export function useCatalog() {
  const initial = useSyncExternalStore(subscribe, preference, () => "IN" as Region);
  const [selected, setSelected] = useState<Region>();
  const [result, setResult] = useState<Catalog>();
  const [failed, setFailed] = useState<Region>();
  const [version, retry] = useState(0);
  const region = selected ?? initial;
  function change(value: Region) {
    setSelected(value);
    try { localStorage.setItem("citehandoff-region", value); } catch { /* Private browsing. */ }
  }
  useEffect(() => {
    const controller = new AbortController();
    api<Catalog>(`/pricing?region=${region}`, { signal: controller.signal }, "")
      .then(data => { if (!controller.signal.aborted) { setResult(data); setFailed(undefined); } })
      .catch(() => { if (!controller.signal.aborted) setFailed(region); });
    return () => controller.abort();
  }, [region, version]);

  const catalog = result?.region === region ? result : undefined;
  const selector = (
    <div className="region-control">
      <Globe2 size={17} />
      <span>{markets[region].join(" · ")}</span>
      <ChevronDown size={16} />
      <select aria-label="Pricing region" value={region} onChange={e => change(e.target.value as Region)}>
        {Object.entries(markets).map(([id, names]) => <option key={id} value={id}>{names.join(" · ")}</option>)}
      </select>
    </div>
  );
  const status = failed === region
    ? <button type="button" className="load-prices" onClick={() => { setFailed(undefined); retry(v => v+1); }}>Pricing unavailable. Retry</button>
    : <p role="status">Loading prices…</p>;
  return { region, selector, catalog, status };
}

export function amount(catalog: Catalog, price: number) {
  return catalog.symbol + price.toLocaleString(catalog.region === "IN" ? "en-IN" : "en-US");
}

export function Plans() {
  const { region, selector, catalog, status } = useCatalog();
  return (
    <section id="pricing" className="band pricing">
      <div className="container">
        <div className="pricing-head">
          <div>
            <p className="eyebrow">Pricing</p>
            <h2>Choose your plan</h2>
          </div>
          {selector}
        </div>
        <p>Indicative monthly rates. All workspaces are free during the pilot. No payment is collected.</p>
        <div className="plan-grid" aria-live="polite">
          {catalog ? catalog.plans.map(plan => {
            const [intro, ...items] = tiers[plan.id];
            return (
              <article key={plan.id} className={plan.id === "starter" ? "featured" : ""}>
                <h3>{plan.name}</h3>
                <p>{intro}</p>
                <div className="price"><strong>{amount(catalog, plan.monthly_price)}</strong> {catalog.currency} / month</div>
                <Link className={plan.id === "starter" ? "cta" : "cta outline"} prefetch={false}
                  href={`/signup/?region=${region}&plan=${plan.id}`}>
                  {plan.id === "free" ? "Start for free" : "Choose " + plan.name}<ArrowRight size={17} />
                </Link>
                <ul>{items.map(item => <li key={item}><Check size={17} />{item}</li>)}</ul>
              </article>
            );
          }) : status}
        </div>
      </div>
    </section>
  );
}
