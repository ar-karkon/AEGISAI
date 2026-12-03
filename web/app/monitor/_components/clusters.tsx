import { Empty, Section } from "@/components/ui/section";
import type { Schema } from "@/lib/api";
import { faNum } from "@/lib/format";
import { cn } from "@/lib/utils";

type Cluster = Schema<"ComplaintCluster">;

const fmt1 = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 });

export function Clusters({ clusters }: { clusters: Cluster[] }) {
  const max = Math.max(1, ...clusters.map((c) => c.size));
  return (
    <Section title="موج شکایت" note="خوشه‌بندی تیکت‌ها · رشد نسبت به پایه">
      {clusters.length === 0 ? (
        <Empty>خوشه شکایتی در این بازپخش نیست.</Empty>
      ) : (
        <ul className="flex flex-col gap-3">
          {[...clusters]
            .sort((a, b) => b.growth_ratio - a.growth_ratio)
            .map((c) => {
              const surge = c.growth_ratio >= 3;
              return (
                <li key={c.cluster_id} className="flex flex-col gap-1.5">
                  <div className="flex flex-wrap items-baseline justify-between gap-2 text-[13px]">
                    <span className="font-semibold">{c.label_fa}</span>
                    <span className={cn("font-bold", surge ? "text-warn-ink" : "text-muted")}>
                      {faNum(c.size)} تیکت · ×{fmt1.format(c.growth_ratio)}
                    </span>
                  </div>
                  <div className="h-2 overflow-hidden rounded bg-line">
                    <div className={cn("h-full origin-right animate-bar-grow rounded", surge ? "bg-warn" : "bg-info")} style={{ width: `${(c.size / max) * 100}%` }} />
                  </div>
                  {c.sample_ticket_ids.length > 0 && (
                    <span className="ltr-code text-right text-[11px] text-muted-2">{c.sample_ticket_ids.slice(0, 4).join("  ")}</span>
                  )}
                </li>
              );
            })}
        </ul>
      )}
    </Section>
  );
}
