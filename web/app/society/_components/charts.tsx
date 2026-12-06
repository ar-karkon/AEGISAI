"use client";

import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Section } from "@/components/ui/section";
import type { Schema } from "@/lib/api";
import { bpPercent, faNum } from "@/lib/format";

type Scenario = Schema<"SocietyScenario">;
type Share = Schema<"SocietyShare">;
type Shift = Schema<"SocietyPackageShift">;

const tip = { direction: "rtl" as const, fontFamily: "var(--font-sans)", borderRadius: 10, borderColor: "var(--line)" };
const pct = (v: number) => bpPercent(v, 0);

export function Diffusion({ base, alt }: { base: Scenario; alt: Scenario | null }) {
  const data = base.diffusion.map((p, i) => ({ m: p.month, base: p.cumulative_adoption_bp, alt: alt?.diffusion[i]?.cumulative_adoption_bp }));
  return (
    <Section title="پذیرش در طول زمان" note="مدل Bass · ماه پس از عرضه">
      <div dir="ltr" className="h-[240px]" role="img" aria-label={`پذیرش پس از ${faNum(data.length)} ماه: ${pct(data.at(-1)?.base ?? 0)}`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ left: 8, right: 16, top: 8, bottom: 4 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis dataKey="m" tickFormatter={(v: number) => faNum(v)} tick={{ fontSize: 11, fill: "var(--muted)" }} />
            <YAxis orientation="right" tickFormatter={pct} tick={{ fontSize: 11, fill: "var(--muted)" }} width={48} />
            <Tooltip formatter={(v, n) => [pct(Number(v)), n === "base" ? "قیمت درست" : "یک صفر کمتر"]} labelFormatter={(m) => `ماه ${faNum(Number(m))}`} contentStyle={tip} />
            <Line type="monotone" dataKey="base" stroke="var(--ok)" strokeWidth={2.5} dot={false} animationDuration={1200} />
            {alt && <Line type="monotone" dataKey="alt" stroke="var(--stop)" strokeWidth={2.5} strokeDasharray="5 4" dot={false} animationDuration={1200} />}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Section>
  );
}

export function ByGroup({ title, base, alt, compact }: { title: string; base: Share[]; alt: Share[] | null; compact?: boolean }) {
  const data = base.map((s, i) => ({ label: s.label, base: s.adoption_bp, alt: alt?.[i]?.adoption_bp, n: s.n_agents }));
  return (
    <Section title={title} note={compact ? undefined : "سهم مشترکانی که پیشنهاد را انتخاب می‌کنند"}>
      <div dir="ltr" className={compact ? "h-[200px]" : "h-[240px]"} role="img" aria-label={data.map((d) => `${d.label}: ${pct(d.base)}`).join("، ")}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ left: 8, right: 8, top: 8, bottom: 4 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis dataKey="label" reversed interval={0} tick={{ fontSize: 10, fill: "var(--ink-2)" }} />
            <YAxis orientation="right" tickFormatter={pct} tick={{ fontSize: 11, fill: "var(--muted)" }} width={44} />
            <Tooltip formatter={(v, n) => [pct(Number(v)), n === "base" ? "قیمت درست" : "یک صفر کمتر"]} contentStyle={tip} cursor={{ fill: "var(--bg)" }} />
            {alt && <Legend formatter={(v) => (v === "base" ? "قیمت درست" : "یک صفر کمتر")} wrapperStyle={{ fontSize: 11, direction: "rtl" }} />}
            <Bar dataKey="base" fill="var(--ok)" radius={[5, 5, 0, 0]} animationDuration={900} />
            {alt && <Bar dataKey="alt" fill="var(--stop)" radius={[5, 5, 0, 0]} animationDuration={900} />}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Section>
  );
}

/** Which current packages lose (cannibalisation) and how much the offer takes. */
export function Shifts({ shifts }: { shifts: Shift[] }) {
  const rows = shifts.slice(0, 7);
  const max = Math.max(1, ...rows.map((s) => Math.max(s.share_before_bp, s.share_after_bp)));
  return (
    <Section title="جابه‌جایی بین بسته‌ها" note="سهم پیش → پس از پیشنهاد">
      <ul className="flex flex-col gap-2.5">
        {rows.map((s) => {
          const d = s.share_after_bp - s.share_before_bp;
          return (
            <li key={s.package} className="flex flex-col gap-1">
              <div className="flex items-baseline justify-between gap-2 text-[12.5px]">
                <span className="truncate font-semibold text-ink-2">{s.package}</span>
                <span className={d < 0 ? "text-stop-ink" : "text-ok-ink"}>{pct(s.share_before_bp)} ← {pct(s.share_after_bp)}</span>
              </div>
              <div className="relative h-2 rounded-full bg-bg">
                <div className="absolute inset-y-0 end-0 rounded-full bg-line" style={{ width: `${(s.share_before_bp / max) * 100}%` }} />
                <div className={`absolute inset-y-0 end-0 rounded-full ${d < 0 ? "bg-stop/70" : "bg-ok"} transition-all duration-700`} style={{ width: `${(s.share_after_bp / max) * 100}%` }} />
              </div>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}
