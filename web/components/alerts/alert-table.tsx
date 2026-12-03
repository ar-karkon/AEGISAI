import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { faDateTime, faNum, rial } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ALERT_STATE, SEVERITY, type Alert } from "./alert-card";
import { scrollRegion } from "@/lib/a11y";

/** «همه هشدارها»: one row per alert, every cell straight from GET /alerts. z = the largest robust z among its signals. */
export function AlertTable({ alerts }: { alerts: Alert[] }) {
  const open = alerts.filter((a) => a.state !== "closed").length;
  return (
    <section className="flex flex-col gap-3 rounded-card border border-line bg-card p-5 animate-card-in">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-extrabold">همه هشدارها</h2>
        <span className="flex gap-2 text-xs">
          <Badge tone={open ? "stop" : undefined}>باز {faNum(open)}</Badge>
          <Badge>بسته {faNum(alerts.length - open)}</Badge>
        </span>
      </div>
      <div className="relative overflow-x-auto" {...scrollRegion("جدول همه هشدارها")}>
        <table className="w-full min-w-[760px] border-collapse text-[13px]">
          <thead>
            <tr className="border-b border-line text-right text-xs text-muted">
              <th className="px-2 py-2.5 font-semibold">شناسه</th>
              <th className="px-2 py-2.5 font-semibold">شدت</th>
              <th className="px-2 py-2.5 font-semibold">شاخص</th>
              <th className="px-2 py-2.5 font-semibold">کمپین</th>
              <th className="px-2 py-2.5 font-semibold">شروع</th>
              <th className="px-2 py-2.5 font-semibold">z</th>
              <th className="px-2 py-2.5 font-semibold">اثر مالی</th>
              <th className="px-2 py-2.5 font-semibold">وضعیت</th>
            </tr>
          </thead>
          <tbody>
            {alerts.map((a) => {
              const zs = a.signals.map((s) => s.robust_z).filter((z): z is number => z != null);
              return (
                <tr key={a.alert_id} className="border-b border-line last:border-0 hover:bg-bg">
                  <td className="px-2 py-2.5">
                    <Link href="/incidents" className="ltr-code text-xs font-semibold text-info-ink hover:underline">
                      {a.alert_id}
                    </Link>
                  </td>
                  <td className="px-2 py-2.5">
                    <Badge tone={SEVERITY[a.severity].tone}>{SEVERITY[a.severity].label}</Badge>
                  </td>
                  <td className="ltr-code px-2 py-2.5 text-xs">{a.metric}</td>
                  <td className="ltr-code px-2 py-2.5 text-xs text-muted">{a.campaign_id ?? "—"}</td>
                  <td className="px-2 py-2.5 text-xs text-muted">{faDateTime(a.started_at)}</td>
                  <td className="px-2 py-2.5">{zs.length ? faNum(Math.max(...zs)) : "—"}</td>
                  <td className={cn("px-2 py-2.5 font-bold", a.impact_irr ? "text-stop-ink" : "")}>{rial(a.impact_irr)}</td>
                  <td className="px-2 py-2.5">{ALERT_STATE[a.state]}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
