"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import type { Alert } from "@/components/alerts/alert-card";
import { ApiErrorBox, Loading } from "@/components/ui/api-status";
import { useApi } from "@/hooks/use-api";
import { DASH, faDateTime, faNum, rial } from "@/lib/format";
import { cn } from "@/lib/utils";
import { AgentTrace } from "./agent-trace";
import { ConfirmPanel } from "./confirm-panel";
import { EvidenceTable } from "./evidence-table";
import { Hypotheses } from "./hypotheses";
import { STATE_FLOW, type Incident } from "./types";

type Tab = "case" | "trace";

export function IncidentView({ id }: { id: string }) {
  const res = useApi<Incident>(`/incidents/${encodeURIComponent(id)}`);
  const alerts = useApi<Alert[]>("/alerts");
  const [incident, setIncident] = useState<Incident | null>(null);
  const [tab, setTab] = useState<Tab>("case");

  useEffect(() => {
    if (res.data) setIncident(res.data);
  }, [res.data]);

  if (res.status === "error") return <ApiErrorBox error={res.error} onRetry={res.reload} />;
  if (!incident) return <Loading />;

  const alert = alerts.data?.find((a) => a.alert_id === incident.alert_id) ?? null;
  const cur = STATE_FLOW.findIndex((s) => s.key === incident.state);

  return (
    <div className="flex flex-col gap-5">
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-card border border-line bg-card p-5 animate-card-in">
        <div className="flex flex-col gap-2">
          <span className="text-sm">
            پرونده <span className="ltr-code font-bold text-info-ink">{incident.incident_id}</span> · از هشدار{" "}
            <span className="ltr-code text-info-ink">{incident.alert_id}</span>
          </span>
          <ol className="flex flex-wrap items-center gap-1 text-xs" aria-label="وضعیت پرونده">
            {STATE_FLOW.map((s, i) => (
              <li key={s.key} className="flex items-center gap-1">
                <span
                  aria-current={i === cur ? "step" : undefined}
                  className={cn(
                    "rounded-full px-2.5 py-1 font-semibold",
                    i === cur ? "bg-brand text-white" : i < cur ? "bg-ok-soft text-ok-ink" : "bg-bg text-muted",
                  )}
                >
                  {s.label}
                </span>
                {i < STATE_FLOW.length - 1 && <span className="text-muted-2">—</span>}
              </li>
            ))}
          </ol>
        </div>
        <dl className="flex flex-wrap gap-6 text-[13px]">
          <Fact k="اثر مالی" v={alert ? rial(alert.impact_irr) : DASH} tone={alert?.impact_irr ? "text-stop-ink" : undefined} />
          <Fact k="کشف" v={alert ? faDateTime(alert.detected_at) : DASH} />
          <Fact k="بودجه ایجنت" v={`${faNum(incident.tool_calls_used)} / ${faNum(incident.tool_calls_budget)} ابزار`} />
        </dl>
      </section>

      <div className="grid gap-5 xl:grid-cols-[1fr_340px]">
        <div className="flex min-w-0 flex-col gap-5">
          <div role="tablist" aria-label="نما" className="flex gap-1 self-start rounded-xl bg-card p-1 ring-1 ring-line">
            {(
              [
                ["case", "پرونده و فرضیه‌ها"],
                ["trace", "ردپای ایجنت"],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                role="tab"
                aria-selected={tab === k}
                onClick={() => setTab(k)}
                className={cn("min-h-11 rounded-[9px] px-4 text-[13.5px]", tab === k ? "bg-brand font-bold text-white" : "font-semibold text-muted hover:bg-bg")}
              >
                {label}
              </button>
            ))}
          </div>
          {tab === "case" ? <Hypotheses incident={incident} /> : <AgentTrace incident={incident} />}
          <EvidenceTable incident={incident} />
        </div>

        <aside className="flex flex-col gap-5">
          <ConfirmPanel incident={incident} onConfirmed={setIncident} />
          {alert && (
            <section className="flex flex-col gap-3 rounded-card border border-line bg-card p-5">
              <h2 className="text-base font-extrabold">خط زمان</h2>
              <ol className="flex flex-col gap-3 border-r-2 border-line pr-4 text-[13px]">
                <TimelineItem at={faDateTime(alert.started_at)} what="شروع مغایرت" />
                <TimelineItem at={faDateTime(alert.detected_at)} what={<>هشدار <span className="ltr-code">{alert.alert_id}</span></>} />
                <TimelineItem at="—" what={`${faNum(incident.steps.length)} قدم ایجنت`} />
                {incident.confirmed_rank != null && <TimelineItem at="—" what="تأیید علت توسط انسان" />}
              </ol>
              <Link href="/monitor" className="inline-flex min-h-11 items-center text-sm font-semibold text-info-ink hover:underline">
                مشاهده در پایش ←
              </Link>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}

function Fact({ k, v, tone }: { k: string; v: string; tone?: string }) {
  return (
    <div className="flex flex-col-reverse">
      <dt className="text-xs text-muted">{k}</dt>
      <dd className={cn("font-extrabold", tone)}>{v}</dd>
    </div>
  );
}

function TimelineItem({ at, what }: { at: string; what: ReactNode }) {
  return (
    <li className="relative flex flex-col">
      <span className="absolute top-1.5 -right-[21px] size-2.5 rounded-full bg-info" />
      <span className="text-[11.5px] text-muted">{at}</span>
      <span className="font-semibold">{what}</span>
    </li>
  );
}
