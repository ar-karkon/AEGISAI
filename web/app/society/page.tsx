"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiErrorBox, Loading } from "@/components/ui/api-status";
import { Button } from "@/components/ui/button";
import { Section, Stat } from "@/components/ui/section";
import { ApiError, post, type Schema } from "@/lib/api";
import { bpPercent, faNum, toman } from "@/lib/format";
import { AgentField } from "./_components/agent-field";
import { ByGroup, Diffusion, Shifts } from "./_components/charts";
import { Method } from "./_components/method";
import { Sensitivity, billion, billionRange, percentRange } from "./_components/sensitivity";
import { Panel } from "./_components/panel";

type Run = Schema<"SocietyRun">;
type Offer = Schema<"SocietyOffer">;

// Every number here comes from POST /society/runs (deterministic logit + Bass over a population built from public
// statistics). Nothing is typed in by hand; the page only formats what the API returns.
const DEFAULT_OFFER: Offer = { name: "۴۸ گیگ ۶ ماهه", operator: "همراه اول", data_gb: 48, days: 180, price_irr: 5_600_000 };

export default function Page() {
  const [offer, setOffer] = useState<Offer>(DEFAULT_OFFER);
  const [compareBug, setCompareBug] = useState(true);
  const [n, setN] = useState(2000);
  const [run, setRun] = useState<Run | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const simulate = useCallback(async (o: Offer, bug: boolean, agents: number) => {
    setBusy(true);
    setError(null);
    try {
      setRun(await post<Run>("/society/runs", { offer: o, n_agents: agents, seed: 42, ...(bug ? { alt_price_irr: Math.max(1, Math.round(o.price_irr / 10)) } : {}) }));
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "/society/runs", String(e)));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void simulate(DEFAULT_OFFER, true, 2000);
  }, [simulate]);

  return (
    <div className="flex flex-col gap-5">
      <p role="note" className="rounded-card border border-[#F4D58A] bg-warn-soft p-4 text-[13px] leading-7 text-warn-ink animate-card-in">
        <b>نمونه اولیه، کالیبره‌نشده.</b> این صفحه سناریو می‌سازد، نه پیش‌بینی فروش: جمعیت مصنوعی از آمار عمومی مرکز آمار و رگولاتوری، انتخاب بسته با مدل
        قطعی (logit) و پذیرش در زمان با مدل Bass؛ این عددها به مدل زبانی وابسته نیستند. بخش «جامعه هوش مصنوعی» پایین‌تر جداست: آنجا ایجنت‌های مدل زبانی انتخاب می‌کنند و کد می‌شمارد. فرض‌ها در جدول پایین علامت خورده‌اند.
      </p>

      <OfferForm offer={offer} setOffer={setOffer} compareBug={compareBug} setCompareBug={setCompareBug} n={n} setN={setN}
        busy={busy} onRun={() => void simulate(offer, compareBug, n)} />

      {error && <ApiErrorBox error={error} onRetry={() => void simulate(offer, compareBug, n)} />}
      {!run && !error && <Loading label="در حال ساختن جامعه و شبیه‌سازی…" />}
      {run && <Result run={run} />}
    </div>
  );
}

function OfferForm(props: {
  offer: Offer; setOffer: (o: Offer) => void; compareBug: boolean; setCompareBug: (b: boolean) => void;
  n: number; setN: (n: number) => void; busy: boolean; onRun: () => void;
}) {
  const { offer, setOffer } = props;
  const field = "h-11 w-full rounded-xl border border-line bg-card px-3 text-sm focus:border-info focus:outline-none";
  const num = (k: "data_gb" | "days") => (e: React.ChangeEvent<HTMLInputElement>) => setOffer({ ...offer, [k]: Number(e.target.value) || 0 });
  return (
    <Section title="بسته‌ای که می‌خواهید پیش از عرضه بسنجید" note="سناریو را عوض کنید و دوباره اجرا کنید">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
        <label className="flex flex-col gap-1.5 text-xs text-muted xl:col-span-2">نام بسته
          <input className={field} value={offer.name} onChange={(e) => setOffer({ ...offer, name: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-muted">اپراتور
          <select className={field} value={offer.operator} onChange={(e) => setOffer({ ...offer, operator: e.target.value as Offer["operator"] })}>
            <option>همراه اول</option><option>ایرانسل</option><option>رایتل</option>
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-muted">حجم (گیگ)
          <input className={field} type="number" min={1} value={offer.data_gb} onChange={num("data_gb")} />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-muted">مدت (روز)
          <input className={field} type="number" min={1} max={365} value={offer.days} onChange={num("days")} />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-muted">قیمت با مالیات (تومان)
          <input className={field} type="number" min={1} value={Math.round(offer.price_irr / 10)} onChange={(e) => setOffer({ ...offer, price_irr: (Number(e.target.value) || 0) * 10 })} />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <label className="flex items-center gap-2 text-sm text-ink-2">
          <input type="checkbox" className="size-4 accent-[var(--stop)]" checked={props.compareBug} onChange={(e) => props.setCompareBug(e.target.checked)} />
          سناریوی دوم: همین بسته با یک صفر کمتر (خطای قیمت ایرانسل ۱۳۹۷)
        </label>
        <label className="flex items-center gap-2 text-sm text-ink-2">تعداد ایجنت
          <select className="h-10 rounded-xl border border-line bg-card px-2 text-sm" value={props.n} onChange={(e) => props.setN(Number(e.target.value))}>
            {[500, 1000, 2000, 5000].map((v) => <option key={v} value={v}>{faNum(v)}</option>)}
          </select>
        </label>
        <Button className="ms-auto" disabled={props.busy || offer.price_irr <= 0 || offer.data_gb <= 0 || offer.days <= 0} onClick={props.onRun}>
          {props.busy ? "در حال شبیه‌سازی…" : "اجرای شبیه‌سازی"}
        </Button>
      </div>
    </Section>
  );
}

function Result({ run }: { run: Run }) {
  const { base, alt } = run;
  const [view, setView] = useState<"base" | "alt">("base");
  const shown = view === "alt" && alt ? alt : base;
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="پذیرش پیشنهاد (قیمت درست)" value={adoption(base)} tone="ok" source={`${central(bpPercent(base.adoption_bp, 1), base)}${faNum(run.n_agents)} ایجنت · مدل logit`} />
        {alt ? (
          <Stat label="پذیرش با یک صفر کمتر" value={adoption(alt)} tone="stop" source={`${central(bpPercent(alt.adoption_bp, 1), alt)}قیمت ${toman(alt.price_irr)}`} />
        ) : (
          <Stat label="مشترکان اینترنت اپراتور" value={faNum(run.scaled_subscribers)} source="رگولاتوری × سهم اپراتور" />
        )}
        <Stat label="تغییر درآمد ماهانه (قیمت درست)" value={revenue(base)} tone={revenueTone(base)}
          source={`${central(billion(base.revenue_delta_irr_scaled), base)}${toman(base.revenue_delta_irr_per_agent)} به‌ازای هر مشترک × ${faNum(run.scaled_subscribers)}`} />
        {alt && (
          <Stat label="تغییر درآمد ماهانه با خطای قیمت" value={revenue(alt)} tone="stop"
            source={`${central(billion(alt.revenue_delta_irr_scaled), alt)}اختلاف مقدار مرکزی دو سناریو: ${billion(alt.revenue_delta_irr_scaled - base.revenue_delta_irr_scaled)}`} />
        )}
      </div>

      <Section
        title="جامعه مصنوعی"
        note="هر نقطه یک مشترک؛ رنگ‌دار = پیشنهاد را انتخاب کرد (یک قرعه از احتمال مدل)"
        action={alt ? (
          <div role="tablist" aria-label="سناریو" className="flex rounded-full border border-line bg-bg p-1 text-xs font-bold">
            {(["base", "alt"] as const).map((k) => (
              <button key={k} role="tab" aria-selected={view === k} onClick={() => setView(k)}
                className={`min-h-9 rounded-full px-3 ${view === k ? (k === "base" ? "bg-ok text-white" : "bg-stop text-white") : "text-ink-2"}`}>
                {k === "base" ? "قیمت درست" : "یک صفر کمتر"}
              </button>
            ))}
          </div>
        ) : undefined}
      >
        <AgentField key={view + run.n_agents} agents={shown.agents} tone={view === "alt" ? "stop" : "ok"} />
      </Section>

      <div className="grid gap-5 xl:grid-cols-2">
        <Diffusion base={base} alt={alt ?? null} />
        <ByGroup title="پذیرش به تفکیک دهک هزینه‌ای" base={base.by_decile} alt={alt?.by_decile ?? null} />
      </div>
      <div className="grid gap-5 xl:grid-cols-3">
        <ByGroup title="به تفکیک سن" base={base.by_age} alt={alt?.by_age ?? null} compact />
        <ByGroup title="شهر و روستا" base={base.by_area} alt={alt?.by_area ?? null} compact />
        <Shifts shifts={shown.shifts} />
      </div>

      <Sensitivity run={run} scenario={shown} />
      <Panel offer={run.offer} />
      <Method run={run} />
    </>
  );
}

type Scenario = Run["base"];

// The big number on each card is the spread over the assumed parameters (SocietyScenario.sensitivity); the model's own
// value with the parameters as they are is the «مقدار مرکزی» in the small line. Without a sensitivity it is one number.
function adoption(s: Scenario): string {
  return s.sensitivity ? percentRange(s.sensitivity.adoption_min_bp, s.sensitivity.adoption_max_bp) : bpPercent(s.adoption_bp, 1);
}

function revenue(s: Scenario): string {
  return s.sensitivity ? billionRange(s.sensitivity.revenue_min_irr_scaled, s.sensitivity.revenue_max_irr_scaled) : billion(s.revenue_delta_irr_scaled);
}

function central(value: string, s: Scenario): string {
  return s.sensitivity ? `مقدار مرکزی ${value} · ` : "";
}

/** Loss or gain only when every assumption agrees on the sign; a range that crosses zero gets no colour. */
function revenueTone(s: Scenario): "ok" | "warn" | undefined {
  const lo = s.sensitivity?.revenue_min_irr_scaled ?? s.revenue_delta_irr_scaled;
  const hi = s.sensitivity?.revenue_max_irr_scaled ?? s.revenue_delta_irr_scaled;
  return hi < 0 ? "warn" : lo > 0 ? "ok" : undefined;
}
