import { Badge } from "@/components/ui/badge";
import { Section } from "@/components/ui/section";
import type { Schema } from "@/lib/api";

type Run = Schema<"SocietyRun">;

const STEPS = [
  { t: "۱. جمعیت", d: "ایجنت‌ها با قرعه seedدار از آمار عمومی: ساختار سنی و شهرنشینی (مرکز آمار)، هزینه خانوار ۱۴۰۴، سهم اپراتور (رگولاتوری)." },
  { t: "۲. بسته فعلی", d: "هر ایجنت از کاتالوگ عمومی ۱۴۰۵ بسته‌ای را دارد که با نیاز و بودجه‌اش بیشترین مطلوبیت را می‌دهد." },
  { t: "۳. انتخاب", d: "بسته تازه به سبد اضافه می‌شود؛ مدل logit احتمال انتخاب هر بسته را با هزینه به بودجه، حجم مفید، کمبود و عادت حساب می‌کند." },
  { t: "۴. زمان و صدا", d: "مدل Bass پذیرش را در ۱۲ ماه پخش می‌کند. مدل زبانی فقط واکنش متنی چند ایجنت را می‌نویسد." },
];

const STATUS = { sourced: { label: "با منبع", tone: "ok" }, derived: { label: "مشتق", tone: "info" }, assumption: { label: "فرض", tone: "warn" } } as const;

export function Method({ run }: { run: Run }) {
  return (
    <Section title="روش و فرض‌ها" note="برای کالیبره شدن: داده فروش اپراتور + آزمون روی یک کمپین گذشته">
      <ol className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {STEPS.map((s) => (
          <li key={s.t} className="flex flex-col gap-1.5 rounded-xl border border-line bg-bg p-3.5">
            <b className="text-sm">{s.t}</b>
            <span className="text-[12.5px] leading-6 text-ink-2">{s.d}</span>
          </li>
        ))}
      </ol>
      <ul className="flex flex-col gap-1 text-[12.5px] leading-6 text-muted">
        {run.caveats.map((c) => <li key={c}>• {c}</li>)}
      </ul>
      <div className="relative overflow-x-auto" data-tech>
        <table className="w-full min-w-[720px] border-collapse text-[12.5px]">
          <thead>
            <tr className="border-b border-line text-right text-xs text-muted">
              <th className="px-2 py-2 font-semibold">پارامتر</th>
              <th className="px-2 py-2 font-semibold">مقدار</th>
              <th className="px-2 py-2 font-semibold">وضعیت</th>
              <th className="px-2 py-2 font-semibold">منبع و توضیح</th>
            </tr>
          </thead>
          <tbody>
            {run.params.map((p) => {
              const st = STATUS[p.status];
              return (
                <tr key={p.param} className="border-b border-line/70">
                  <td className="px-2 py-2"><span className="ltr-code">{p.param}</span></td>
                  <td className="px-2 py-2"><span className="ltr-code">{p.value}</span> <span className="text-muted">{p.unit}</span></td>
                  <td className="px-2 py-2 whitespace-nowrap"><Badge tone={st.tone}>{st.label}</Badge></td>
                  <td className="px-2 py-2">
                    {p.note}
                    {p.source_url && (
                      <a href={p.source_url} target="_blank" rel="noreferrer" className="ms-2 text-info-ink underline">منبع</a>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
