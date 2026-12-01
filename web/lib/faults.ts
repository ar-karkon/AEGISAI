// The five fault families (api/app/schemas.py FaultFamily, docs/PLAN.md). Descriptions only — no measured numbers here.
import type { Schema } from "./api";

export type Family = Schema<"FaultFamily">;

export const FAULTS: { code: Family; name: string; real: string; where: "rehearsal" | "monitor" }[] = [
  { code: "F1", name: "یک صفر جا افتاده در قیمت بسته", real: "ایرانسل، مهر ۱۳۹۷", where: "rehearsal" },
  { code: "F2", name: "سرویس داخلی جدید ثبت‌نشده در تعرفه ترجیحی", real: "همراه اول ۱۳۹۹، رگولاتوری ۱۴۰۵", where: "monitor" },
  { code: "F3", name: "تخفیف خرید اول در تمدید زودهنگام", real: "الگوی مهاجرت، Vodafone ۲۰۱۶", where: "monitor" },
  { code: "F4", name: "کسر تکراری در callback پرداخت", real: "الگوی رایج idempotency", where: "rehearsal" },
  { code: "F5", name: "تغییر تعرفه در یک کانال فروش اعمال نشده", real: "EE، Ofcom ۲۰۱۷", where: "monitor" },
];

export const WHERE_LABEL = { rehearsal: "پیش از عرضه", monitor: "پایش پس از عرضه" } as const;
