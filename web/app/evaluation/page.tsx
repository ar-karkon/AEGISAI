"use client";

import { ApiErrorBox, Loading } from "@/components/ui/api-status";
import { ApiText } from "@/components/ui/api-text";
import { Badge, type Tone } from "@/components/ui/badge";
import { Empty, Section, Stat } from "@/components/ui/section";
import { useApi } from "@/hooks/use-api";
import type { Schema } from "@/lib/api";
import { UNMEASURED, faNum, rial } from "@/lib/format";
import { scrollRegion } from "@/lib/a11y";

type Report = Schema<"EvaluationReport">;
type Bench = Schema<"BenchSummary">;
type Agent = Schema<"AgentEvalSummary">;

// Every number on this page comes from GET /evaluation, i.e. from what `make bench` and eval_agent.py wrote.
// Nothing here is typed in by hand: no target, no result, no sample.
const STATUS_TONE: Record<string, Tone | undefined> = { "برآورده": "ok", "زیر هدف": "warn", "اندازه‌گیری نشد": undefined, "گزارش": "info" };

export default function Page() {
  const rep = useApi<Report>("/evaluation");
  if (rep.status === "loading") return <Loading />;
  if (rep.status === "error") return <ApiErrorBox error={rep.error} onRetry={rep.reload} />;
  const { bench } = rep.data;
  const agents = rep.data.agents ?? [];
  const sources = rep.data.sources ?? [];
  return (
    <div className="flex flex-col gap-5">
      <p className="rounded-card border border-line bg-card p-4 text-xs leading-6 text-muted animate-card-in">
        این بنچمارک روی داده مصنوعی و شبیه‌ساز خودمان است؛ نتیجه «اثبات امکان‌پذیری» است، نه دقت در محیط واقعی. عدد زیر هدف همان‌طور
        نمایش داده می‌شود.{" "}
        <span className="tech-detail">
          منبع:{" "}
          {sources.length ? sources.map((s) => <span key={s} className="ltr-code me-2">{s}</span>) : <span>هنوز هیچ گزارشی نوشته نشده است.</span>}
        </span>
      </p>
      {bench ? <BenchView b={bench} /> : <NotRun title="بنچمارک" how="make bench" why="خروجی bench/out/metrics.json هنوز ساخته نشده است." />}
      <Section title="ارزیابی ایجنت با مدل واقعی" note={<><span className="ltr-code">api/scripts/eval_agent.py</span> · روی سناریوهای دمو <span className="ltr-code">F1</span> تا <span className="ltr-code">F5</span></>}>
        {agents.length === 0 ? (
          <Empty>
            {UNMEASURED}. این ارزیابی فقط با درگاه واقعی آروان اجرا می‌شود (<span className="ltr-code">cd api && python scripts/eval_agent.py</span>)؛ هیچ عددی از مدل
            جعلی نمایش داده نمی‌شود.
          </Empty>
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            {agents.map((a) => (
              <AgentCard key={a.role} a={a} />
            ))}
          </div>
        )}
      </Section>
    </div>
  );
}

function NotRun({ title, how, why }: { title: string; how: string; why: string }) {
  return (
    <Section title={title}>
      <Empty>
        {UNMEASURED}. {why} اجرا: <span className="ltr-code">{how}</span>
      </Empty>
    </Section>
  );
}

function BenchView({ b }: { b: Bench }) {
  const families = b.families ?? [];
  const blind = b.blind ?? [];
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="آخرین اجرا" value={<ApiText className="text-lg" text={b.ran_at} />} source="make bench" />
        <Stat label="کامیت" value={<span className="ltr-code text-lg">{b.git}</span>} source={b.generator_version ? <>مولد <span className="ltr-code">{b.generator_version}</span></> : undefined} />
        <Stat label="API" value={<span className="ltr-code text-lg">{b.api || "—"}</span>} source="in-process یا نشانی استقرار" />
        <Stat label="embedder تیکت" value={<span className="ltr-code text-lg">{b.embedder || "—"}</span>} source="خوشه‌بندی موج شکایت" />
      </div>

      <Section title="شاخص‌ها در برابر هدف و مرجع" note="جدول PLAN «ارزیابی و بنچمارک» · bench/out/metrics.json">
        <div className="relative overflow-x-auto" {...scrollRegion("جدول شاخص‌ها")}>
          <table className="w-full min-w-[860px] border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-line text-right text-xs text-muted">
                <th className="px-2 py-2.5 font-semibold">شاخص</th>
                <th className="px-2 py-2.5 font-semibold">تعریف عملیاتی</th>
                <th className="px-2 py-2.5 font-semibold">هدف</th>
                <th className="px-2 py-2.5 font-semibold">اندازه‌گیری‌شده</th>
                <th className="px-2 py-2.5 font-semibold">وضعیت</th>
                <th className="px-2 py-2.5 font-semibold">پایه</th>
                <th className="px-2 py-2.5 font-semibold">مرجع مقایسه</th>
              </tr>
            </thead>
            <tbody>
              {b.metrics.map((m) => {
                const measured = m.value && m.value !== "—";
                return (
                  <tr key={m.name} className="border-b border-line align-top last:border-0">
                    <td className="px-2 py-3 font-semibold">{m.name}</td>
                    <td className="px-2 py-3 leading-6 text-ink-2">
                      <ApiText text={m.definition} />
                    </td>
                    <td className="px-2 py-3">
                      <ApiText text={m.target} />
                    </td>
                    <td className="px-2 py-3 font-bold">{measured ? <ApiText text={m.value} /> : <span className="text-xs font-normal text-muted-2">{UNMEASURED}</span>}</td>
                    <td className="px-2 py-3">
                      <Badge tone={STATUS_TONE[m.status]}>{m.status}</Badge>
                    </td>
                    <td className="px-2 py-3 text-xs leading-5 text-muted">
                      <ApiText text={m.basis} />
                    </td>
                    <td className="px-2 py-3 text-muted">
                      <ApiText text={m.reference} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Section>

      <Section title="به تفکیک خانواده خطا (پایش)" note="زمان تا کشف از شروع خطا؛ «از اولین اثر» از نخستین رخداد آسیب‌دیده">
        {families.length === 0 ? (
          <Empty>سناریوی معیوبی در این اجرا نبود.</Empty>
        ) : (
          <div className="relative overflow-x-auto" {...scrollRegion("جدول خانواده‌های خطا")}>
            <table className="w-full min-w-[720px] border-collapse text-[13px]">
              <thead>
                <tr className="border-b border-line text-right text-xs text-muted">
                  <th className="px-2 py-2.5 font-semibold">خانواده</th>
                  <th className="px-2 py-2.5 font-semibold">سناریو</th>
                  <th className="px-2 py-2.5 font-semibold">کشف در پایش</th>
                  <th className="px-2 py-2.5 font-semibold">میانه زمان تا کشف</th>
                  <th className="px-2 py-2.5 font-semibold">میانه از اولین اثر</th>
                  <th className="px-2 py-2.5 font-semibold">اثر مالی هشدار / واقعی</th>
                  <th className="px-2 py-2.5 font-semibold">سیگنال‌ها</th>
                </tr>
              </thead>
              <tbody>
                {families.map((f) => (
                  <tr key={f.family} className="border-b border-line last:border-0">
                    <td className="ltr-code px-2 py-3 font-bold">{f.family}</td>
                    <td className="px-2 py-3">
                      <ApiText text={f.scenarios} />
                    </td>
                    <td className="px-2 py-3">
                      <ApiText text={f.detected} />
                    </td>
                    <td className="px-2 py-3">
                      <ApiText text={f.median_time_to_detect} />
                    </td>
                    <td className="px-2 py-3">
                      <ApiText text={f.median_from_first_effect} />
                    </td>
                    <td className="px-2 py-3">
                      <ApiText text={f.impact_ratio} />
                    </td>
                    <td className="ltr-code px-2 py-3 text-xs">{f.signals}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <Section title="مجموعه کور" note="فقط عدد تجمیعی؛ شرح خطاها نزد صاحب داده">
        {blind.length === 0 ? (
          <Empty>{UNMEASURED}: مجموعه کور در این اجرا نبود.</Empty>
        ) : (
          <ul className="flex list-disc flex-col gap-1.5 ps-5 text-[13.5px]">
            {blind.map((l) => (
              <li key={l}>
                <ApiText text={l} />
              </li>
            ))}
          </ul>
        )}
      </Section>
    </>
  );
}

function AgentCard({ a }: { a: Agent }) {
  const frac = (k: number, n: number) => (n ? `${faNum(k)} از ${faNum(n)}` : UNMEASURED);
  const rows: [string, string][] = [
    ["علت درست در رتبه ۱ (خانواده خطا)", frac(a.top1_families, a.families)],
    ["علت درست در ۳ فرضیه اول", frac(a.top3_families, a.families)],
    ["تست معتبر از حادثه", frac(a.tests_valid, a.tests_tried)],
    ["ادعای بی‌شاهد حذف‌شده", `${faNum(a.dropped_unsupported_claims)} در ${faNum(a.alerts)} پرونده`],
    ["میانه زمان هر تحقیق", a.median_latency_s == null ? UNMEASURED : `${faNum(a.median_latency_s)} ثانیه`],
    ["میانه هزینه هر تحقیق", a.median_cost_irr == null ? "نامعلوم" : rial(a.median_cost_irr)],
  ];
  return (
    <article className="flex flex-col gap-3 rounded-2xl border border-line p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="ltr-code font-bold">{a.model}</span>
        <Badge tone="info">{a.role === "main" ? "مدل اصلی" : "مدل مقایسه"}</Badge>
        <span className="text-xs text-muted">
          <ApiText text={a.ran_at} /> · <span className="ltr-code">{a.git}</span>
        </span>
      </div>
      <dl className="flex flex-col text-[13.5px]">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-2 border-b border-line py-2 last:border-0">
            <dt className="text-muted">{k}</dt>
            <dd className="font-bold">{v}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}
