"use client";

import { useEffect, useState } from "react";
import {
  resetServerStatus,
  ServerStatusSnapshot,
  subscribeServerStatus,
} from "@/lib/api";

export function ServerStatusBanner() {
  const [snapshot, setSnapshot] = useState<ServerStatusSnapshot>({
    status: "idle",
    attempt: 0,
    maxAttempts: 4,
  });

  useEffect(() => {
    return subscribeServerStatus(setSnapshot);
  }, []);

  if (snapshot.status === "idle") {
    return null;
  }

  function handleRetryNow() {
    resetServerStatus();
    window.dispatchEvent(new CustomEvent("clinic:retry-now"));
    window.location.reload();
  }

  if (snapshot.status === "reconnecting") {
    return (
      <div className="sticky top-0 z-50 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs font-semibold text-amber-900">
        <div className="mx-auto flex max-w-6xl items-center justify-center gap-2">
          <span className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-amber-600 border-t-transparent" />
          <span>
            Connecting to clinic server... (attempt {snapshot.attempt}/{snapshot.maxAttempts})
          </span>
        </div>
      </div>
    );
  }

  return (
    <div className="sticky top-0 z-50 border-b border-rose-200 bg-rose-50 px-4 py-2 text-xs font-semibold text-rose-900">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-center gap-3">
        <span>⚠️ Server is taking longer than usual</span>
        <button
          type="button"
          onClick={handleRetryNow}
          className="rounded-md bg-rose-600 px-3 py-1 text-xs font-bold text-white hover:bg-rose-700 transition"
        >
          🔄 Retry Now
        </button>
      </div>
    </div>
  );
}
