"use client";

import Link from "next/link";
import { ApiErrorBox, Loading } from "@/components/ui/api-status";
import { Empty, Section } from "@/components/ui/section";
import { useApi } from "@/hooks/use-api";
import type { Schema } from "@/lib/api";
import { faDigits, faNum, rial } from "@/lib/format";
import { cn } from "@/lib/utils";

type Report = Schema<"RehearsalReport">;

const VERSION: Record<Report["sut_version"], string> = { normal: "نسخه عادی", buggy: "نسخه خطادار", fixed: "نسخه اصلاح‌شده" };

/** «آخرین پیش‌آزمون» card of the overview: the newest finished rehearsal job's report, as the API gives it. */
export function LastRehearsal({ rehearsalId, jobsState }: { rehearsalId: string | null; jobsState: "loading" | "ok" | "error" }) {
  const rep = useApi<Report>(rehearsalId ? `/rehearsals/${encodeURIComponent(rehearsalId)}/report` : null);
  const href = rehearsalId ? `/rehearsal?report=${encodeURIComponent(rehearsalId)}` : "/rehearsal";
  return (
    <Section
      title="آخرین پیش‌آزمون"
      action={
        <Link href={href} className="inline-flex min-h-11 items-center text-sm font-semibold text-info-ink hover:underline">
          {rehearsalId ? "گزارش کامل" : "اجرای پیش‌آزمون"}
        </Link>
      }
    >
      {jobsState === "loading" || (rehearsalId && rep.status === "loading") ? (
        <Loading />
      ) : jobsState === "error" ? (
        // without the job list we do not know whether a rehearsal ran; never claim that none did
        <Empty>فهرست کارها بارگذاری نشد؛ آخرین پیش‌آزمون معلوم نیست. صفحه را دوباره باز کنید.</Empty>
      ) : !rehearsalId ? (
        <Empty>هنوز پیش‌آزمونی در این جلسه اجرا نشده است.</Empty>
      ) : rep.status === "error" ? (
        <ApiErrorBox error={rep.error} onRetry={rep.reload} />
      ) : rep.status === "ok" ? (
        <Body r={rep.data} />
      ) : null}
    </Section>
  );
}

function Body({ r }: { r: Report }) {
  const blocked = r.readiness === "blocked";
  const total = Object.values(r.counts).reduce((a, b) => a + b, 0);
  const first = r.failures[0];
  const counts: { k: string; label: string; cls: string }[] = [
    { k: "pass", label: "عبور", cls: "text-ok-ink" },
    { k: "fail", label: "شکست", cls: "text-stop-ink" },
    { k: "unknown", label: "نامعلوم", cls: "text-warn-ink" },
    { k: "error", label: "خطای اجرا", cls: "text-muted" },
  ];
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <span className={cn("rounded-xl px-4 py-2 text-lg font-black", blocked ? "bg-stop-soft text-stop-ink" : "bg-ok-soft text-ok-ink")}>
          {blocked ? "متوقف" : "آماده عرضه"}
        </span>
        <span className="text-[13px] text-muted">
          {faNum(total)} تست · {VERSION[r.sut_version]} · <span className="ltr-code">{r.rehearsal_id}</span>
        </span>
      </div>
      <dl className="grid grid-cols-4 gap-2 text-center">
        {counts.map((c) => (
          <div key={c.k} className="flex flex-col-reverse rounded-xl bg-bg py-2">
            <dt className="text-[11.5px] text-muted">{c.label}</dt>
            <dd className={cn("text-lg font-extrabold", c.cls)}>{faNum(r.counts[c.k] ?? 0)}</dd>
          </div>
        ))}
      </dl>
      {first ? (
        <p className="text-[13px] leading-7">
          <span className="text-muted">نخستین علت توقف: </span>
          <span className="ltr-code font-semibold">{first.rule_id}</span> — مورد انتظار <b>{money(first.expected)}</b>، واقعی{" "}
          <b className="text-stop-ink">{money(first.actual)}</b>
          {first.source && (
            <span className="text-muted">
              {" "}
              (بند {faDigits(first.source.clause_no)} <span className="ltr-code">{first.source.document_id}</span>)
            </span>
          )}
          ؛ اختلاف برآوردی کل {rial(r.estimated_delta_irr)}.
        </p>
      ) : (
        <p className="text-[13px] text-muted">هیچ تستی شکست نخورد.</p>
      )}
    </div>
  );
}

/** expected/actual are any JSON in the contract; a number there is an amount in rials. */
function money(v: unknown): string {
  return typeof v === "number" ? rial(v) : v == null ? "—" : JSON.stringify(v);
}
