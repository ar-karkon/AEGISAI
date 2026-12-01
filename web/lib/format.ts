// Display helpers. A value the API leaves null is shown as «—», never as an invented number.

export const DASH = "—";
export const PENDING = "[در انتظار اجرا]";

const num = new Intl.NumberFormat("fa-IR");

export function faNum(n: number | null | undefined): string {
  return n == null ? DASH : num.format(n);
}

/** Money is always integer rials in the API. */
export function rial(n: number | null | undefined): string {
  return n == null ? DASH : `${num.format(n)} ریال`;
}

/** 1 toman = 10 rials. */
export function toman(rials: number | null | undefined): string {
  return rials == null ? DASH : `${num.format(Math.round(rials / 10))} تومان`;
}

/** Basis points (1/100 of a percent) → «۱۲٫۳۴٪». */
export function bpPercent(bp: number | null | undefined, digits = 2): string {
  if (bp == null) return DASH;
  const f = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: digits });
  return `${f.format(bp / 100)}٪`;
}

const dt = new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tehran" });

/** API times are UTC-aware ISO strings; shown in Tehran time. */
export function faDateTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? DASH : dt.format(d);
}

/** Latin digits in an id-like string (e.g. clause "3") → Persian digits, for display only. */
export function faDigits(s: string): string {
  return s.replace(/[0-9]/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]);
}
