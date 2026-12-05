import { FAULTS } from "@/lib/faults";
import { cn } from "@/lib/utils";
import { FAMILIES, VERSIONS, type Family, type Version } from "./types";

interface Props {
  version: Version;
  onVersion: (v: Version) => void;
  faults: Family[] | null;
  onFaults: (f: Family[] | null) => void;
  running: boolean;
  onRun: () => void;
  rulesetId: string | null;
}

const VERSION_HELP: Record<Version, string> = {
  buggy: "سامانه فروش با خطاهای روشن‌شده در کلیدهای خطا (مثل همان خطاهایی که در عمل رخ داده‌اند).",
  fixed: "همان سامانه پس از رفع خطاها؛ باید «آماده» شود.",
  normal: "سامانه بدون هیچ خطا؛ برای اطمینان از اینکه پیش‌آزمون هشدار اشتباه نمی‌دهد.",
};

export function RunPanel({ version, onVersion, faults, onFaults, running, onRun, rulesetId }: Props) {
  const toggle = (f: Family) => {
    const cur = faults ?? FAMILIES;
    const next = cur.includes(f) ? cur.filter((x) => x !== f) : [...cur, f].sort();
    onFaults(next.length === FAMILIES.length ? null : next);
  };

  return (
    <section className="flex flex-wrap items-end justify-between gap-5 rounded-card border border-line bg-card p-5 animate-card-in">
      <div className="flex flex-wrap items-end gap-6">
        <div className="flex flex-col gap-1.5">
          <span className="text-xs font-semibold text-muted">قاعده‌نامه</span>
          <span className="ltr-code flex min-h-10 items-center text-[13.5px] text-info-ink">{rulesetId ?? "پیش‌فرض سرور"}</span>
        </div>

        <div className="flex flex-col gap-1.5">
          <span id="ver-label" className="text-xs font-semibold text-muted">
            نسخه سیستم فروش (شبیه‌ساز)
          </span>
          <div role="group" aria-labelledby="ver-label" className="flex gap-1 rounded-xl bg-bg p-1">
            {VERSIONS.map((v) => {
              const on = v.key === version;
              return (
                <button
                  key={v.key}
                  type="button"
                  aria-pressed={on}
                  disabled={running}
                  onClick={() => onVersion(v.key)}
                  className={cn(
                    "min-h-11 rounded-[9px] px-4 text-[13.5px] transition-all disabled:cursor-not-allowed",
                    on ? "bg-card font-extrabold text-brand shadow-[0_1px_4px_rgba(10,37,64,.12)]" : "font-semibold text-muted hover:text-ink",
                  )}
                >
                  {v.label}
                </button>
              );
            })}
          </div>
        </div>

        {version === "buggy" && (
          <div className="flex flex-col gap-1.5">
            <span id="fault-label" className="text-xs font-semibold text-muted">
              کلیدهای خطا
            </span>
            <div role="group" aria-labelledby="fault-label" dir="ltr" className="flex gap-1">
              {FAMILIES.map((f) => {
                const on = (faults ?? FAMILIES).includes(f);
                return (
                  <button
                    key={f}
                    type="button"
                    title={FAULTS.find((x) => x.code === f)?.name}
                    aria-pressed={on}
                    disabled={running || (on && faults?.length === 1)}
                    onClick={() => toggle(f)}
                    className={cn(
                      "ltr-code min-h-11 min-w-11 rounded-[9px] border px-2.5 text-[12.5px] font-semibold transition-colors disabled:cursor-not-allowed",
                      on ? "border-warn bg-warn-soft text-warn-ink" : "border-line bg-card text-muted-2",
                    )}
                  >
                    {f}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      <button
        type="button"
        onClick={onRun}
        disabled={running}
        className="flex min-h-12 items-center gap-2.5 rounded-xl bg-brand px-6 text-[15px] font-bold text-white transition-opacity hover:opacity-90 disabled:opacity-60"
      >
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="var(--ok)">
          <path d="M6 4l14 8-14 8z" />
        </svg>
        {running ? "در حال اجرا…" : "اجرای پیش‌آزمون"}
      </button>

      <div className="flex w-full flex-col gap-1.5 border-t border-line pt-3 text-[12.5px] leading-6 text-ink-2">
        <p className="m-0">
          <b className="text-ink">{VERSIONS.find((v) => v.key === version)?.long}:</b> {VERSION_HELP[version]} در دمو، سامانه فروش یک شبیه‌ساز است؛ در
          استفاده واقعی همین آزمون روی پیکربندی سامانه فروش اپراتور اجرا می‌شود.
        </p>
        {version === "buggy" && (
          <ul className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 p-0">
            {FAULTS.filter((x) => (faults ?? FAMILIES).includes(x.code)).map((x) => (
              <li key={x.code}>
                <span className="ltr-code font-semibold text-warn-ink">{x.code}</span> {x.name}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
