"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { ApiErrorBox, Loading, stateValue } from "@/components/ui/api-status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, Section, Stat } from "@/components/ui/section";
import { useApi } from "@/hooks/use-api";
import type { Schema } from "@/lib/api";
import { bpPercent, faDateTime, faNum, toman } from "@/lib/format";
import { cn } from "@/lib/utils";

type Audit = Schema<"AuditEvent">;
type Job = Schema<"Job">;
interface Verify {
  ok: boolean | null; // null: nothing to check (mock mode); reason says why
  entries: number;
  first_bad_seq: number | null;
  reason: string | null;
}

const JOB_STATE: Record<Job["state"], { label: string; tone: "ok" | "stop" | "info" | "neutral" }> = {
  queued: { label: "در صف", tone: "neutral" },
  running: { label: "در حال اجرا", tone: "info" },
  done: { label: "تمام", tone: "ok" },
  failed: { label: "شکست", tone: "stop" },
};

/** Audit log (append-only, hash-chained), token cost per call in tomans, jobs. `?object=` filters by object_ref. */
export function TracesView() {
  const router = useRouter();
  const params = useSearchParams();
  const object = params.get("object") ?? params.get("trace") ?? "";
  const action = params.get("action") ?? "";
  const [o, setO] = useState(object);
  const [a, setA] = useState(action);

  const q = new URLSearchParams({ limit: "300" });
  if (object) q.set("object_ref", object);
  if (action) q.set("action", action);
  const audit = useApi<Audit[]>(`/audit?${q}`);
  const verify = useApi<Verify>("/audit/verify");
  const jobs = useApi<Job[]>("/jobs?limit=50");

  const rows = audit.data ?? [];
  const tokens = rows.reduce((s, e) => s + e.tokens_in + e.tokens_out, 0);
  const cost = rows.reduce((s, e) => s + e.cost_irr, 0);
  const llmCalls = rows.filter((e) => e.action === "llm.call").length;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="رویدادهای نمایش‌داده‌شده" value={stateValue(audit, () => faNum(rows.length)).value} source="GET /audit" />
        <Stat label="فراخوانی مدل" value={stateValue(audit, () => faNum(llmCalls)).value} tone="info" source="action = llm.call" />
        <Stat label="توکن (ورودی + خروجی)" value={stateValue(audit, () => faNum(tokens)).value} source="جمع tokens_in + tokens_out" />
        <Stat label="هزینه واقعی مدل" value={stateValue(audit, () => toman(cost)).value} source="جمع cost_irr ÷ ۱۰" />
      </div>

      <Section
        title="زنجیره ممیزی"
        note="لاگ فقط‌افزودنی با hash زنجیره‌ای"
        action={
          verify.status === "ok" && verify.data.ok === null ? (
            <Badge tone="warn">{verify.data.reason ?? "زنجیره بررسی نشد"}</Badge>
          ) : verify.status === "ok" ? (
            <Badge tone={verify.data.ok ? "ok" : "stop"}>
              {verify.data.ok
                ? `سالم · ${faNum(verify.data.entries)} ردیف`
                : `شکسته از ردیف ${faNum(verify.data.first_bad_seq)}${verify.data.reason ? ` — ${verify.data.reason}` : ""}`}
            </Badge>
          ) : verify.status === "error" ? (
            <Badge tone="warn">بررسی زنجیره ناموفق ({verify.error.userMessage})</Badge>
          ) : null
        }
      >
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            const p = new URLSearchParams();
            if (o.trim()) p.set("object", o.trim());
            if (a.trim()) p.set("action", a.trim());
            router.replace(`/traces${p.size ? `?${p}` : ""}`, { scroll: false });
          }}
        >
          <label className="flex flex-col gap-1.5 text-xs font-semibold text-muted">
            شیء (object_ref)
            <input value={o} onChange={(e) => setO(e.target.value)} dir="ltr" placeholder="INC-0001" className="ltr-code min-h-11 rounded-xl border border-line bg-card px-3 text-sm text-ink" />
          </label>
          <label className="flex flex-col gap-1.5 text-xs font-semibold text-muted">
            عمل (action)
            <input value={a} onChange={(e) => setA(e.target.value)} dir="ltr" placeholder="llm.call" className="ltr-code min-h-11 rounded-xl border border-line bg-card px-3 text-sm text-ink" />
          </label>
          <Button type="submit" variant="secondary">
            فیلتر
          </Button>
        </form>

        {audit.status === "loading" ? (
          <Loading />
        ) : audit.status === "error" ? (
          <ApiErrorBox error={audit.error} onRetry={audit.reload} />
        ) : rows.length === 0 ? (
          <Empty>رویدادی نیست.</Empty>
        ) : (
          <div className="relative overflow-x-auto">
            <table className="w-full min-w-[880px] border-collapse text-[12.5px]">
              <thead>
                <tr className="border-b border-line text-right text-xs text-muted">
                  <th className="px-2 py-2.5 font-semibold">زمان</th>
                  <th className="px-2 py-2.5 font-semibold">کنشگر</th>
                  <th className="px-2 py-2.5 font-semibold">عمل</th>
                  <th className="px-2 py-2.5 font-semibold">شیء</th>
                  <th className="px-2 py-2.5 font-semibold">توکن ورودی / خروجی</th>
                  <th className="px-2 py-2.5 font-semibold">هزینه</th>
                  <th className="px-2 py-2.5 font-semibold">hash</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((e) => {
                  const kind = e.actor.split(":")[0];
                  return (
                    <tr key={e.hash} className="border-b border-line align-top last:border-0">
                      <td className="px-2 py-2.5 whitespace-nowrap text-muted">{faDateTime(e.at)}</td>
                      <td className="px-2 py-2.5">
                        <span
                          className={cn(
                            "ltr-code rounded-md px-1.5 py-0.5 text-[11.5px]",
                            kind === "human" ? "bg-ok-soft text-ok-ink" : kind === "model" ? "bg-ai-soft text-ai-ink" : "bg-info-soft text-info-ink",
                          )}
                        >
                          {e.actor}
                        </span>
                      </td>
                      <td className="px-2 py-2.5">
                        <span className="ltr-code">{e.action}</span>
                        {Object.keys(e.detail).length > 0 && (
                          <details>
                            <summary className="cursor-pointer text-[11px] text-info-ink">جزئیات</summary>
                            <pre className="ltr-code mt-1 max-w-md overflow-x-auto rounded-lg bg-bg p-2 text-left text-[11px]">{JSON.stringify(e.detail, null, 1)}</pre>
                          </details>
                        )}
                      </td>
                      <td className="px-2 py-2.5">
                        <button type="button" onClick={() => { setO(e.object_ref); router.replace(`/traces?object=${encodeURIComponent(e.object_ref)}`, { scroll: false }); }} className="ltr-code text-info-ink hover:underline">
                          {e.object_ref}
                        </button>
                      </td>
                      <td className="px-2 py-2.5">
                        {e.tokens_in || e.tokens_out ? `${faNum(e.tokens_in)} / ${faNum(e.tokens_out)}` : "—"}
                      </td>
                      <td className="px-2 py-2.5 whitespace-nowrap">{e.cost_irr ? toman(e.cost_irr) : "—"}</td>
                      <td className="px-2 py-2.5">
                        <span className="ltr-code text-[11px] text-muted-2" title={e.hash}>
                          {e.hash.slice(0, 10)}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <Section title="jobها" note="صف کار با SELECT … FOR UPDATE SKIP LOCKED">
        {jobs.status === "loading" ? (
          <Loading />
        ) : jobs.status === "error" ? (
          <ApiErrorBox error={jobs.error} onRetry={jobs.reload} />
        ) : jobs.data.length === 0 ? (
          <Empty>jobی در صف ثبت نشده است (اجراهای هم‌زمان API در این جدول نمی‌آیند).</Empty>
        ) : (
          <ul className="flex flex-col">
            {jobs.data.map((j) => (
              <li key={j.job_id} className="flex flex-wrap items-center gap-3 border-b border-line py-2.5 text-[13px] last:border-0">
                <span className="ltr-code font-semibold">{j.job_id}</span>
                <span className="ltr-code text-xs text-muted">{j.type}</span>
                <Badge tone={JOB_STATE[j.state].tone}>{JOB_STATE[j.state].label}</Badge>
                <span className="text-xs text-muted">{bpPercent(j.progress_bp, 0)}</span>
                {j.result_ref && <span className="ltr-code text-xs text-info-ink">{j.result_ref}</span>}
                {j.error && <span className="text-xs text-stop-ink">{j.error}</span>}
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
