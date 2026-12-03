import { Badge, ProposalBadge, type Tone } from "@/components/ui/badge";
import type { Schema } from "@/lib/api";
import { compact } from "@/lib/cond";
import { bpPercent, faDigits } from "@/lib/format";
import { scrollRegion } from "@/lib/a11y";

type Rule = Schema<"Rule-Output">;

const STATUS: Record<Rule["status"], { label: string; tone: Tone }> = {
  draft: { label: "پیش‌نویس", tone: "ai" },
  approved: { label: "تأییدشده", tone: "ok" },
  rejected: { label: "ردشده", tone: "neutral" },
  unresolved: { label: "مبهم — نیازمند پاسخ کارشناس", tone: "warn" },
};

// what a reviewer can do to one rule before the version is locked (PATCH status)
const ACTIONS: Partial<Record<Rule["status"], { to: Rule["status"]; label: string }[]>> = {
  draft: [{ to: "rejected", label: "رد قاعده" }],
  rejected: [{ to: "draft", label: "بازگرداندن به پیش‌نویس" }],
  unresolved: [
    { to: "draft", label: "ابهام بررسی شد — پیش‌نویس" },
    { to: "rejected", label: "رد قاعده" },
  ],
};

export function RuleCard({
  rule,
  locked = true,
  busy = false,
  onStatus,
}: {
  rule: Rule;
  locked?: boolean;
  busy?: boolean;
  onStatus?: (s: Rule["status"]) => void;
}) {
  const actions = !locked && onStatus ? (ACTIONS[rule.status] ?? []) : [];
  const st = STATUS[rule.status];
  const isProposal = rule.proposed_by === "model" && rule.status !== "approved";
  return (
    <article className="flex flex-col gap-2.5 rounded-2xl border border-line p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="ltr-code text-xs font-bold text-info-ink">{rule.rule_id}</span>
        <Badge tone={st.tone}>{st.label}</Badge>
        <Badge>{rule.severity === "block" ? "مسدودکننده عرضه" : "هشدار"}</Badge>
        {isProposal && <ProposalBadge />}
      </div>
      <p className="text-[14px] leading-7 font-semibold">{rule.description}</p>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        <span>
          بند مرجع: §{faDigits(rule.source.clause_no)} <span className="ltr-code">{rule.source.document_id}</span>
        </span>
        {rule.confidence_bp != null && <span>اطمینان مدل: {bpPercent(rule.confidence_bp, 0)}</span>}
        <span>پیشنهاد: {rule.proposed_by === "model" ? "مدل" : "انسان"}</span>
      </div>
      {rule.source.quote && <blockquote className="border-r-2 border-ai/40 pr-3 text-[13px] leading-6 text-ink-2">«{rule.source.quote}»</blockquote>}
      <details className="text-xs">
        <summary className="inline-flex min-h-9 cursor-pointer items-center font-semibold text-info-ink">شرط قاعده (DSL)</summary>
        <pre className="ltr-code mt-2 overflow-x-auto rounded-xl bg-[#0B1B2B] p-3 text-left text-[11.5px] leading-5 text-[#E3E8EF]" {...scrollRegion("متن DSL قاعده")}>
          {JSON.stringify(compact({ when: rule.when, assert: rule.assert }), null, 2)}
        </pre>
      </details>
      {actions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {actions.map((a) => (
            <button
              key={a.to}
              type="button"
              disabled={busy}
              onClick={() => onStatus?.(a.to)}
              className="inline-flex min-h-11 items-center rounded-xl border border-line px-4 text-[13px] font-semibold text-ink-2 hover:bg-bg disabled:opacity-50"
            >
              {busy ? "…" : a.label}
            </button>
          ))}
        </div>
      )}
    </article>
  );
}
