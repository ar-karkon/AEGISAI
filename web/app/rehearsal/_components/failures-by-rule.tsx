"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { faNum, rial } from "@/lib/format";
import type { TestResult } from "./types";

/** Failed tests and their per-sale difference, grouped by rule. Only what the report holds. */
export function FailuresByRule({ failures }: { failures: TestResult[] }) {
  const map = new Map<string, { rule: string; n: number; delta: number }>();
  for (const f of failures) {
    const k = f.rule_id ?? "—";
    const row = map.get(k) ?? { rule: k, n: 0, delta: 0 };
    row.n += 1;
    row.delta += Math.abs(f.delta_irr ?? 0);
    map.set(k, row);
  }
  const data = [...map.values()].sort((a, b) => b.n - a.n);

  return (
    <section className="flex flex-col gap-4 rounded-card border border-line bg-card p-5 animate-card-in">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-extrabold">شکست به تفکیک قاعده</h2>
        <span className="text-xs text-muted">تعداد تست شکست‌خورده</span>
      </div>
      {data.length === 0 ? (
        <p className="flex min-h-40 items-center justify-center rounded-xl bg-ok-soft text-sm font-semibold text-ok-ink">هیچ تستی شکست نخورد.</p>
      ) : (
        <div dir="ltr" className="h-[220px]" role="img" aria-label={data.map((d) => `${d.rule}: ${faNum(d.n)}`).join("، ")}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} layout="vertical" margin={{ left: 16, right: 8, top: 4, bottom: 4 }}>
              <CartesianGrid horizontal={false} stroke="var(--line)" />
              <XAxis type="number" reversed allowDecimals={false} tickFormatter={(v: number) => faNum(v)} tick={{ fontSize: 11, fill: "var(--muted)" }} />
              <YAxis type="category" orientation="right" dataKey="rule" width={150} tick={{ fontSize: 11, fill: "var(--ink-2)", fontFamily: "var(--font-mono)" }} />
              <Tooltip
                cursor={{ fill: "var(--bg)" }}
                formatter={(v, _n, item) => [`${faNum(Number(v))} تست · ${rial((item.payload as { delta: number }).delta)}`, "شکست"]}
                contentStyle={{ direction: "rtl", fontFamily: "var(--font-sans)", borderRadius: 10, borderColor: "var(--line)" }}
              />
              <Bar dataKey="n" fill="var(--stop)" radius={[0, 6, 6, 0]} barSize={18} animationDuration={900} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
