"use client";

import { ApiErrorBox, Loading } from "@/components/ui/api-status";
import { Badge } from "@/components/ui/badge";
import { Empty, Section } from "@/components/ui/section";
import { useApi } from "@/hooks/use-api";
import { API_BASE, type Schema } from "@/lib/api";
import { faNum } from "@/lib/format";

type Health = Schema<"Health">;

const NAMES: Record<string, string> = { api: "API", db: "پایگاه داده (Postgres + pgvector)", arvan_gateway: "درگاه AI آروان" };

/** Read-only in the MVP (docs/DESIGN.md): what GET /health reports. Keys live only in the server's .env. */
export default function Page() {
  const h = useApi<Health>("/health");
  return (
    <div className="grid gap-5 xl:grid-cols-2">
      <Section title="وضعیت سرویس‌ها" note="فقط‌خواندنی · GET /health">
        {h.status === "loading" ? (
          <Loading />
        ) : h.status === "error" ? (
          <ApiErrorBox error={h.error} onRetry={h.reload} />
        ) : h.data.services.length === 0 ? (
          <Empty>سرور وضعیت هیچ سرویسی را گزارش نکرد.</Empty>
        ) : (
          <ul className="flex flex-col">
            {h.data.services.map((s) => (
              <li key={s.name} className="flex flex-wrap items-center justify-between gap-2 border-b border-line py-3 last:border-0">
                <span className="flex flex-col">
                  <span className="text-[14px] font-semibold">{NAMES[s.name] ?? s.name}</span>
                  {s.detail && <span className="ltr-code text-right text-[11.5px] text-muted-2">{s.detail}</span>}
                </span>
                <span className="flex items-center gap-2">
                  {s.latency_ms != null && <span className="text-xs text-muted">{faNum(s.latency_ms)} ms</span>}
                  <Badge tone={s.ok ? "ok" : "stop"}>{s.ok ? "سالم" : "قطع"}</Badge>
                </span>
              </li>
            ))}
          </ul>
        )}
        <button type="button" onClick={h.reload} className="min-h-11 self-start rounded-lg border border-line px-4 text-sm font-semibold text-ink-2 hover:bg-bg">
          بررسی دوباره
        </button>
      </Section>
      <Section title="پیکربندی">
        <dl className="flex flex-col text-[13.5px]">
          <Row k="نسخه API" v={h.data ? <span className="ltr-code">{h.data.version}</span> : "—"} />
          <Row k="نشانی API" v={<span className="ltr-code">{API_BASE}</span>} />
          <Row k="کلیدها" v="فقط در .env سرور؛ مرورگر هیچ کلیدی ندارد" />
          <Row k="داده" v="عمومی و مصنوعی با seed ثابت؛ بدون داده واقعی مشتری" />
        </dl>
        <p className="text-xs leading-5 text-muted">تغییر تنظیمات از رابط کاربری در نسخه اول پشتیبانی نمی‌شود.</p>
      </Section>
    </div>
  );
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex flex-wrap justify-between gap-2 border-b border-line py-2.5 last:border-0">
      <dt className="text-muted">{k}</dt>
      <dd className="font-semibold">{v}</dd>
    </div>
  );
}
