"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useApi } from "@/hooks/use-api";
import type { Schema } from "@/lib/api";
import { faNum } from "@/lib/format";
import { ICONS, NAV_GROUPS, activeItem, type NavKey } from "@/lib/nav";
import { cn } from "@/lib/utils";

type Alert = Schema<"Alert">;
type Health = Schema<"Health">;

function NavIcon({ k }: { k: NavKey }) {
  return (
    <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="shrink-0">
      <path d={ICONS[k]} />
    </svg>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const active = activeItem(pathname).key;
  const alerts = useApi<Alert[]>("/alerts");
  const health = useApi<Health>("/health");

  // badges come only from the API; no count is shown while it is unknown
  const openAlerts = alerts.data?.filter((a) => a.state !== "closed").length ?? 0;
  const badges: Partial<Record<NavKey, { n: number; tone: "stop" | "info" }>> = openAlerts ? { monitor: { n: openAlerts, tone: "stop" } } : {};

  const gateway = health.data?.services.find((s) => s.name === "arvan_gateway");

  return (
    <nav
      aria-label="منوی اصلی"
      className="flex w-full flex-col gap-4 border-b border-line bg-card px-3.5 py-4 lg:sticky lg:top-0 lg:h-dvh lg:w-62 lg:shrink-0 lg:gap-5.5 lg:overflow-y-auto lg:border-b-0 lg:border-l lg:py-5.5"
    >
      <Link href="/" className="flex min-h-11 items-center px-2">
        <Image src="/wordmark.png" alt="AEGIS AI" width={124} height={40} priority className="h-10 w-auto object-contain" />
      </Link>

      {/* below lg the groups become one horizontally scrolling row above the content */}
      <div className="-mx-3.5 flex gap-1 overflow-x-auto px-3.5 lg:mx-0 lg:flex-col lg:gap-5.5 lg:overflow-visible lg:px-0">
        {NAV_GROUPS.map((g) => (
          <div key={g.title} data-tech={g.tech || undefined} className="flex shrink-0 gap-1 lg:flex-col lg:gap-0.5">
            <span className="hidden px-3 pb-1.5 text-[11px] font-semibold tracking-wide text-muted-2 lg:block">{g.title}</span>
            {g.items.map((it) => {
              const on = it.key === active;
              const b = badges[it.key];
              return (
                <Link
                  key={it.key}
                  href={it.href}
                  aria-current={on ? "page" : undefined}
                  className={cn(
                    "flex min-h-11 shrink-0 items-center gap-3 rounded-[10px] px-3 py-2.5 text-[14.5px] whitespace-nowrap transition-colors",
                    on ? "bg-ok-soft font-bold text-ok-ink shadow-[inset_-3px_0_0_var(--ok)]" : "font-medium text-ink-2 hover:bg-bg",
                  )}
                >
                  <NavIcon k={it.key} />
                  <span className="flex-1">{it.label}</span>
                  {b && (
                    <span
                      aria-label={`${faNum(b.n)} مورد باز`}
                      className={cn(
                        "flex h-5 min-w-5 items-center justify-center rounded-[10px] px-1.5 text-[11px] font-bold",
                        b.tone === "stop" ? "bg-stop-soft text-stop-ink" : "bg-info-soft text-info-ink",
                      )}
                    >
                      {faNum(b.n)}
                    </span>
                  )}
                </Link>
              );
            })}
          </div>
        ))}
      </div>

      <div data-tech className="mt-auto hidden flex-col gap-2.5 rounded-[14px] border border-line bg-bg p-3.5 lg:flex">
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted">درگاه AI آروان</span>
          <GatewayStatus ok={gateway?.ok} loading={health.status === "loading"} />
        </div>
        {/* model name and monthly token budget are not in the API yet (GET /health); shown as — until they are */}
        <span className="ltr-code text-right text-[12.5px] text-ink">—</span>
        <div className="flex justify-between text-[11.5px] text-muted">
          <span>بودجه توکن این ماه</span>
          <span>—</span>
        </div>
      </div>

      <div className="hidden items-center gap-2.5 px-1.5 lg:flex">
        <span aria-hidden="true" className="flex size-8.5 items-center justify-center rounded-full bg-brand text-[13px] font-bold text-white">
          ک
        </span>
        <div className="flex flex-col">
          <span className="text-[13px] font-bold">کارشناس فروش</span>
          <span className="text-[11.5px] text-muted-2">نقش: تأییدکننده</span>
        </div>
      </div>
    </nav>
  );
}

function GatewayStatus({ ok, loading }: { ok: boolean | undefined; loading: boolean }) {
  if (loading) return <span className="text-xs text-muted-2">…</span>;
  if (ok === undefined) return <span className="text-xs font-semibold text-warn-ink">نامعلوم</span>;
  return (
    <span className={cn("flex items-center gap-1.5 text-xs font-semibold", ok ? "text-ok-ink" : "text-stop-ink")}>
      <span className={cn("size-[7px] rounded-full", ok ? "bg-ok" : "bg-stop")} />
      {ok ? "متصل" : "قطع"}
    </span>
  );
}
