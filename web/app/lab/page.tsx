"use client";

import Link from "next/link";
import { useState } from "react";
import { ApiErrorBox } from "@/components/ui/api-status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, Section } from "@/components/ui/section";
import { ApiError, get, post, type Schema } from "@/lib/api";
import { FAULTS, WHERE_LABEL, type Family } from "@/lib/faults";
import { DASH, UNMEASURED, faNum } from "@/lib/format";
import { cn } from "@/lib/utils";

type Injection = Schema<"FaultInjection">;
type Result = Schema<"FaultResult">;

// generator overrides the API accepts (app/faults.py): F2 = domestic service id, F5 = sales channel
const TARGET_HINT: Partial<Record<Family, { label: string; placeholder: string; options?: string[] }>> = {
  F2: { label: "شناسه سرویس داخلی (اختیاری)", placeholder: "DS-MSG-A" },
  F5: { label: "کانال فروش (اختیاری)", placeholder: "app", options: ["app", "ussd", "web", "dealer"] },
};

/**
 * «خطا را خودتان بسازید» (design/screens/DataLab.dc.html). Demo only: the API answers 404 unless AEGIS_DEMO=1.
 * The injected fault is written where detection code cannot read it; the result compares afterwards.
 */
export default function Page() {
  const [family, setFamily] = useState<Family>("F2");
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [made, setMade] = useState<Injection[]>([]);
  const [results, setResults] = useState<Record<string, Result | "loading">>({});
  const hint = TARGET_HINT[family];

  async function inject() {
    setBusy(true);
    setError(null);
    try {
      const f = await post<Injection>("/faults", { family, ...(hint && target.trim() ? { target: target.trim() } : {}) });
      setMade((m) => [f, ...m]);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "/faults", String(e)));
    } finally {
      setBusy(false);
    }
  }

  async function check(id: string) {
    setResults((r) => ({ ...r, [id]: "loading" }));
    setError(null);
    try {
      const res = await get<Result>(`/faults/${encodeURIComponent(id)}/result`);
      setResults((r) => ({ ...r, [id]: res }));
    } catch (e) {
      setResults((r) => {
        const { [id]: _drop, ...rest } = r;
        void _drop;
        return rest;
      });
      setError(e instanceof ApiError ? e : new ApiError(0, "/faults", String(e)));
    }
  }

  return (
    <div className="grid gap-5 xl:grid-cols-[380px_1fr]">
      <Section title="تزریق خطا">
        <p className="-mt-2 text-xs leading-5 text-muted">
          یک سناریوی ۳۰ روزه تازه با خطای انتخابی در زمانی که به AEGIS گفته نمی‌شود ساخته می‌شود. فقط در حالت دمو (<span className="ltr-code">AEGIS_DEMO=1</span>).
        </p>
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-xs font-semibold text-muted">خانواده خطا</legend>
          {FAULTS.map((f) => (
            <label
              key={f.code}
              className={cn(
                "flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border px-3 py-2 text-[13px]",
                family === f.code ? "border-info bg-info-soft" : "border-line hover:bg-bg",
              )}
            >
              <input type="radio" name="family" checked={family === f.code} onChange={() => { setFamily(f.code); setTarget(""); }} className="size-4" />
              <span className="ltr-code font-bold">{f.code}</span>
              <span className="flex-1">{f.name}</span>
            </label>
          ))}
        </fieldset>
        {hint && (
          <label className="flex flex-col gap-1.5 text-xs font-semibold text-muted">
            {hint.label}
            {hint.options ? (
              <select value={target} onChange={(e) => setTarget(e.target.value)} className="ltr-code min-h-11 rounded-xl border border-line bg-card px-3 text-sm text-ink">
                <option value="">پیش‌فرض مولد</option>
                {hint.options.map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </select>
            ) : (
              <input
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                dir="ltr"
                placeholder={hint.placeholder}
                className="ltr-code min-h-11 rounded-xl border border-line bg-card px-3 text-sm text-ink"
              />
            )}
          </label>
        )}
        <Button onClick={inject} disabled={busy}>
          {busy ? "در حال ساخت سناریو…" : "ساخت سناریو با خطای پنهان"}
        </Button>
        {error && <ApiErrorBox error={error} />}
      </Section>

      <Section title="سناریوهای ساخته‌شده در این جلسه">
        {made.length === 0 ? (
          <Empty>هنوز خطایی تزریق نشده است.</Empty>
        ) : (
          <ul className="flex flex-col gap-3">
            {made.map((f) => {
              const r = results[f.fault_id];
              const fam = FAULTS.find((x) => x.code === f.family);
              return (
                <li key={f.fault_id} className="flex flex-col gap-3 rounded-2xl border border-line p-4">
                  <div className="flex flex-wrap items-center gap-2 text-[13px]">
                    <span className="ltr-code font-bold text-info-ink">{f.fault_id}</span>
                    {f.family && <Badge>{f.family}</Badge>}
                    <Badge tone="info">{f.phase === "pre_launch" ? "پیش از عرضه" : "پس از عرضه"}</Badge>
                    <span className="ltr-code text-xs text-muted">{f.target}</span>
                  </div>
                  {fam && <span className="text-xs text-muted">انتظار: کشف در {WHERE_LABEL[fam.where]}</span>}
                  <div className="flex flex-wrap gap-2">
                    <Link
                      href={`/monitor?dataset=${encodeURIComponent(`faults/${f.fault_id}`)}`}
                      className="inline-flex min-h-11 items-center rounded-xl border border-line px-4 text-sm font-bold text-ink-2 hover:bg-bg"
                    >
                      بازپخش در پایش ←
                    </Link>
                    <Button variant="secondary" onClick={() => check(f.fault_id)} disabled={r === "loading"}>
                      {r === "loading" ? "در حال مقایسه…" : "مقایسه با خطای پنهان"}
                    </Button>
                  </div>
                  {r && r !== "loading" && <ResultRow r={r} />}
                </li>
              );
            })}
          </ul>
        )}
      </Section>
    </div>
  );
}

function ResultRow({ r }: { r: Result }) {
  const mins = r.time_to_detect_s == null ? null : Math.round(r.time_to_detect_s / 60);
  return (
    <dl className={cn("grid gap-3 rounded-xl p-3 text-[13px] sm:grid-cols-4", r.detected ? "bg-ok-soft" : "bg-stop-soft")}>
      <div className="flex flex-col-reverse">
        <dt className="text-xs text-muted">کشف شد؟</dt>
        <dd className={cn("font-extrabold", r.detected ? "text-ok-ink" : "text-stop-ink")}>{r.detected ? "بله" : "خیر"}</dd>
      </div>
      <div className="flex flex-col-reverse">
        <dt className="text-xs text-muted">کجا</dt>
        <dd className="font-bold">{r.where ? WHERE_LABEL[r.where === "rehearsal" ? "rehearsal" : "monitor"] : DASH}</dd>
      </div>
      <div className="flex flex-col-reverse">
        <dt className="text-xs text-muted">تأخیر کشف</dt>
        <dd className="font-bold">{mins == null ? DASH : `${faNum(mins)} دقیقه`}</dd>
      </div>
      <div className="flex flex-col-reverse">
        <dt className="text-xs text-muted">رتبه علت درست</dt>
        <dd className="font-bold">{r.correct_cause_rank == null ? UNMEASURED : faNum(r.correct_cause_rank)}</dd>
      </div>
    </dl>
  );
}
