import { supabase } from "@/lib/supabaseClient";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const RETRY_DELAYS_MS = [2000, 4000, 6000, 8000];
const DEFAULT_TIMEOUT_MS = 12000;
const RETRYABLE_STATUSES = new Set([502, 503, 504]);

export type ServerConnectionState = "idle" | "reconnecting" | "offline";

export interface ServerStatusSnapshot {
  status: ServerConnectionState;
  attempt: number;
  maxAttempts: number;
}

type StatusListener = (snapshot: ServerStatusSnapshot) => void;

let currentStatus: ServerStatusSnapshot = {
  status: "idle",
  attempt: 0,
  maxAttempts: RETRY_DELAYS_MS.length,
};

const statusListeners = new Set<StatusListener>();

function emitStatus(next: ServerStatusSnapshot) {
  currentStatus = next;
  statusListeners.forEach((listener) => listener(next));
}

export function subscribeServerStatus(listener: StatusListener): () => void {
  statusListeners.add(listener);
  listener(currentStatus);
  return () => {
    statusListeners.delete(listener);
  };
}

export function resetServerStatus() {
  emitStatus({ status: "idle", attempt: 0, maxAttempts: RETRY_DELAYS_MS.length });
}

export interface ApiFetchOptions extends RequestInit {
  timeoutMs?: number;
  skipAuth?: boolean;
  maxRetries?: number;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function buildAuthHeader(skipAuth?: boolean): Promise<Record<string, string>> {
  if (skipAuth || !supabase) return {};
  try {
    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;
    return token ? { Authorization: `Bearer ${token}` } : {};
  } catch {
    return {};
  }
}

export async function apiFetch(path: string, options: ApiFetchOptions = {}): Promise<Response> {
  const {
    timeoutMs = DEFAULT_TIMEOUT_MS,
    skipAuth = false,
    maxRetries = RETRY_DELAYS_MS.length,
    headers: rawHeaders,
    signal: callerSignal,
    ...restInit
  } = options;

  const url = path.startsWith("http://") || path.startsWith("https://")
    ? path
    : `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;

  const authHeaders = await buildAuthHeader(skipAuth);
  const mergedHeaders = new Headers(rawHeaders);
  if (authHeaders.Authorization && !mergedHeaders.has("Authorization")) {
    mergedHeaders.set("Authorization", authHeaders.Authorization);
  }

  let lastError: unknown = null;
  let lastResponse: Response | null = null;

  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    if (attempt > 0) {
      emitStatus({
        status: "reconnecting",
        attempt,
        maxAttempts: maxRetries,
      });
      const delayMs = RETRY_DELAYS_MS[Math.min(attempt - 1, RETRY_DELAYS_MS.length - 1)];
      await sleep(delayMs);
    }

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);

    const onCallerAbort = () => controller.abort();
    if (callerSignal) {
      if (callerSignal.aborted) {
        clearTimeout(timer);
        throw new DOMException("Aborted", "AbortError");
      }
      callerSignal.addEventListener("abort", onCallerAbort, { once: true });
    }

    try {
      const response = await fetch(url, {
        ...restInit,
        headers: mergedHeaders,
        signal: controller.signal,
      });
      clearTimeout(timer);
      if (callerSignal) callerSignal.removeEventListener("abort", onCallerAbort);

      if (RETRYABLE_STATUSES.has(response.status) && attempt < maxRetries) {
        lastResponse = response;
        continue;
      }

      if (RETRYABLE_STATUSES.has(response.status)) {
        emitStatus({ status: "offline", attempt: maxRetries, maxAttempts: maxRetries });
        return response;
      }

      if (currentStatus.status !== "idle") {
        resetServerStatus();
      }
      return response;
    } catch (err) {
      clearTimeout(timer);
      if (callerSignal) callerSignal.removeEventListener("abort", onCallerAbort);

      // If caller explicitly aborted, do not retry
      if (callerSignal?.aborted) {
        throw err;
      }

      const isNetworkOrTimeout =
        err instanceof TypeError ||
        (err instanceof DOMException && err.name === "AbortError") ||
        (err instanceof Error && err.name === "AbortError");

      lastError = err;
      if (isNetworkOrTimeout && attempt < maxRetries) {
        continue;
      }

      emitStatus({ status: "offline", attempt: maxRetries, maxAttempts: maxRetries });
      throw err;
    }
  }

  emitStatus({ status: "offline", attempt: maxRetries, maxAttempts: maxRetries });
  if (lastResponse) return lastResponse;
  throw lastError ?? new Error("Failed to reach clinic server");
}
