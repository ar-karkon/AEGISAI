"use client";

import { ApiText } from "@/components/ui/api-text";
import Link from "next/link";
import { useState } from "react";
import { ApiErrorBox } from "@/components/ui/api-status";
import { ProposalBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ApiError, post } from "@/lib/api";
import { faNum } from "@/lib/format";
import { cn } from "@/lib/utils";
import { VERDICT, type Incident } from "./types";

/**
 * The agent proposes; only a person confirms a cause (POST /incidents/{id}/confirm).
 * The button records the human decision — it never confirms anything by itself.
 */
export function ConfirmPanel({ incident, onConfirmed }: { incident: Incident; onConfirmed: (i: Incident) => void }) {
  const hyps = [...incident.hypotheses].sort((a, b) => a.rank - b.rank);
  const top = hyps.find((h) => h.verdict === "supported") ?? hyps[0];
  const [rank, setRank] = useState<number | null>(top?.rank ?? null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const confirmed = incident.confirmed_rank != null;
  const chosen = hyps.find((h) => h.rank === (confirmed ? incident.confirmed_rank : rank));

  async function confirm() {
    if (rank == null) return;
    setBusy(true);
    setError(null);
    try {
      onConfirmed(await post<Incident>(`/incidents/${encodeURIComponent(incident.incident_id)}/confirm`, { rank, by: "sales_expert" }));
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "/confirm", String(e)));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="flex flex-col gap-3 rounded-card border-2 border-ai/50 bg-ai-soft/40 p-5 animate-card-in">
      <ProposalBadge className="self-start" />
      {top ? (
        <>
          <span className="text-[15px] leading-7 font-extrabold">علت پیشنهادی: {top.cause}</span>
          <span className="text-[13px] leading-6 text-ink-2">
            {faNum(top.supporting.length)} شاهد موافق · {faNum(top.contradicting.length)} مخالف · {faNum(top.missing.length)} گم‌شده. AEGIS علت را
            تأیید نمی‌کند؛ شما تأیید می‌کنید.
          </span>

          {!confirmed && hyps.length > 1 && (
            <fieldset className="flex flex-col gap-1.5">
              <legend className="mb-1 text-xs font-semibold text-muted">کدام فرضیه را تأیید می‌کنید؟</legend>
              {hyps.map((h) => (
                <label key={h.rank} className="flex min-h-11 cursor-pointer items-center gap-2.5 rounded-xl bg-card px-3 text-[13px]">
                  <input type="radio" name="rank" checked={rank === h.rank} onChange={() => setRank(h.rank)} className="size-4 accent-[var(--brand)]" />
                  <span className="font-bold">{faNum(h.rank)}.</span>
                  <ApiText className="flex-1" text={h.cause} />
                  <span className="text-[11px] text-muted">{VERDICT[h.verdict].label}</span>
                </label>
              ))}
            </fieldset>
          )}

          {confirmed ? (
            <div className="flex flex-col gap-2 rounded-xl bg-ok-soft p-3 text-[13px] text-ok-ink">
              <span className="font-bold">
                علت {faNum(incident.confirmed_rank)} تأیید شد{chosen ? `: ${chosen.cause}` : ""}
              </span>
              {incident.confirmed_by && (
                <span>
                  تأییدکننده: <span className="ltr-code">{incident.confirmed_by}</span>
                </span>
              )}
            </div>
          ) : (
            <Button onClick={confirm} disabled={busy || rank == null} className={cn("self-stretch")}>
              {busy ? "در حال ثبت…" : `تأیید علت ${rank != null ? faNum(rank) : ""} — تصمیم شما`}
            </Button>
          )}
          {error && <ApiErrorBox error={error} />}
          {confirmed && (
            <Link
              href={`/memory?incident=${encodeURIComponent(incident.incident_id)}`}
              className="inline-flex min-h-11 items-center text-sm font-bold text-info-ink hover:underline"
            >
              ساخت تست از این حادثه ←
            </Link>
          )}
        </>
      ) : (
        <span className="text-sm text-muted">فرضیه‌ای برای تأیید نیست.</span>
      )}
    </section>
  );
}
