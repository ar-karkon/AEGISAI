import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** Tone = meaning (docs/DESIGN.md). `stop` only for stopped / failed / critical. */
export type Tone = "ok" | "stop" | "warn" | "ai" | "info" | "neutral";

const TONES: Record<Tone, string> = {
  ok: "bg-ok-soft text-ok-ink",
  stop: "bg-stop-soft text-stop-ink",
  warn: "bg-warn-soft text-warn-ink",
  ai: "bg-ai-soft text-ai-ink",
  info: "bg-info-soft text-info-ink",
  neutral: "bg-bg text-ink-2 border border-line",
};

export function Badge({ tone = "neutral", className, children }: { tone?: Tone; className?: string; children: ReactNode }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold", TONES[tone], className)}>
      {children}
    </span>
  );
}

/** Every model output carries this label; only a human can approve it. */
export function ProposalBadge({ className }: { className?: string }) {
  return (
    <Badge tone="ai" className={className}>
      پیشنهاد — نیازمند تأیید
    </Badge>
  );
}
