import { useSyncExternalStore } from "react";
import type { Session } from "./contracts";

// Shared by client-side routes, cleared on reload or sign-out.
type Staff = Session & { username: string };
let current: Staff | null = null;
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function setSession(staff: Staff | null) {
  current = staff;
  listeners.forEach((listener) => listener());
}

export function getSession() {
  return current;
}

export function useSession() {
  return useSyncExternalStore(subscribe, getSession, () => null);
}
