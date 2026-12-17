"use client";

import { ChartNoAxesColumn, Inbox, MessagesSquare } from "lucide-react";
import StaffHeader from "@/components/StaffHeader";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { useStaffRoute } from "@/lib/staffRoute";

export default function OperatorLayout({ children }: { children: ReactNode }) {
  const path = usePathname();
  const [error, setError] = useState("");
  const { staff, signOut } = useStaffRoute(setError, "operator");

  if (staff?.role !== "operator") return null;
  return (
    <div className="workspace">
      <StaffHeader staff={staff} signOut={signOut} />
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
