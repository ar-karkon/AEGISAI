import { ApiText } from "@/components/ui/api-text";
import { Badge, ProposalBadge } from "@/components/ui/badge";
import { Empty, Section } from "@/components/ui/section";
import { faNum } from "@/lib/format";
import { cn } from "@/lib/utils";
import { EvidenceChip } from "./evidence-chip";
import { RELATION, VERDICT, type Incident, type Relation } from "./types";

const MODEL_ERROR = "خطای مدل";

export function Hypotheses({ incident }: { incident: Incident }) {
  const hyps = [...incident.hypotheses].sort((a, b) => a.rank - b.rank);
  // the agent marks a failed model call in its step summary with this prefix (api/app/agent/orchestrator.py)
  const errorStep = incident.steps.find((st) => st.summary.startsWith(MODEL_ERROR));
  // `outcome` (API, issue #24) says how the investigation ended; older records fall back to the step prefix
  const modelError =
    incident.outcome === "model_unavailable" || (!incident.outcome && errorStep)
      ? (errorStep?.summary.slice(MODEL_ERROR.length).replace(/^[:\s]+/, "") ?? "")
      : null;
  return (
    <Section title="درخت فرضیه‌ها" action={<ProposalBadge />}>
      <p className="-mt-2 text-xs text-muted">
        هر شاخه با شاهد تأیید یا رد شده است؛ ادعای بدون شاهد را کد حذف می‌کند
        {incident.dropped_unsupported_claims > 0 && <> ({faNum(incident.dropped_unsupported_claims)} ادعا حذف شد)</>}.
      </p>
      {hyps.length === 0 && modelError !== null ? (
        <div role="alert" className="flex flex-col gap-1.5 rounded-xl border border-[#F6DFAE] bg-warn-soft p-4 text-[13px]">
          <span className="font-bold text-warn-ink">درگاه مدل در دسترس نبود؛ ایجنت نتوانست فرضیه بسازد.</span>
          <ApiText className="text-ink-2" text={modelError} />
          <span className="text-xs text-muted">این شکست ایجنت نیست و فرضیه‌ای حدس زده نشد. پس از وصل شدن درگاه، تحقیق را دوباره اجرا کنید.</span>
        </div>
      ) : hyps.length === 0 ? (
        <Empty>
          {incident.outcome === "alert_not_found"
            ? "هشدار این پرونده پیدا نشد؛ تحقیق انجام نشد."
            : "تحقیق تمام شد: ایجنت فرضیه‌ای با شاهد کافی نساخت. ردپای ایجنت را ببینید."}
        </Empty>
      ) : (
        <ol className="flex flex-col gap-3">
          {hyps.map((h) => {
            const v = VERDICT[h.verdict];
            const confirmed = incident.confirmed_rank === h.rank;
            return (
              <li
                key={h.rank}
                className={cn(
                  "flex flex-col gap-2.5 rounded-2xl border p-4",
                  confirmed ? "border-ok bg-ok-soft/50" : h.verdict === "supported" ? "border-ai/40 bg-ai-soft/40" : "border-line",
                )}
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="flex size-7 items-center justify-center rounded-full bg-brand text-xs font-bold text-white">{faNum(h.rank)}</span>
                  <Badge tone={v.tone}>{v.label}</Badge>
                  {confirmed && <Badge tone="ok">تأییدشده توسط انسان</Badge>}
                </div>
                <span className={cn("text-[15px] leading-7 font-bold", h.verdict === "rejected" && "text-muted")}>
                  <ApiText text={h.cause} />
                </span>
                <EvidenceRow label="موافق" ids={h.supporting} rel="supporting" />
                <EvidenceRow label="مخالف" ids={h.contradicting} rel="contradicting" />
                <EvidenceRow label="گم‌شده" ids={h.missing} rel="missing" />
              </li>
            );
          })}
        </ol>
      )}
    </Section>
  );
}

function EvidenceRow({ label, ids, rel }: { label: string; ids: string[]; rel: Relation }) {
  if (ids.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5 text-xs">
      <span className="w-12 text-muted">{label}</span>
      {ids.map((id) => (
        <EvidenceChip key={id} id={id} rel={rel} />
      ))}
      <span className="sr-only">{RELATION[rel].label}</span>
    </div>
  );
}
