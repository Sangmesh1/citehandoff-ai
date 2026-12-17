import type { ErrorResponse } from "./contracts";
import { getSession, setSession } from "./session";

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export function isAbortError(error: unknown): boolean {
  // Fast Refresh can forward a DOMException across realms or retain only its message.
  if (error instanceof ApiError) return false;
  if (error && typeof error === "object" && "name" in error) {
    if (error.name === "AbortError") return true;
    if (error.name === "TimeoutError") return false;
  }
  const message = error && typeof error === "object" && "message" in error ? error.message : error;
  return typeof message === "string" &&
    /^(?:AbortError(?:\s*:.*)?|signal is aborted without reason\.?)$/i.test(message.trim());
}

function abortReason(signal: AbortSignal): Error {
  const reason = signal.reason;
  if (reason instanceof Error) return reason;
  if (typeof DOMException !== "undefined") return new DOMException("The operation was aborted.", "AbortError");
  const error = new Error("The operation was aborted.");
  error.name = "AbortError";
  return error;
}

function withAbort<T>(promise: Promise<T>, signal?: AbortSignal | null): Promise<T> {
  if (!signal) return promise;
  if (signal.aborted) {
    promise.catch(() => {});
    return Promise.reject(abortReason(signal));
  }
  return new Promise<T>((resolve, reject) => {
    const onAbort = () => {
      signal.removeEventListener("abort", onAbort);
      reject(abortReason(signal));
    };
    signal.addEventListener("abort", onAbort, { once: true });
    promise.then(
      (value) => {
        signal.removeEventListener("abort", onAbort);
        resolve(value);
      },
      (error) => {
        signal.removeEventListener("abort", onAbort);
        reject(error);
      },
    );
  });
}

export async function api<T>(path: string, options: RequestInit = {}, visitorToken?: string): Promise<T> {
  const { signal, ...requestOptions } = options;
  if (signal?.aborted) throw abortReason(signal);

  const headers = new Headers(requestOptions.headers);
  const session = visitorToken === undefined ? getSession() : null;
  const token = visitorToken ?? session?.token;
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof requestOptions.body === "string") headers.set("Content-Type", "application/json");

  const run = (async () => {
    // Decouple caller cancellation from native fetch so React StrictMode and route
    // transitions never leave an aborted fetch promise for browser hooks to flag.
    const response = await fetch(`/api/v1${path}`, { ...requestOptions, headers, cache: "no-store" });
    if (signal?.aborted) throw abortReason(signal);
    if (response.status === 401 && session && session === getSession()) setSession(null);
    if (!response.ok) {
      const problem: ErrorResponse | null = await response.json().catch(error => {
        if (isAbortError(error)) throw error;
        return null;
      });
      throw new ApiError(problem?.error?.message || "Request failed. Please try again.", response.status);
    }
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  })();

  return withAbort(run, signal);
}

export function describe(error: unknown) {
  if (isAbortError(error)) return "";
  return error instanceof Error && !(error instanceof TypeError)
    ? error.message
    : "Could not reach the server. Check your connection and try again.";
}
