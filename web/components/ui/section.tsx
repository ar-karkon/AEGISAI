import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** A card with a heading row (title on the right, a note or action on the left). */
export function Section({
  title,
  note,
  action,
  className,
  children,
  id,
}: {
  title: ReactNode;
  note?: ReactNode;
  action?: ReactNode;
  className?: string;
  children: ReactNode;
  id?: string;
}) {
  return (
    <section id={id} className={cn("flex min-w-0 flex-col gap-4 rounded-card border border-line bg-card p-5 animate-card-in", className)}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-extrabold">{title}</h2>
        {note && <span className="text-xs text-muted">{note}</span>}
        {action}
      </div>
      {children}
    </section>
  );
}

/**
 * A big number with its label. `source` names where the number comes from (an endpoint or a field: technical, so hidden in
 * presentation mode); `error`, when set, replaces it with a Persian message that is always shown.
 */
export function Stat({
  label,
  value,
  tone,
  source,
  error,
}: {
  label: string;
  value: ReactNode;
  tone?: "ok" | "stop" | "warn" | "info";
  source?: ReactNode;
  error?: string | null;
}) {
  const color = tone ? { ok: "text-ok-ink", stop: "text-stop-ink", warn: "text-warn-ink", info: "text-info-ink" }[tone] : "text-ink";
  return (
    <div className="flex min-w-0 flex-col gap-1.5 rounded-card border border-line bg-card p-5 animate-card-in">
      <span className="text-[13px] text-muted">{label}</span>
      <span className={cn("text-[28px] leading-tight font-black", color)}>{value}</span>
      {error ? (
        <span className="text-[11.5px] text-warn-ink">{error}</span>
      ) : (
        source && <span className="tech-detail text-[11.5px] text-muted-2">{source}</span>
      )}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-xl bg-bg p-4 text-center text-sm text-muted">{children}</p>;
}
