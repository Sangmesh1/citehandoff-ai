import type { ErrorResponse } from "./contracts";
import { getSession, setSession } from "./session";

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers();
  const session = getSession();
  if (session) headers.set("Authorization", `Bearer ${session.token}`);
  if (typeof options.body === "string") headers.set("Content-Type", "application/json");

  const response = await fetch(`/api/v1${path}`, { ...options, headers, cache: "no-store" });
  if (response.status === 401 && session === getSession()) setSession(null);
  if (!response.ok) {
    const problem: ErrorResponse | null = await response.json().catch(() => null);
    throw new Error(problem?.error?.message || "Request failed. Please try again.");
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}

export function describe(error: unknown) {
  return error instanceof Error && !(error instanceof TypeError)
    ? error.message
    : "Could not reach the server. Check your connection and try again.";
}
