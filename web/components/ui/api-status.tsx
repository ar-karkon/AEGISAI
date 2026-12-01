import type { ApiError } from "@/lib/api";

export function Loading({ label = "در حال بارگذاری…" }: { label?: string }) {
  return (
    <p role="status" className="text-sm text-muted">
      {label}
    </p>
  );
}

export function ApiErrorBox({ error, onRetry }: { error: ApiError; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-card p-4 text-sm">
      <span className="text-ink">{error.userMessage}</span>
      <span className="ltr-code text-xs text-muted-2">{error.path}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="min-h-11 rounded-lg border border-line px-4 font-semibold text-ink-2 hover:bg-bg">
          تلاش دوباره
        </button>
      )}
    </div>
  );
}
