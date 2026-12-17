"use client";

import { ChartNoAxesColumn, Inbox, LogOut, MessagesSquare } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { api, describe } from "@/lib/api";
import { setSession, useSession } from "@/lib/session";

export default function OperatorLayout({ children }: { children: ReactNode }) {
  const staff = useSession();
  const router = useRouter();
  const path = usePathname();
  const [error, setError] = useState("");

  useEffect(() => {
    if (staff?.role !== "operator") router.replace(`/login/?next=${encodeURIComponent(path)}`);
  }, [staff, router, path]);

  async function logout() {
    try {
      await api("/sessions/current", {method:"DELETE"});
      setSession(null);
    } catch (reason) {
      setError(describe(reason));
    }
  }

  if (staff?.role !== "operator") return null;
  return (
    <div className="workspace">
      <header>
        <span className="account">{staff.username}<span>Operator</span></span>
        <button className="quiet" onClick={logout}><LogOut size={17}/> Sign out</button>
      </header>
      <nav className="operator-nav" aria-label="Operator">
        {/* The static export serves whole routes. Segment prefetch URLs would return 404. */}
        <Link href="/operator/handoffs/" prefetch={false} aria-current={path.startsWith("/operator/handoffs") ? "page" : undefined}>
          <MessagesSquare size={17}/> Handoffs
        </Link>
        <Link href="/operator/leads/" prefetch={false} aria-current={path.startsWith("/operator/leads") ? "page" : undefined}>
          <Inbox size={17}/> Lead inbox
        </Link>
        <Link href="/operator/dashboard/" prefetch={false} aria-current={path.startsWith("/operator/dashboard") ? "page" : undefined}>
          <ChartNoAxesColumn size={17}/> Dashboard
        </Link>
      </nav>
      {error && <p role="alert" className="error">{error}</p>}
      {children}
    </div>
  );
}
