import type { ReactNode } from "react";

/** Clause text with its ambiguous terms marked (amber = ambiguity). */
export function ClauseText({ text, terms }: { text: string; terms: string[] }) {
  const ts = terms.filter(Boolean);
  if (ts.length === 0) return <>{text}</>;
  const esc = ts.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const parts = text.split(new RegExp(`(${esc.join("|")})`, "g"));
  const out: ReactNode[] = parts.map((p, i) =>
    ts.includes(p) ? (
      <mark key={i} className="rounded bg-warn-soft px-0.5 font-semibold text-warn-ink underline decoration-warn decoration-wavy underline-offset-4" title="عبارت مبهم">
        {p}
      </mark>
    ) : (
      p
    ),
  );
  return <>{out}</>;
}
