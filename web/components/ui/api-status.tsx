"use client";

import { useEffect, useState, type ReactNode } from "react";
import type { ApiState } from "@/hooks/use-api";
import { SLOW_MS, type ApiError } from "@/lib/api";

/** «در حال بارگذاری…»; after SLOW_MS it also says the server is slow, so a slow API never looks like a frozen page. */
export function Loading({ label = "در حال بارگذاری…" }: { label?: string }) {
  const slow = useSlow();
  return (
    <p role="status" className="text-sm text-muted">
      {label}
      {slow && <span className="ms-2 text-warn-ink">پاسخ سرور کند است؛ منتظر می‌مانیم…</span>}
    </p>
  );
}

function useSlow(): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(t);
  }, []);
  return slow;
}

export function ApiErrorBox({ error, onRetry }: { error: ApiError; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-card p-4 text-sm">
      <span className="text-ink">{error.userMessage}</span>
      <span className="tech-detail ltr-code text-xs text-muted-2">{error.path}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="min-h-11 rounded-lg border border-line px-4 font-semibold text-ink-2 hover:bg-bg">
          تلاش دوباره
        </button>
      )}
    </div>
  );
}

/**
 * The value of a stat card from an API state: «…» while loading, «خطا» on error (never a 0 or a sample number),
 * the rendered value once the data is there. `ok` is true only when there is data, so a tone is never set on a guess.
 */
export function stateValue<T>(s: ApiState<T>, render: (data: T) => ReactNode): { value: ReactNode; ok: boolean; error: ApiError | null } {
  if (s.status === "ok") return { value: render(s.data), ok: true, error: null };
  if (s.status === "error")
    return {
      value: (
        <span className="text-base font-bold text-muted" title={s.error.userMessage}>
          خطا
        </span>
      ),
      ok: false,
      error: s.error,
    };
  return {
    value: (
      <span role="status" aria-label="در حال بارگذاری" className="text-muted-2">
        …
      </span>
    ),
    ok: false,
    error: null,
  };
}
