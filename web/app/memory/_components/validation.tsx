import type { Schema } from "@/lib/api";
import { faNum } from "@/lib/format";
import { cn } from "@/lib/utils";

type V = Schema<"TestValidation">;
type Outcome = Schema<"TestOutcome">;

const OUT: Record<Outcome, string> = { pass: "عبور", fail: "شکست", unknown: "نامعلوم", error: "خطا" };

// a regression test is valid when it fails on buggy and passes on fixed and normal
const WANT: { key: "buggy" | "fixed" | "normal"; label: string; want: Outcome }[] = [
  { key: "buggy", label: "نسخه خطادار", want: "fail" },
  { key: "fixed", label: "نسخه اصلاح‌شده", want: "pass" },
  { key: "normal", label: "نسخه عادی", want: "pass" },
];

export function isValid(v: V): boolean {
  return WANT.every((w) => v[w.key] === w.want);
}

export function Validation({ v }: { v: V }) {
  return (
    <div className="flex flex-col gap-3">
      <ul className="flex flex-col gap-2">
        {WANT.map((w) => {
          const got = v[w.key];
          const ok = got === w.want;
          return (
            <li key={w.key} className={cn("flex items-center justify-between gap-3 rounded-xl border-2 px-4 py-3", ok ? "border-ok bg-ok-soft" : "border-warn bg-warn-soft")}>
              <span className="flex flex-col">
                <span className="text-[13px] font-semibold">{w.label}</span>
                <span className={cn("text-[11.5px] font-semibold", ok ? "text-ok-ink" : "text-warn-ink")}>
                  {ok ? "✓ همان که باید" : `باید «${OUT[w.want]}» باشد`}
                </span>
              </span>
              <span className={cn("text-lg font-black", got === "fail" ? "text-stop-ink" : got === "pass" ? "text-ok-ink" : "text-warn-ink")}>{OUT[got]}</span>
            </li>
          );
        })}
      </ul>
      <span className="text-xs text-muted">
        {faNum(v.attempts)} تلاش (حداکثر ۲ بار اصلاح) · اعتبارسنجی با رانر قطعی، نه مدل
      </span>
    </div>
  );
}
