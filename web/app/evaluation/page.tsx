import { Section } from "@/components/ui/section";
import { PENDING } from "@/lib/format";

// metric definitions and prototype targets from docs/PLAN.md «ارزیابی و بنچمارک». Measured values come only from
// `make bench` (bench/out/results.csv); until the page reads that output, every measured cell stays pending.
const METRICS: { name: string; def: string; target: string; ref: string }[] = [
  { name: "کشف پیش از عرضه", def: "سهم سناریوهای F1 و F4 که نسخه خطادار «متوقف» می‌شود", target: "۱۰۰٪", ref: "—" },
  { name: "هشدار اشتباه", def: "هشدار روی نسخه عادی در ۳۰ روز داده", target: "کمتر از ۱ در روز", ref: "—" },
  { name: "تأخیر کشف پس از عرضه", def: "از شروع خطا تا هشدار (F2، F3، F5)", target: "کمتر از ۱ ساعت", ref: "—" },
  { name: "علت درست در ۳ فرضیه اول", def: "فرضیه مطابق ground truth در رتبه ۱ تا ۳", target: "۷۰٪ یا بیشتر", ref: "RCACopilot، ۰٫۷۶۶" },
  { name: "ادعای بدون شاهد", def: "ادعاهای پرونده بدون شناسه شاهد معتبر", target: "۰", ref: "—" },
  { name: "تست معتبر از حادثه", def: "روی خطادار شکست و روی اصلاح‌شده موفق", target: "۶۰٪ یا بیشتر", ref: "LIBRO، ۳۳٪" },
  { name: "پذیرش کارشناس", def: "تست‌های تأییدشده بدون ویرایش اساسی", target: "۷۰٪ یا بیشتر", ref: "Meta ACH، ۷۳٪" },
  { name: "جلوگیری از تکرار", def: "کمپین دوم با همان خطا پیش از عرضه متوقف می‌شود", target: "۱۰۰٪", ref: "—" },
  { name: "زمان و هزینه هر تحقیق", def: "میانه زمان و تومان هر اجرا از ممیزی", target: "اندازه‌گیری و گزارش", ref: "—" },
];

export default function Page() {
  return (
    <Section title="بنچمارک · ۵ خانواده خطا × ۵ seed" note="خروجی make bench">
      <p className="-mt-2 text-xs leading-5 text-muted">
        روی داده مصنوعی و شبیه‌ساز خودمان؛ «اثبات امکان‌پذیری»، نه دقت در محیط واقعی. ستون «اندازه‌گیری‌شده» فقط از خروجی واقعی{" "}
        <span className="ltr-code">bench/out/results.csv</span> پر می‌شود.
      </p>
      <div className="relative overflow-x-auto">
        <table className="w-full min-w-[720px] border-collapse text-[13px]">
          <thead>
            <tr className="border-b border-line text-right text-xs text-muted">
              <th className="px-2 py-2.5 font-semibold">شاخص</th>
              <th className="px-2 py-2.5 font-semibold">تعریف</th>
              <th className="px-2 py-2.5 font-semibold">هدف نمونه اولیه</th>
              <th className="px-2 py-2.5 font-semibold">اندازه‌گیری‌شده</th>
              <th className="px-2 py-2.5 font-semibold">مرجع مقایسه</th>
            </tr>
          </thead>
          <tbody>
            {METRICS.map((m) => (
              <tr key={m.name} className="border-b border-line last:border-0">
                <td className="px-2 py-3 font-semibold">{m.name}</td>
                <td className="px-2 py-3 leading-6 text-ink-2">{m.def}</td>
                <td className="px-2 py-3">{m.target}</td>
                <td className="px-2 py-3 text-xs text-muted-2">{PENDING}</td>
                <td className="px-2 py-3 text-muted">{m.ref}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
