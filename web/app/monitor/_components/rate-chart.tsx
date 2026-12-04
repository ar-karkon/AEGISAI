"use client";

import { useState } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ApiErrorBox, Loading } from "@/components/ui/api-status";
import { Empty, Section } from "@/components/ui/section";
import { useApi } from "@/hooks/use-api";
import type { Schema } from "@/lib/api";
import { bpPercent, faDateTime, faNum } from "@/lib/format";

type Series = Schema<"MetricSeries">;
type Metric = Series["metric"];

const METRICS: { v: Metric; label: string }[] = [
  { v: "usage", label: "مصرف (ضریب ترافیک)" },
  { v: "price", label: "قیمت فروش" },
  { v: "payment", label: "پرداخت" },
  { v: "band", label: "بازه قیمت هر گیگ" },
];

/** Hourly mismatch rate of the served replay and the expected band, both from GET /monitor/series (issue #25). */
export function RateChart({ version }: { version: number }) {
  const [metric, setMetric] = useState<Metric>("usage");
  const s = useApi<Series>(`/monitor/series?metric=${metric}&v=${version}`);
  const points = s.data?.points ?? [];
  const data = points.map((p) => ({
    t: p.start,
    rate: p.rate_bp,
    band: p.baseline_median_bp != null && p.baseline_upper_bp != null ? [p.baseline_median_bp, p.baseline_upper_bp] : null,
  }));
  const over = points.filter((p) => p.rate_bp != null && p.baseline_upper_bp != null && p.rate_bp > p.baseline_upper_bp).length;

  return (
    <Section
      title="نرخ مغایرت در زمان"
      note={s.data ? `هر نقطه یک ساعت؛ بازه مورد انتظار = میانه ۷ روز قبل تا آستانه robust z (${faNum(s.data.z_threshold)})` : undefined}
    >
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="شاخص">
        {METRICS.map((m) => (
          <button
            key={m.v}
            role="radio"
            aria-checked={metric === m.v}
            onClick={() => setMetric(m.v)}
            className={`min-h-9 rounded-full border px-3 text-xs font-semibold ${metric === m.v ? "border-brand bg-brand text-white" : "border-line text-ink-2"}`}
          >
            {m.label}
          </button>
        ))}
      </div>
      {s.status === "loading" ? (
        <Loading />
      ) : s.status === "error" ? (
        s.error.status === 404 ? <Empty>هنوز بازپخشی اجرا نشده است. یک بازپخش اجرا کنید.</Empty> : <ApiErrorBox error={s.error} onRetry={s.reload} />
      ) : points.length === 0 ? (
        <Empty>این شاخص در بازپخش فعلی رخدادی ندارد.</Empty>
      ) : (
        <>
          <div
            dir="ltr"
            className="h-[240px]"
            role="img"
            aria-label={`نرخ مغایرت ساعتی ${METRICS.find((m) => m.v === metric)?.label}؛ ${faNum(over)} ساعت بالاتر از بازه مورد انتظار`}
          >
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={data} margin={{ left: 8, right: 8, top: 8, bottom: 4 }}>
                <CartesianGrid vertical={false} stroke="var(--line)" />
                <XAxis
                  dataKey="t"
                  reversed
                  minTickGap={60}
                  tickFormatter={(v: string) => faDateTime(v).split("،")[0]}
                  tick={{ fontSize: 11, fill: "var(--muted)" }}
                />
                <YAxis orientation="right" width={56} tickFormatter={(v: number) => bpPercent(v, 1)} tick={{ fontSize: 11, fill: "var(--muted)" }} />
                <Tooltip
                  labelFormatter={(v) => faDateTime(String(v))}
                  formatter={(v, name) => [Array.isArray(v) ? `${bpPercent(v[0])} تا ${bpPercent(v[1])}` : bpPercent(Number(v)), name === "rate" ? "نرخ مغایرت" : "بازه مورد انتظار"]}
                  contentStyle={{ direction: "rtl", fontFamily: "var(--font-sans)", borderRadius: 10, borderColor: "var(--line)" }}
                />
                <Area dataKey="band" stroke="none" fill="var(--ok)" fillOpacity={0.15} isAnimationActive={false} connectNulls={false} />
                <Line dataKey="rate" stroke="var(--stop)" strokeWidth={1.5} dot={false} isAnimationActive={false} connectNulls={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          <p className="text-xs text-muted">
            {faNum(points.length)} ساعت · {faNum(over)} ساعت بالاتر از بازه مورد انتظار · منبع: <span className="ltr-code">GET /monitor/series</span>
          </p>
        </>
      )}
    </Section>
  );
}
