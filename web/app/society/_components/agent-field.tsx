"use client";

import { useMemo, useState } from "react";
import type { Schema } from "@/lib/api";
import { bpPercent, faNum, toman } from "@/lib/format";

type Agent = Schema<"SocietyAgent">;

const AGE_FA: Record<string, string> = { "15-29": "۱۵ تا ۲۹", "30-64": "۳۰ تا ۶۴", "65+": "۶۵+" };

/** Every simulated subscriber as one dot, grouped by expenditure decile (rows), animated in on load. */
export function AgentField({ agents, tone }: { agents: Agent[]; tone: "ok" | "stop" }) {
  const [hover, setHover] = useState<Agent | null>(null);
  const rows = useMemo(() => {
    const by = new Map<number, Agent[]>();
    for (const a of agents) by.set(a.decile, [...(by.get(a.decile) ?? []), a]);
    return [...by.entries()].sort((x, y) => x[0] - y[0]).map(([d, list]) => ({ d, list: list.sort((a, b) => b.p_offer_bp - a.p_offer_bp) }));
  }, [agents]);
  // one block per decile (decile 1 on the right), each block `per` dots wide, filled top-down by probability
  const per = agents.length > 2500 ? 14 : 10;
  const r = agents.length > 2500 ? 3 : 4;
  const gap = r * 2 + 2;
  const blockW = per * gap;
  const blockGap = gap * 1.6;
  const tall = Math.max(...rows.map((row) => Math.ceil(row.list.length / per)));
  const W = rows.length * (blockW + blockGap);
  const H = tall * gap + 22;
  const on = tone === "ok" ? "var(--ok)" : "var(--stop)";
  const chosen = agents.filter((a) => a.chooses_offer).length;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-4 text-xs text-muted">
        <span className="flex items-center gap-1.5"><i className="inline-block size-2.5 rounded-full" style={{ background: on }} />انتخاب پیشنهاد: {faNum(chosen)}</span>
        <span className="flex items-center gap-1.5"><i className="inline-block size-2.5 rounded-full bg-line" />ماندن روی بسته فعلی: {faNum(agents.length - chosen)}</span>
        <span className="ms-auto">ستون‌ها: دهک ۱ (راست، کم‌هزینه‌ترین) تا دهک ۱۰ (چپ)؛ در هر ستون بالاتر = احتمال بیشتر</span>
      </div>
      <div className="relative overflow-x-auto">
        <svg role="img" aria-label={`${faNum(agents.length)} ایجنت؛ ${faNum(chosen)} پیشنهاد را انتخاب کردند`} viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[640px]">
          {rows.map((row, ri) => {
            const x0 = W - (ri + 1) * (blockW + blockGap) + blockGap / 2;
            return (
              <g key={row.d}>
                {row.list.map((a, i) => (
                  <circle
                    key={a.id}
                    cx={x0 + blockW - ((i % per) * gap + gap / 2)}
                    cy={Math.floor(i / per) * gap + gap / 2}
                    r={r}
                    fill={a.chooses_offer ? on : "var(--line)"}
                    style={{ animation: "dot-in 0.45s ease-out both", animationDelay: `${Math.min(ri * 90 + Math.floor(i / per) * 18, 1800)}ms` }}
                    onMouseEnter={() => setHover(a)}
                    onMouseLeave={() => setHover(null)}
                  />
                ))}
                <text x={x0 + blockW / 2} y={H - 4} textAnchor="middle" fontSize={11} fill="var(--muted)">دهک {faNum(row.d)}</text>
              </g>
            );
          })}
        </svg>
        <style>{`@keyframes dot-in{from{opacity:0;transform:scale(.2)}to{opacity:1;transform:scale(1)}} circle{transform-box:fill-box;transform-origin:center}`}</style>
      </div>
      <p className="min-h-6 text-xs text-ink-2" aria-live="polite">
        {hover ? (
          <>
            ایجنت <span className="ltr-code">#{faNum(hover.id)}</span> · {AGE_FA[hover.age_group]} ساله · {hover.area === "urban" ? "شهر" : "روستا"} · دهک {faNum(hover.decile)} ·
            نیاز {faNum(Math.round(hover.need_gb))} گیگ در ماه · بودجه {toman(hover.budget_irr)} · بسته فعلی {hover.current_package} · احتمال انتخاب پیشنهاد {bpPercent(hover.p_offer_bp, 0)}
          </>
        ) : (
          "نشانگر را روی یک نقطه ببرید تا مشخصات آن ایجنت را ببینید."
        )}
      </p>
    </div>
  );
}
