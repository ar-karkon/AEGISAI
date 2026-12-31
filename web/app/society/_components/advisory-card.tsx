"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Section } from "@/components/ui/section";
import { get, type Schema } from "@/lib/api";
import { faDateTime, faNum, toman } from "@/lib/format";
import { percentRange } from "./sensitivity";

type Summary = Schema<"SocietyPanelSummary">;

const VERDICT = {
  go: { label: "از آستانه‌ها گذشت", tone: "ok" },
  stop: { label: "زیر آستانه", tone: "stop" },
  unclear: { label: "نامعلوم", tone: "warn" },
} as const;

/**
 * The latest AI-society panel, shown next to the correctness report. Advisory only: it never changes the rehearsal
 * verdict, and it is not tied to the campaign above — the offer it tested is named on the card. GET /society/panels.
 */
export function CommercialAdvisory() {
  const [latest, setLatest] = useState<Summary | null | undefined>(undefined); // undefined = loading or unavailable
  useEffect(() => {
    const ctrl = new AbortController();
    get<Summary[]>("/society/panels?limit=1", ctrl.signal).then((rows) => setLatest(rows[0] ?? null), () => setLatest(undefined));
    return () => ctrl.abort();
  }, []);
  if (latest === undefined) return null;
  return (
    <Section title="آزمون تجاری (جامعه هوش مصنوعی)" note="مشورتی؛ در حکم پیش‌آزمون شمرده نمی‌شود" action={<Link href="/society" className="text-xs font-bold text-info-ink underline">اجرای آزمون تجاری</Link>}>
      {latest === null ? (
        <p className="text-[13px] leading-7 text-muted">
          هنوز هیچ آزمون تجاری اجرا نشده است. پیش‌آزمون بالا می‌گوید عرضه «درست حساب می‌شود»؛ آزمون تجاری می‌پرسد «می‌فروشد یا نه».
        </p>
      ) : (
        <>
          <ul className="flex flex-col gap-2">
            {latest.variants.map((v) => {
              const range = v.calibrated_adoption ?? v.adoption;
              return (
                <li key={v.label} className="flex flex-wrap items-center gap-2 rounded-xl bg-bg p-3 text-[13px] leading-6">
                  <b>{v.offer.name}</b>
                  <span className="text-muted">{v.label} · {toman(v.offer.price_irr)}</span>
                  <span className="ms-auto">«می‌خرم»: <b>{percentRange(range.low_bp, range.high_bp)}</b> از {faNum(v.n_answered)} ایجنت</span>
                  {v.verdict ? <Badge tone={VERDICT[v.verdict].tone}>{VERDICT[v.verdict].label}</Badge> : <Badge>بدون آستانه</Badge>}
                </li>
              );
            })}
          </ul>
          <p className="flex flex-wrap items-center gap-2 text-[12px] leading-6 text-muted">
            <Badge tone={latest.calibrated ? "info" : "warn"}>{latest.calibrated ? "کالیبره‌شده" : "کالیبره‌نشده"}</Badge>
            آخرین اجرا {faDateTime(latest.finished_at)} · {faNum(latest.n_agents)} ایجنت، {faNum(latest.rounds)} دور. بسته آزموده‌شده روی همین کارت نوشته شده و
            به کمپین پیش‌آزمون بالا وصل نیست؛ سهم‌ها گفته ایجنت‌های مدل زبانی‌اند، نه پیش‌بینی فروش.
          </p>
        </>
      )}
    </Section>
  );
}
