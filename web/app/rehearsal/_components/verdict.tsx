import { faNum, rial } from "@/lib/format";
import { cn } from "@/lib/utils";
import { versionLabel, type Report } from "./types";

export function Verdict({ report }: { report: Report }) {
  const blocked = report.readiness === "blocked";
  const total = Object.values(report.counts).reduce((a, b) => a + (b ?? 0), 0);
  const failedRules = [...new Set(report.failures.map((f) => f.rule_id).filter(Boolean))] as string[];
  const counts = [
    { k: "pass", label: "عبور", cls: "text-ok-ink" },
    { k: "fail", label: "شکست", cls: (report.counts.fail ?? 0) > 0 ? "text-stop-ink" : "text-ok-ink" },
    { k: "unknown", label: "نامعلوم", cls: "text-warn-ink" },
    { k: "error", label: "خطای اجرا", cls: "text-muted" },
  ] as const;

  return (
    <section
      className={cn(
        "flex flex-wrap items-center justify-between gap-6 rounded-[22px] border-2 px-7 py-6 animate-card-in",
        blocked ? "border-stop bg-[#FFF1F1] text-[#5C1013]" : "border-ok bg-[#ECFBF6] text-[#06352C]",
      )}
    >
      <div className="flex min-w-0 flex-[1_1_420px] items-center gap-5">
        <span
          aria-hidden="true"
          className={cn(
            "flex size-16 shrink-0 items-center justify-center rounded-full text-3xl font-black text-white",
            blocked ? "bg-stop animate-alert-pulse" : "bg-ok",
          )}
        >
          {blocked ? "!" : "✓"}
        </span>
        <div className="flex min-w-0 flex-col gap-1.5">
          <span className="text-2xl font-black">{blocked ? "متوقف — آماده عرضه نیست" : "آماده عرضه"}</span>
          <span className="text-sm leading-7">
            {versionLabel(report.sut_version)} · <span className="ltr-code">{report.rehearsal_id}</span>
            {blocked && total === 0 ? (
              <>
                {" — "}
                از قواعد این قاعده‌نامه هیچ تستی ساخته نشد، پس چیزی بررسی نشده است.
                {report.uncovered_rules.length > 0 && (
                  <>
                    {" "}قواعد بدون تست: <span className="ltr-code">{report.uncovered_rules.join("، ")}</span>.
                  </>
                )}{" "}
                قواعد را در صفحه بخشنامه بازبینی کنید.
              </>
            ) : blocked ? (
              <>
                {" — "}
                {faNum(report.failures.length)} تست در {faNum(failedRules.length)} قاعده شکست خورد؛ اختلاف برآوردی{" "}
                {rial(report.estimated_delta_irr)}.
              </>
            ) : (
              <> — هیچ تست مسدودکننده‌ای شکست نخورد.</>
            )}
          </span>
        </div>
      </div>
      <dl className="flex flex-wrap gap-7">
        {counts.map((c) => (
          <div key={c.k} className="flex flex-col-reverse items-center">
            <dt className="text-xs font-semibold opacity-80">{c.label}</dt>
            <dd className={cn("text-3xl leading-tight font-black", c.cls)}>{faNum(report.counts[c.k])}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
