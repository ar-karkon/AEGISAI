import { ApiText } from "@/components/ui/api-text";
import { ProposalBadge } from "@/components/ui/badge";
import { Empty, Section } from "@/components/ui/section";
import { faNum } from "@/lib/format";
import { EvidenceChip } from "./evidence-chip";
import { PHASE, type Incident } from "./types";

export function AgentTrace({ incident }: { incident: Incident }) {
  const steps = [...incident.steps].sort((a, b) => a.n - b.n);
  const maxLat = Math.max(1, ...steps.map((s) => s.latency_ms));
  const totalMs = steps.reduce((a, s) => a + s.latency_ms, 0);
  const totalTok = steps.reduce((a, s) => a + s.tokens, 0);
  return (
    <Section
      title="ردپای ایجنت · حلقه ماشین وضعیت"
      note={`${faNum(steps.length)} قدم · ${faNum(totalMs)} میلی‌ثانیه · ${faNum(totalTok)} توکن`}
    >
      <ProposalBadge className="self-start" />
      {steps.length === 0 ? (
        <Empty>قدمی ثبت نشده است.</Empty>
      ) : (
        <ol className="flex flex-col">
          {steps.map((s) => (
            <li key={s.n} className="grid grid-cols-[2rem_1fr] gap-3 border-b border-line py-3 last:border-0 sm:grid-cols-[2rem_1fr_9rem]">
              <span className="flex size-7 items-center justify-center rounded-full bg-ai-soft text-xs font-bold text-ai-ink">{faNum(s.n)}</span>
              <div className="flex min-w-0 flex-col gap-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="ltr-code rounded-md bg-brand px-2 py-0.5 text-[11px] font-semibold text-white">{PHASE[s.phase]}</span>
                  <span className="ltr-code text-xs break-all text-ink-2">{s.call}</span>
                </div>
                <ApiText className="text-[13px] leading-6 text-ink" text={s.summary} />
                {s.evidence_ids.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {s.evidence_ids.map((id) => (
                      <EvidenceChip key={id} id={id} rel="supporting" />
                    ))}
                  </div>
                )}
              </div>
              <div className="col-start-2 flex flex-col gap-1 text-[11.5px] text-muted sm:col-start-3">
                <span>{faNum(s.latency_ms)} ms</span>
                <div className="h-1.5 overflow-hidden rounded bg-line">
                  <div className="h-full origin-right animate-bar-grow rounded bg-ai" style={{ width: `${(s.latency_ms / maxLat) * 100}%` }} />
                </div>
                <span>{faNum(s.tokens)} توکن</span>
              </div>
            </li>
          ))}
        </ol>
      )}
    </Section>
  );
}
