import Link from "next/link";
import { DASH, faDigits, faNum, rial } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Report } from "./types";

type Tone = "bad" | "ok" | "warn" | "n";
const TONE: Record<Tone, string> = { bad: "text-stop-ink", ok: "text-ok-ink", warn: "text-warn-ink", n: "text-ink" };

export function ReadinessReport({ report }: { report: Report }) {
  const failedRules = new Set(report.failures.map((f) => f.rule_id).filter(Boolean)).size;
  const unresolved = report.unresolved_clauses;
  const delta = report.estimated_delta_irr;

  const rows: { k: string; v: React.ReactNode; t: Tone }[] = [
    { k: "قاعده شکست‌خورده", v: faNum(failedRules), t: failedRules ? "bad" : "ok" },
    {
      k: "قاعده بدون پوشش تست",
      v: report.uncovered_rules.length ? <span className="ltr-code text-xs">{report.uncovered_rules.join(", ")}</span> : faNum(0),
      t: report.uncovered_rules.length ? "warn" : "ok",
    },
    {
      k: "ابهام حل‌نشده",
      v: unresolved.length ? `${faNum(unresolved.length)} (${unresolved.map((c) => `§${faDigits(c)}`).join("، ")})` : faNum(0),
      t: unresolved.length ? "warn" : "ok",
    },
    { k: "مبلغ اختلاف برآوردی", v: rial(delta), t: delta ? "bad" : delta === 0 ? "ok" : "n" },
    { k: "تست‌های حافظه اجراشده", v: faNum(report.memory_tests_run), t: "n" },
    { k: "زمان اجرا", v: report.duration_ms == null ? DASH : `${faNum(report.duration_ms)} میلی‌ثانیه`, t: "n" },
  ];

  return (
    <section className="flex flex-col gap-1 rounded-card border border-line bg-card p-5 animate-card-in">
      <h2 className="mb-2 text-base font-extrabold">گزارش آمادگی عرضه</h2>
      <dl className="flex flex-col">
        {rows.map((r) => (
          <div key={r.k} className="flex items-center justify-between gap-4 border-b border-line py-2.5 text-[13.5px] last:border-0">
            <dt className="text-muted">{r.k}</dt>
            <dd className={cn("font-extrabold", TONE[r.t])}>{r.v}</dd>
          </div>
        ))}
      </dl>
      <Link href="/monitor" className="mt-2 inline-flex min-h-11 items-center self-start text-sm font-semibold text-info-ink hover:underline">
        پس از عرضه: پایش ←
      </Link>
    </section>
  );
}
