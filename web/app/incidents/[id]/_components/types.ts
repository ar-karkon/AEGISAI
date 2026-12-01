import type { Tone } from "@/components/ui/badge";
import type { Schema } from "@/lib/api";

export type Incident = Schema<"Incident">;
export type Hypothesis = Schema<"Hypothesis">;
export type Evidence = Schema<"Evidence">;
export type Step = Schema<"AgentStep">;

export const STATE_FLOW: { key: Incident["state"]; label: string }[] = [
  { key: "alert", label: "هشدار" },
  { key: "investigating", label: "تحقیق" },
  { key: "cause_confirmed", label: "علت تأییدشده" },
  { key: "test_created", label: "تست ساخته شد" },
  { key: "closed", label: "بسته" },
];

export const VERDICT: Record<Hypothesis["verdict"], { label: string; tone: Tone }> = {
  supported: { label: "پشتیبانی‌شده", tone: "ok" },
  rejected: { label: "ردشده", tone: "neutral" },
  insufficient: { label: "شاهد ناکافی", tone: "warn" },
};

export const PHASE: Record<Step["phase"], string> = {
  triage: "Triage",
  plan: "Plan",
  tool: "Tool",
  check: "Check",
  review: "Review",
};

export type Relation = "supporting" | "contradicting" | "missing";
export const RELATION: Record<Relation, { label: string; cls: string }> = {
  supporting: { label: "موافق", cls: "bg-ok-soft text-ok-ink" },
  contradicting: { label: "مخالف", cls: "bg-bg text-ink-2 border border-line line-through decoration-muted-2" },
  missing: { label: "گم‌شده", cls: "bg-warn-soft text-warn-ink" },
};
