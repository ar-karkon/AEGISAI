import { ApiText } from "@/components/ui/api-text";
import type { ReactNode } from "react";
import { Badge, type Tone } from "@/components/ui/badge";
import type { Schema } from "@/lib/api";
import { faDateTime, faNum, rial } from "@/lib/format";
import { cn } from "@/lib/utils";

export type Alert = Schema<"Alert">;

export const SEVERITY: Record<Alert["severity"], { label: string; tone: Tone }> = {
  critical: { label: "بحرانی", tone: "stop" },
  medium: { label: "متوسط", tone: "warn" },
  low: { label: "کم", tone: "info" },
};

export const ALERT_STATE: Record<Alert["state"], string> = { open: "باز", investigating: "در تحقیق", closed: "بسته" };

const SIGNAL: Record<Schema<"Signal">["kind"], string> = {
  deterministic: "کنترل قطعی",
  statistical: "آمار مقاوم",
  complaints: "موج شکایت",
};

export function AlertCard({ alert, action }: { alert: Alert; action?: ReactNode }) {
  const sev = SEVERITY[alert.severity];
  const live = alert.state === "open" && alert.severity === "critical";
  return (
    <article
      className={cn(
        "flex flex-col gap-4 rounded-card border bg-card p-5 animate-card-in",
        alert.severity === "critical" && alert.state !== "closed" ? "border-stop" : "border-line",
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className={cn("size-2.5 rounded-full", sev.tone === "stop" ? "bg-stop" : sev.tone === "warn" ? "bg-warn" : "bg-info", live && "animate-alert-pulse")} />
            <Badge tone={sev.tone}>{sev.label}</Badge>
            <Badge>{ALERT_STATE[alert.state]}</Badge>
            <span className="ltr-code text-xs text-info-ink">{alert.alert_id}</span>
            {alert.campaign_id && <span className="ltr-code text-xs text-muted-2">{alert.campaign_id}</span>}
          </div>
          <h3 className="text-[15px] leading-7 font-bold">
            <ApiText text={alert.title} />
          </h3>
        </div>
        <div className="flex flex-col items-end">
          <span className="text-xs text-muted">اثر مالی</span>
          <span className={cn("text-xl font-black", alert.impact_irr ? "text-stop-ink" : "text-ink")}>{rial(alert.impact_irr)}</span>
          <span className="text-[11.5px] text-muted-2">{faNum(alert.affected_events)} رخداد</span>
        </div>
      </div>

      {alert.signals.length > 0 && (
        <ul className="flex flex-col gap-2">
          {alert.signals.map((s, i) => (
            <li key={i} className="flex flex-wrap items-baseline gap-2 rounded-xl bg-bg px-3 py-2 text-[13px]">
              <span className="font-bold text-ink-2">{SIGNAL[s.kind]}</span>
              <ApiText className="text-ink" text={s.summary} />
              {s.robust_z != null && <span className="text-[11.5px] text-muted">
                  <bdi dir="ltr">z</bdi> = {faNum(s.robust_z)}
                </span>}
              {s.windows != null && <span className="text-[11.5px] text-muted">{faNum(s.windows)} پنجره</span>}
            </li>
          ))}
        </ul>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted">
        <span>
          شروع {faDateTime(alert.started_at)} · کشف {faDateTime(alert.detected_at)}
          {alert.merged_alert_ids.length > 0 && (
            <>
              {" · ادغام: "}
              <span className="ltr-code">{alert.merged_alert_ids.join(", ")}</span>
            </>
          )}
        </span>
        {action}
      </div>
    </article>
  );
}
