"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { api, describe, isAbortError } from "./api";
import type { Session } from "./contracts";
import { getSession, setSession, useSession } from "./session";

export function staffDestination(role: Session["role"], next?: string | null) {
  // Only known routes can be used as return destinations.
  const path = next?.replace(/\/$/, "");
  if (path === "/settings") return "/settings/";
  if (role === "admin") return "/admin/sources/";
  if (path === "/operator/dashboard" || path === "/operator/leads") return path + "/";
  return "/operator/handoffs/";
}

export function useStaffRoute(
  onError: (message: string) => void, required?: Session["role"], showingReceipt = false,
) {
  const staff = useSession();
  const path = usePathname();
  const router = useRouter();
  const signingOut = useRef(false);

  useEffect(() => {
    if (showingReceipt) return;
    if (!staff) {
      router.replace(signingOut.current ? "/login/" : `/login/?next=${encodeURIComponent(path)}`);
    } else if (required && staff.role !== required) {
      router.replace(staffDestination(staff.role));
    }
  }, [staff, required, path, router, showingReceipt]);

  async function signOut() {
    if (!staff || signingOut.current) return;
    signingOut.current = true;
    try {
      await api("/sessions/current", { method: "DELETE" });
      if (getSession()?.token === staff.token) setSession(null);
    } catch (error) {
      // A 401 already cleared the session. Keep the explicit logout destination.
      if (getSession()?.token !== staff.token) return;
      signingOut.current = false;
      if (!isAbortError(error)) onError(describe(error));
    }
  }

  return { staff, signOut };
}
