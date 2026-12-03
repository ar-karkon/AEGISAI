"use client";

import Link from "next/link";
import { useState } from "react";
import { faDigits, faNum, rial } from "@/lib/format";
import type { TestResult } from "./types";
import { TestValue } from "./value";
import { scrollRegion } from "@/lib/a11y";

const PAGE = 20;

export function FailureTable({ failures }: { failures: TestResult[] }) {
  const [shown, setShown] = useState(PAGE);
  const rows = failures.slice(0, shown);

  return (
    <section className="flex flex-col gap-4 rounded-card border border-line bg-card p-5 animate-card-in">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-extrabold">تست‌های شکست‌خورده</h2>
        <span className="text-xs text-muted">
          {faNum(rows.length)} از {faNum(failures.length)}
        </span>
      </div>
      <div className="relative overflow-x-auto" {...scrollRegion("جدول تست‌های شکست‌خورده")}>
        <table className="w-full min-w-[760px] border-collapse text-[13px]">
          <thead>
            <tr className="border-b border-line text-right text-xs text-muted">
              <th className="px-2 py-2.5 font-semibold">تست</th>
              <th className="px-2 py-2.5 font-semibold">قاعده</th>
              <th className="px-2 py-2.5 font-semibold">مورد انتظار (مرجع)</th>
              <th className="px-2 py-2.5 font-semibold">واقعی (سیستم)</th>
              <th className="px-2 py-2.5 font-semibold">اختلاف هر فروش</th>
              <th className="px-2 py-2.5 font-semibold">بند</th>
              <th className="px-2 py-2.5 font-semibold">
                <span className="sr-only">ردپا</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((f) => (
              <tr key={f.test_id} className="border-b border-line last:border-0">
                <td className="px-2 py-3">
                  <span className="ltr-code text-xs text-info-ink">{f.test_id}</span>
                </td>
                <td className="px-2 py-3">
                  <span className="ltr-code text-xs">{f.rule_id ?? "—"}</span>
                </td>
                <td className="px-2 py-3 font-semibold text-ok-ink">
                  <TestValue v={f.expected} />
                </td>
                <td className="px-2 py-3 font-semibold text-stop-ink">
                  <TestValue v={f.actual} />
                </td>
                <td className="px-2 py-3 font-semibold">{rial(f.delta_irr)}</td>
                <td className="px-2 py-3" title={f.source?.quote ?? undefined}>
                  {f.source ? (
                    <>
                      §{faDigits(f.source.clause_no)} <span className="ltr-code text-[11px] text-muted-2">{f.source.document_id}</span>
                    </>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="px-2 py-3">
                  {f.trace_id ? (
                    <Link href={`/traces?object=${encodeURIComponent(f.trace_id)}`} className="ltr-code inline-flex min-h-11 items-center text-xs text-info-ink hover:underline">
                      trace
                    </Link>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {shown < failures.length && (
        <button
          type="button"
          onClick={() => setShown((n) => n + PAGE * 5)}
          className="min-h-11 self-center rounded-lg border border-line px-5 text-sm font-semibold text-ink-2 hover:bg-bg"
        >
          نمایش بیشتر
        </button>
      )}
    </section>
  );
}
