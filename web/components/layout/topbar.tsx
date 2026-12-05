"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useApi } from "@/hooks/use-api";
import type { Schema } from "@/lib/api";
import { STAGES, activeItem } from "@/lib/nav";
import { cn } from "@/lib/utils";
import { Guide } from "./guide";

type Alert = Schema<"Alert">;
type Health = Schema<"Health">;

export function Topbar() {
  const pathname = usePathname();
  const item = activeItem(pathname);
  const cur = STAGES.findIndex((s) => s.key === item.stage);
  const alerts = useApi<Alert[]>("/alerts");
  const health = useApi<Health>("/health");
  // the dot sits next to «آروان», so it shows the model gateway, not overall health
  const gateway = health.data?.services.find((x) => x.name === "arvan_gateway");
  const hasOpenAlert = alerts.data?.some((a) => a.state !== "closed") ?? false;

  return (
    <header className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label data-tech className="flex h-11 min-w-55 flex-[0_1_380px] items-center gap-2.5 rounded-xl border border-line bg-card px-3.5 text-muted-2">
          <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <circle cx="11" cy="11" r="7" />
            <path d="M21 21l-4.3-4.3" />
          </svg>
          <span className="sr-only">جست‌وجو</span>
          <input
            type="search"
            placeholder="جست‌وجوی کمپین، قاعده، هشدار، شاهد…"
            className="flex-1 bg-transparent text-[13.5px] text-ink outline-none placeholder:text-muted-2"
          />
        </label>
        <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
          <span className="flex items-center gap-1.5 rounded-full border border-[#F6DFAE] bg-warn-soft px-3 py-1.5 font-semibold text-warn-ink">
            داده نمونه مصنوعی
          </span>
          <span className="flex items-center gap-1.5 rounded-full border border-line bg-card px-3 py-1.5 text-ink-2">
            <span
              role="img"
              aria-label={gateway == null ? "وضعیت درگاه نامعلوم" : gateway.ok ? "درگاه متصل" : "درگاه قطع"}
              className={cn("size-[7px] rounded-full", gateway == null ? "bg-warn" : gateway.ok ? "bg-ok" : "bg-stop")}
            />
            آروان · <span className="ltr-code">aegis-demo</span>
          </span>
          <Link
            href="/monitor"
            aria-label={hasOpenAlert ? "اعلان‌ها: هشدار باز" : "اعلان‌ها"}
            className="relative flex size-11 items-center justify-center rounded-xl border border-line bg-card text-ink-2 hover:bg-bg"
          >
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
              <path d="M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0" />
            </svg>
            {hasOpenAlert && <span className="absolute top-2 right-2 size-2 rounded-full border-2 border-white bg-stop animate-alert-pulse" />}
          </Link>
        </div>
      </div>

      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <span className="text-[12.5px] text-muted-2">{item.crumb}</span>
          <h1 className="m-0 text-[26px] font-extrabold tracking-tight">{item.label}</h1>
        </div>
        <nav aria-label="مسیر کار AEGIS" className="flex max-w-full items-center gap-1 overflow-x-auto rounded-full border border-line bg-card p-1">
          {STAGES.map((s, i) => {
            // only the current step is marked: page order says nothing about what the user has actually done
            const on = i === cur;
            return (
              <Link
                key={s.key}
                href={s.href}
                aria-current={on ? "step" : undefined}
                className={cn(
                  "flex min-h-9 shrink-0 items-center gap-2 rounded-full py-1.5 ps-4 pe-3.5 text-[13.5px] transition-colors",
                  on ? "bg-brand font-bold text-white" : "text-muted hover:bg-bg",
                )}
              >
                <span
                  className={cn(
                    "flex size-5.5 items-center justify-center rounded-full text-xs font-bold",
                    on ? "bg-ok text-brand" : "bg-[#EEF1F5] text-muted",
                  )}
                >
                  {new Intl.NumberFormat("fa-IR").format(i + 1)}
                </span>
                {s.label}
              </Link>
            );
          })}
        </nav>
      </div>
      <Guide />
    </header>
  );
}
