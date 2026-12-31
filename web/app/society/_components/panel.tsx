"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiErrorBox } from "@/components/ui/api-status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, Section } from "@/components/ui/section";
import { api, ApiError, get, post, type Schema } from "@/lib/api";
import { bpPercent, faDateTime, faNum, rial, toman, UNMEASURED } from "@/lib/format";
import { billionRange, percentRange } from "./sensitivity";

type Offer = Schema<"SocietyOffer">;
type Run = Schema<"SocietyPanelRun">;
type Variant = Schema<"SocietyPanelVariant">;
type Agent = Schema<"SocietyPanelAgent">;
type Check = Schema<"SocietyGateCheck">;
type Group = Schema<"SocietyPanelGroup">;
type Memory = Schema<"SocietyMemory">;

// The same role name the circular review uses: the server refuses a launch or a memory wipe from anything but human:<role>.
const ACTOR = "human:sales_expert";
const SEED = 42;

const POLL_MS = 2000;
const SHOWN = 8;
const field = "h-11 w-full rounded-xl border border-line bg-card px-3 text-sm focus:border-info focus:outline-none";

const DECISION: Record<Agent["decision"], { label: string; tone: "ok" | "warn" | "neutral" }> = {
  buy: { label: "می‌خرم", tone: "ok" },
  unsure: { label: "مطمئن نیستم", tone: "warn" },
  stay: { label: "با بسته فعلی می‌مانم", tone: "neutral" },
};
const VERDICT = {
  go: { label: "از آستانه‌ها گذشت", tone: "ok" },
  stop: { label: "زیر آستانه", tone: "stop" },
  unclear: { label: "نامعلوم: آستانه داخل بازه است", tone: "warn" },
} as const;
const OUTCOME = { pass: { label: "گذشت", tone: "ok" }, fail: { label: "نگذشت", tone: "stop" }, unclear: { label: "نامعلوم", tone: "warn" } } as const;

/** «۱۲٫۵» → 1250 bp; empty or not a number → null (the check is then not run). */
function percentToBp(s: string): number | null {
  const n = Number(s);
  return s.trim() === "" || !Number.isFinite(n) ? null : Math.round(n * 100);
}

/**
 * The AI society: agents played by the language model choose over several rounds; the API counts them.
 * Every number shown here comes from POST/GET /society/panels. The thresholds are typed by the user and sent as they are.
 */
export function Panel({ offer }: { offer: Offer }) {
  const [n, setN] = useState(60);
  const [rounds, setRounds] = useState(2);
  const [pitch, setPitch] = useState("");
  const [second, setSecond] = useState(false);
  const [secondToman, setSecondToman] = useState("");
  const [secondPitch, setSecondPitch] = useState("");
  const [useMemory, setUseMemory] = useState(true);
  const [memory, setMemory] = useState<Memory | null>(null);
  const [minAdoption, setMinAdoption] = useState("");
  const [maxConfused, setMaxConfused] = useState("");
  const [minRevenueToman, setMinRevenueToman] = useState("");
  const [run, setRun] = useState<Run | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const memoryPath = `/society/memory?seed=${SEED}&operator=${encodeURIComponent(offer.operator)}`;
  const loadMemory = useCallback(() => {
    get<Memory>(memoryPath).then((m) => alive.current && setMemory(m), () => alive.current && setMemory(null));
  }, [memoryPath]);
  useEffect(loadMemory, [loadMemory]);

  // variant B: another price, another pitch, or both; an empty price means the same price as A
  const secondPrice = secondToman.trim() === "" ? offer.price_irr : Math.round(Number(secondToman) * 10);
  const secondDiffers = secondPrice !== offer.price_irr || secondPitch.trim() !== pitch.trim();
  const secondOk = !second || (Number.isFinite(secondPrice) && secondPrice > 0 && secondDiffers);
  const calls = n * rounds * (second ? 2 : 1);

  const start = async () => {
    setBusy(true);
    setError(null);
    const gate = {
      min_adoption_bp: percentToBp(minAdoption),
      max_confused_bp: percentToBp(maxConfused),
      min_revenue_delta_irr_per_agent: minRevenueToman.trim() === "" || !Number.isFinite(Number(minRevenueToman)) ? null : Math.round(Number(minRevenueToman) * 10),
    };
    const variants = [{ label: "نسخه الف", offer, pitch_fa: pitch.trim() }];
    if (second) variants.push({ label: "نسخه ب", offer: { ...offer, price_irr: secondPrice }, pitch_fa: secondPitch.trim() });
    try {
      let cur = await post<Run>("/society/panels", {
        variants, n_agents: n, rounds, seed: SEED, use_memory: useMemory, gate: Object.values(gate).some((v) => v != null) ? gate : null,
      });
      while (alive.current) {
        setRun(cur);
        if (cur.state === "done" || cur.state === "failed") break;
        await new Promise((r) => setTimeout(r, POLL_MS));
        cur = await get<Run>(`/society/panels/${cur.panel_id}`);
      }
    } catch (e) {
      if (alive.current) setError(e instanceof ApiError ? e : new ApiError(0, "/society/panels", String(e)));
    } finally {
      if (alive.current) setBusy(false);
    }
  };

  const launch = async (label: string) => {
    if (!run || !window.confirm(`«${label}» به‌عنوان بسته عرضه‌شده ثبت شود؟ از این پس ایجنت‌ها آن را در آزمون‌های بعدی به یاد می‌آورند.`)) return;
    setError(null);
    try {
      setMemory(await post<Memory>(`/society/panels/${run.panel_id}/launch`, { variant_label: label, actor: ACTOR }));
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "/society/panels/launch", String(e)));
    }
  };
  const forget = async () => {
    if (!window.confirm("همه عرضه‌های ثبت‌شده از حافظه ایجنت‌ها پاک شود؟ این کار برگشت ندارد.")) return;
    setError(null);
    try {
      setMemory(await api<Memory>(`${memoryPath}&actor=${encodeURIComponent(ACTOR)}`, { method: "DELETE" }));
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "/society/memory", String(e)));
    }
  };
  const launched = (label: string) => !!run && !!memory?.launches.some((x) => x.panel_id === run.panel_id && x.variant_label === label);

  const result = run?.state === "done" ? run.result : null;
  return (
    <Section title="جامعه هوش مصنوعی" note="ایجنت‌ها را مدل زبانی بازی می‌کند؛ شمارش، بازه، درآمد و حکم با کد قطعی است">
      <p role="note" className="rounded-xl border border-[#F4D58A] bg-warn-soft p-3.5 text-[13px] leading-7 text-warn-ink">
        <b>فاز الف، کالیبره‌نشده.</b> هر ایجنت پرسونا و بسته را می‌بیند و انتخاب می‌کند: می‌خرم، می‌مانم یا مطمئن نیستم. از دور دوم حرف آشناهایش را هم
        می‌شنود. سهم‌ها «گفته» ایجنت‌هاست، نه پیش‌بینی فروش؛ تا وقتی با فروش واقعی سنجیده نشود عدد کالیبره‌شده‌ای وجود ندارد و حکم فقط مشورتی است.
      </p>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <label className="flex flex-col gap-1.5 text-xs text-muted">تعداد ایجنت
          <select className={field} value={n} onChange={(e) => setN(Number(e.target.value))}>
            {[24, 60, 120, 300].map((v) => <option key={v} value={v}>{faNum(v)}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-muted">تعداد دور
          <select className={field} value={rounds} onChange={(e) => setRounds(Number(e.target.value))}>
            {[1, 2, 3].map((v) => <option key={v} value={v}>{faNum(v)}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-muted sm:col-span-2">متن تبلیغی که مشتری می‌بیند (اختیاری)
          <input className={field} maxLength={600} value={pitch} onChange={(e) => setPitch(e.target.value)} placeholder="مثلاً متن پیامک یا بنر اپ" />
        </label>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <label className="flex items-center gap-2 self-end pb-3 text-sm text-ink-2">
          <input type="checkbox" className="size-4 accent-[var(--info)]" checked={second} onChange={(e) => setSecond(e.target.checked)} />
          نسخه ب: قیمت یا متن تبلیغ دیگر
        </label>
        {second && (
          <>
            <label className="flex flex-col gap-1.5 text-xs text-muted">قیمت نسخه ب با مالیات (تومان؛ خالی = همان قیمت)
              <input className={field} type="number" min={1} value={secondToman} onChange={(e) => setSecondToman(e.target.value)} />
            </label>
            <label className="flex flex-col gap-1.5 text-xs text-muted sm:col-span-2">متن تبلیغ نسخه ب (خالی = بدون متن)
              <input className={field} maxLength={600} value={secondPitch} onChange={(e) => setSecondPitch(e.target.value)} />
            </label>
          </>
        )}
      </div>
      {second && !secondOk && <p className="text-xs text-warn-ink">نسخه ب باید در قیمت یا متن تبلیغ با نسخه الف فرق داشته باشد.</p>}

      <div className="flex flex-col gap-2 rounded-xl bg-bg p-3.5 text-[12.5px] leading-6">
        <div className="flex flex-wrap items-center gap-3">
          <b>حافظه جامعه</b>
          <span className="text-muted">
            {memory == null ? "در دسترس نیست" : memory.launches.length === 0 ? "هنوز هیچ بسته‌ای «عرضه‌شده» ثبت نشده؛ آزمون‌ها در حافظه ایجنت‌ها نمی‌مانند." : `${faNum(memory.launches.length)} عرضه ثبت‌شده`}
          </span>
          <label className="ms-auto flex items-center gap-2 text-ink-2">
            <input type="checkbox" className="size-4 accent-[var(--info)]" checked={useMemory} onChange={(e) => setUseMemory(e.target.checked)} />
            ایجنت‌ها عرضه‌های قبلی را به یاد بیاورند
          </label>
          {memory != null && memory.launches.length > 0 && <Button variant="secondary" onClick={() => void forget()}>پاک‌کردن حافظه</Button>}
        </div>
        {memory != null && memory.launches.length > 0 && (
          <ul className="flex flex-col gap-0.5 text-ink-2">
            {memory.launches.map((x) => (
              <li key={x.launch_id}>
                {x.offer.name} · {toman(x.offer.price_irr)} · {faNum(x.n_bought)} از {faNum(x.n_agents)} ایجنت خریدند
                <span className="text-muted"> · ثبت {faDateTime(x.created_at)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <fieldset className="grid gap-3 rounded-xl border border-line p-3.5 sm:grid-cols-3">
        <legend className="px-1 text-xs text-muted">آستانه‌های حکم مشورتی (اختیاری؛ هر کدام خالی بماند سنجیده نمی‌شود)</legend>
        <label className="flex flex-col gap-1.5 text-xs text-muted">کف پذیرش (درصد)
          <input className={field} type="number" min={0} max={100} step="0.1" value={minAdoption} onChange={(e) => setMinAdoption(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-muted">سقف سهم کسانی که شرایط را نفهمیدند (درصد)
          <input className={field} type="number" min={0} max={100} step="0.1" value={maxConfused} onChange={(e) => setMaxConfused(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-muted">کف تغییر درآمد ماهانه هر مشترک (تومان)
          <input className={field} type="number" value={minRevenueToman} onChange={(e) => setMinRevenueToman(e.target.value)} />
        </label>
      </fieldset>

      <div className="flex flex-wrap items-center gap-3">
        <span className="text-xs text-muted">حداکثر {faNum(calls)} فراخوانی مدل زبانی؛ پاسخ‌ها ذخیره می‌شوند و اجرای دوباره همین درخواست هزینه ندارد.</span>
        <Button className="ms-auto" disabled={busy || !secondOk} onClick={() => void start()}>
          {busy ? "ایجنت‌ها در حال تصمیم‌گیری…" : result ? "اجرای دوباره" : "اجرای جامعه هوش مصنوعی"}
        </Button>
      </div>

      {error && <ApiErrorBox error={error} onRetry={() => void start()} />}
      {run && (run.state === "queued" || run.state === "running") && <Progress run={run} />}
      {run?.state === "failed" && (
        <p role="alert" className="rounded-xl bg-stop-soft p-4 text-sm leading-7 text-stop-ink">
          اجرا کامل نشد و هیچ عددی ساخته نشد. <span data-tech className="ltr-code">{run.error}</span>
        </p>
      )}
      {!run && !error && <Empty>هنوز اجرا نشده است. با هر اجرا، همان ایجنت‌های صفحه بالا این بسته را می‌بینند و تصمیم می‌گیرند.</Empty>}

      {result && (
        <>
          {(result.remembered_launches ?? []).length > 0 && (
            <p className="text-[12.5px] leading-6 text-ink-2">ایجنت‌ها در این اجرا این عرضه‌ها را به یاد داشتند: {(result.remembered_launches ?? []).join("، ")}.</p>
          )}
          {result.variants.map((v) => (
            <VariantResult key={v.label} v={v} calibrated={result.calibrated} launched={launched(v.label)} onLaunch={() => void launch(v.label)} />
          ))}
          {result.comparisons.map((c) => (
            <p key={c.b_label} className="rounded-xl bg-bg p-3.5 text-[13px] leading-7 text-ink-2">
              <b>مقایسه روی همان ایجنت‌ها:</b> {faNum(c.n_only_b)} نفر فقط «{c.b_label}» را می‌خرند، {faNum(c.n_only_a)} نفر فقط «{c.a_label}» را،{" "}
              {faNum(c.n_both)} نفر هر دو را و {faNum(c.n_neither)} نفر هیچ‌کدام را.
            </p>
          ))}
          <p className="text-[12.5px] leading-6 text-muted">{result.calibration_note_fa}</p>
          <ul className="flex flex-col gap-1 text-[12.5px] leading-6 text-muted">
            {result.caveats.map((c) => <li key={c}>• {c}</li>)}
          </ul>
          <p data-tech className="text-[11.5px] leading-6 text-muted">
            مدل <span className="ltr-code">{result.model}</span> · {faNum(result.calls_new)} فراخوانی تازه، {faNum(result.calls_cached)} از حافظه
            {result.calls_failed > 0 && <>، <b className="text-stop-ink">{faNum(result.calls_failed)} بی‌پاسخ</b> (اجرای دوباره فقط همین‌ها را می‌پرسد)</>}
            {" "}· {faNum(result.tokens_in + result.tokens_out)} توکن · هزینه این اجرا {rial(result.cost_irr)}
            {result.last_error && <> · آخرین خطا: <span className="ltr-code">{result.last_error}</span></>}
          </p>
        </>
      )}
    </Section>
  );
}

function Progress({ run }: { run: Run }) {
  return (
    <div className="flex flex-col gap-2" role="status" aria-live="polite">
      <div className="h-2 overflow-hidden rounded-full bg-bg">
        <div className="h-full rounded-full bg-info transition-[width] duration-500" style={{ width: `${run.progress_bp / 100}%` }} />
      </div>
      <span className="text-xs text-muted">
        {run.state === "queued" ? "در صف" : "در حال پرسیدن از ایجنت‌ها"} · {faNum(run.calls_done)} از حداکثر {faNum(run.calls_total)} فراخوانی
      </span>
    </div>
  );
}

function VariantResult({ v, calibrated, launched, onLaunch }: { v: Variant; calibrated: boolean; launched: boolean; onLaunch: () => void }) {
  const [all, setAll] = useState(false);
  const verdict = v.verdict ? VERDICT[v.verdict.verdict] : null;
  const maxObjection = Math.max(1, ...v.objections.map((o) => o.n));
  const agents = all ? v.agents : pickAgents(v.agents);
  return (
    <article className="flex flex-col gap-4 rounded-xl border border-line p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-extrabold">{v.label}</h3>
        <span className="text-xs text-muted">{v.offer.name} · {toman(v.offer.price_irr)}</span>
        <span className="ms-auto flex flex-wrap items-center gap-2">
          {verdict && <Badge tone={verdict.tone}>{verdict.label}</Badge>}
          {verdict && <Badge tone="ai">حکم مشورتی</Badge>}
          <Badge tone={calibrated ? "info" : "warn"}>{calibrated ? "کالیبره‌شده" : "کالیبره‌نشده"}</Badge>
          {launched ? <Badge tone="info">در حافظه ایجنت‌ها ثبت شد</Badge> : <Button variant="secondary" onClick={onLaunch}>این نسخه عرضه شد</Button>}
        </span>
      </div>

      <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Figure label="«می‌خرم» (گفته ایجنت‌ها، خام)" value={percentRange(v.adoption.low_bp, v.adoption.high_bp)}
          note={`مقدار ${bpPercent(v.adoption.value_bp, 1)} از ${faNum(v.n_answered)} ایجنت · با «مطمئن نیستم»ها ${bpPercent(v.adoption_with_unsure_bp, 1)}`} />
        <Figure label="پذیرش کالیبره‌شده" value={v.calibrated_adoption ? percentRange(v.calibrated_adoption.low_bp, v.calibrated_adoption.high_bp) : UNMEASURED}
          note={v.calibrated_adoption ? `مقدار ${bpPercent(v.calibrated_adoption.value_bp, 1)}` : "ضریب واقعی هنوز سنجیده نشده"} muted={!v.calibrated_adoption} />
        <Figure label="مدل قطعی برای همین ایجنت‌ها" value={bpPercent(v.logit_adoption_bp, 1)} note={`هم‌جهتی تصمیم‌ها با مدل قطعی ${bpPercent(v.agreement_bp, 0)}`} />
        <Figure label={`تغییر درآمد ماهانه${calibrated ? "" : " (خام)"}`} value={billionRange(v.revenue_delta_low_irr_scaled, v.revenue_delta_high_irr_scaled)}
          note={`${toman(v.revenue_delta_irr_per_agent)} به‌ازای هر مشترک · شرایط را نفهمیدند: ${percentRange(v.confused.low_bp, v.confused.high_bp)}`} />
      </dl>

      {v.verdict && (
        <ul className="flex flex-col gap-1.5 text-[12.5px] leading-6">
          {v.verdict.checks.map((c) => (
            <li key={c.check} className="flex flex-wrap items-center gap-2">
              <Badge tone={OUTCOME[c.outcome].tone}>{OUTCOME[c.outcome].label}</Badge>
              <span>{c.label_fa}: آستانه {checkNumber(c, c.threshold)}، بازه {checkNumber(c, c.low)} تا {checkNumber(c, c.high)}</span>
            </li>
          ))}
        </ul>
      )}

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="flex flex-col gap-2">
          <h4 className="text-xs font-bold text-muted">دورها</h4>
          <ul className="flex flex-col gap-1 text-[12.5px] leading-6">
            {v.rounds.map((r) => (
              <li key={r.round}>
                دور {faNum(r.round)}: <b>{bpPercent(r.buy_bp, 1)}</b> می‌خرند، {bpPercent(r.unsure_bp, 1)} مطمئن نیستند
                <span className="text-muted"> · {faNum(r.n_asked)} نفر پرسیده شدند</span>
              </li>
            ))}
          </ul>
          <p className="text-[12px] leading-6 text-muted">
            پس از شنیدن حرف آشناها: {faNum(v.switched_to_buy)} نفر به خرید رسیدند و {faNum(v.switched_from_buy)} نفر از خرید برگشتند.
          </p>
        </div>
        <div className="flex flex-col gap-2">
          <h4 className="text-xs font-bold text-muted">مانع اصلی کسانی که نخریدند</h4>
          {v.objections.length === 0 && <span className="text-[12.5px] text-muted">همه خریدند.</span>}
          <ul className="flex flex-col gap-1.5">
            {v.objections.map((o) => (
              <li key={o.objection} className="flex flex-col gap-1 text-[12.5px]">
                <span className="flex justify-between"><span>{o.label_fa}</span><b>{faNum(o.n)}</b></span>
                <span className="h-1.5 overflow-hidden rounded-full bg-bg"><span className="block h-full rounded-full bg-warn" style={{ width: `${(o.n / maxObjection) * 100}%` }} /></span>
              </li>
            ))}
          </ul>
        </div>
        <div className="flex flex-col gap-2">
          <h4 className="text-xs font-bold text-muted">«می‌خرم» به تفکیک گروه</h4>
          <Groups rows={[...v.by_age, ...v.by_area, ...v.by_decile_band]} />
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <h4 className="text-xs font-bold text-muted">حرف ایجنت‌ها</h4>
          {v.agents.length > SHOWN && (
            <Button variant="secondary" onClick={() => setAll(!all)}>{all ? "نمایش کمتر" : `نمایش هر ${faNum(v.agents.length)} ایجنت`}</Button>
          )}
        </div>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {agents.map((a) => {
            const d = DECISION[a.decision];
            return (
              <article key={a.agent_id} className="flex flex-col gap-2 rounded-xl border border-line bg-bg p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge tone={d.tone}>{d.label}</Badge>
                  <span className="text-[11px] text-muted">
                    {a.first_decision !== a.decision && `دور اول: ${DECISION[a.first_decision].label} · `}مدل قطعی {bpPercent(a.logit_p_offer_bp, 0)}
                  </span>
                </div>
                {a.reason_fa && <p className="text-[12.5px] leading-6 text-ink">«{a.reason_fa}»</p>}
                {a.say_fa && <p className="text-[12px] leading-6 text-ink-2">به آشناها: «{a.say_fa}»</p>}
                {a.question_fa && <p className="text-[12px] leading-6 text-info-ink">؟ {a.question_fa}</p>}
                {!a.understood && <Badge tone="warn">شرایط را نفهمید</Badge>}
                <p className="mt-auto text-[11px] leading-5 text-muted">{a.persona_fa}</p>
              </article>
            );
          })}
        </div>
      </div>
    </article>
  );
}

/** A few of each decision, in the API's order, so the first screen is not only one kind of answer. */
function pickAgents(agents: Agent[]): Agent[] {
  const order: Agent["decision"][] = ["buy", "unsure", "stay"];
  const queues = order.map((d) => agents.filter((a) => a.decision === d));
  const out: Agent[] = [];
  while (out.length < SHOWN && queues.some((q) => q.length > 0)) {
    for (const q of queues) {
      const next = q.shift();
      if (next && out.length < SHOWN) out.push(next);
    }
  }
  return out;
}

function checkNumber(c: Check, x: number): string {
  return c.check === "min_revenue" ? toman(x) : bpPercent(x, 1);
}

function Figure({ label, value, note, muted }: { label: string; value: string; note: string; muted?: boolean }) {
  return (
    <div className="flex min-w-0 flex-col gap-1 rounded-xl bg-bg p-3.5">
      <dt className="text-[12px] text-muted">{label}</dt>
      <dd className={`text-xl leading-tight font-black ${muted ? "text-muted" : "text-ink"}`}>{value}</dd>
      <dd className="text-[11.5px] leading-5 text-muted">{note}</dd>
    </div>
  );
}

function Groups({ rows }: { rows: Group[] }) {
  return (
    <ul className="flex flex-col gap-1 text-[12.5px] leading-6">
      {rows.map((g) => (
        <li key={g.label} className="flex justify-between gap-2">
          <span>{g.label} <span className="text-muted">({faNum(g.n_agents)} نفر)</span></span>
          <b>{bpPercent(g.buy_bp, 1)}</b>
        </li>
      ))}
    </ul>
  );
}
