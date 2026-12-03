"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { AlertCard, type Alert } from "@/components/alerts/alert-card";
import { AlertTable } from "@/components/alerts/alert-table";
import { InvestigateButton } from "@/components/alerts/investigate-button";
import { ApiErrorBox, Loading, stateValue } from "@/components/ui/api-status";
import { Button } from "@/components/ui/button";
import { Empty, Section, Stat } from "@/components/ui/section";
import { useApi } from "@/hooks/use-api";
import { useJob } from "@/hooks/use-job";
import type { Schema } from "@/lib/api";
import { faNum, rial } from "@/lib/format";
import { PendingCard } from "@/components/ui/pending-card";
import { Clusters } from "./clusters";

type Cluster = Schema<"ComplaintCluster">;

// scenario directories written by `make seed` / `make demo` (data/generated/demo/*); faults from the lab add `faults/FX-…`
const DATASETS = [
  { v: "demo/normal", label: "عادی (بدون خطا)" },
  { v: "demo/F1", label: "F1 · صفر جاافتاده در قیمت" },
  { v: "demo/F2", label: "F2 · سرویس داخلی ثبت‌نشده" },
  { v: "demo/F3", label: "F3 · تخفیف تکراری در تمدید" },
  { v: "demo/F4", label: "F4 · کسر دوباره در callback" },
  { v: "demo/F5", label: "F5 · تعرفه اعمال‌نشده در یک کانال" },
];

export function MonitorView() {
  const router = useRouter();
  const params = useSearchParams();
  const [dataset, setDataset] = useState(params.get("dataset") ?? "demo/F2");
  const [summary, setSummary] = useState<string | null>(null);
  const alerts = useApi<Alert[]>("/alerts");
  const clusters = useApi<Cluster[]>("/complaint-clusters");
  const job = useJob();

  async function replay() {
    const ref = await job.run("/replay", { dataset });
    if (ref) {
      setSummary(ref);
      router.replace(`/monitor?dataset=${encodeURIComponent(dataset)}`, { scroll: false });
      alerts.reload();
      clusters.reload();
    }
  }

  const list = alerts.data ?? [];
  const open = list.filter((a) => a.state !== "closed");
  const impact = open.some((a) => a.impact_irr != null) ? open.reduce((s, a) => s + (a.impact_irr ?? 0), 0) : null;
  const options = DATASETS.some((d) => d.v === dataset) ? DATASETS : [...DATASETS, { v: dataset, label: dataset }];

  return (
    <div className="flex flex-col gap-5">
      <section className="flex flex-wrap items-end justify-between gap-4 rounded-card border border-line bg-card p-5 animate-card-in">
        <div className="flex flex-wrap items-end gap-4">
          <label className="flex flex-col gap-1.5 text-xs font-semibold text-muted">
            سناریوی بازپخش (داده مصنوعی ۳۰ روزه)
            <select
              value={dataset}
              onChange={(e) => setDataset(e.target.value)}
              disabled={job.running}
              className="min-h-11 rounded-xl border border-line bg-card px-3 text-sm text-ink"
            >
              {options.map((d) => (
                <option key={d.v} value={d.v}>
                  {d.label}
                </option>
              ))}
            </select>
          </label>
          <span className="max-w-md pb-3 text-xs leading-5 text-muted-2">
            بازپخش در API یک‌جا و هم‌زمان اجرا می‌شود؛ کنترل سرعت پخش تا وقتی API بازپخش مرحله‌ای ندهد فعال نیست.
          </span>
        </div>
        <Button onClick={replay} disabled={job.running}>
          {job.running ? "در حال بازپخش…" : "اجرای بازپخش"}
        </Button>
      </section>
      {job.error && <ApiErrorBox error={job.error} />}
      {summary && <ReplaySummary text={summary} />}

      <div className="grid gap-4 sm:grid-cols-3">
        <Stat
          label="هشدار باز"
          value={stateValue(alerts, () => faNum(open.length)).value}
          tone={alerts.data ? (open.length ? "stop" : "ok") : undefined}
          source="GET /alerts"
          error={alerts.error?.userMessage}
        />
        <Stat label="اثر مالی هشدارهای باز" value={stateValue(alerts, () => rial(impact)).value} tone={impact ? "stop" : undefined} source="جمع impact_irr" />
        <Stat
          label="رخدادهای متأثر"
          value={stateValue(alerts, () => faNum(open.reduce((s, a) => s + a.affected_events, 0))).value}
          source="جمع affected_events"
        />
      </div>

      <div className="grid gap-5 xl:grid-cols-[1fr_380px]">
        <div className="flex min-w-0 flex-col gap-4">
          <PendingCard
            title="نرخ مغایرت و شکایت در زمان"
            reason="API هنوز سری زمانی شاخص‌ها (نرخ مغایرت، robust z، حجم شکایت با بازه مورد انتظار) را نمی‌دهد. وقتی endpoint آن آمد، نمودار Recharts همین‌جا رسم می‌شود."
          />
          <Section title="هشدارها" note="کنترل قطعی + آمار مقاوم + موج شکایت، ادغام‌شده">
            {alerts.status === "loading" ? (
              <Loading />
            ) : alerts.status === "error" ? (
              <ApiErrorBox error={alerts.error} onRetry={alerts.reload} />
            ) : list.length === 0 ? (
              <Empty>هشداری نیست. یک بازپخش اجرا کنید.</Empty>
            ) : (
              <div className="flex flex-col gap-3">
                {list.map((a) => (
                  <AlertCard key={a.alert_id} alert={a} action={a.state !== "closed" ? <InvestigateButton alertId={a.alert_id} /> : null} />
                ))}
              </div>
            )}
          </Section>
          {list.length > 0 && <AlertTable alerts={list} />}
        </div>
        {clusters.status === "error" ? (
          <ApiErrorBox error={clusters.error} onRetry={clusters.reload} />
        ) : clusters.status === "loading" ? (
          <Loading />
        ) : (
          <Clusters clusters={clusters.data} />
        )}
      </div>
    </div>
  );
}

// POST /replay answers with a one-line result_ref written by the monitor, e.g.
// «demo/F2: 49197 events, 104 duplicates dropped, 0 rejected, 1 alerts, embedder local-hashed-ngram».
// Shown in Persian when it has that shape; otherwise the raw line is shown as it came.
const REPLAY_RE = /^(\S+): (\d+) events, (\d+) duplicates dropped, (\d+) rejected, (\d+) alerts(?:, embedder (\S+))?/;

function ReplaySummary({ text }: { text: string }) {
  const m = REPLAY_RE.exec(text);
  const g = m && { ds: m[1], ev: m[2], dup: m[3], rej: m[4], al: m[5], emb: m[6] };
  return (
    <p className="rounded-xl bg-info-soft px-4 py-3 text-[13px] leading-6 text-info-ink" aria-live="polite">
      {g ? (
        <>
          بازپخش <span className="ltr-code">{g.ds}</span> تمام شد: {faNum(Number(g.ev))} رخداد پخش شد، {faNum(Number(g.dup))} تکراری کنار گذاشته شد،{" "}
          {faNum(Number(g.rej))} رد شد و {faNum(Number(g.al))} هشدار ساخته شد.
          {g.emb && (
            <span className="tech-detail text-xs text-muted">
              {" "}
              (خوشه‌بندی تیکت: <span className="ltr-code">{g.emb}</span>)
            </span>
          )}
        </>
      ) : (
        <span className="ltr-code block text-left text-xs">{text}</span>
      )}
    </p>
  );
}
