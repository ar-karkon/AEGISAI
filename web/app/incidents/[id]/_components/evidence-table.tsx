import { ApiText } from "@/components/ui/api-text";
import { Empty, Section } from "@/components/ui/section";
import { faNum } from "@/lib/format";
import { cn } from "@/lib/utils";
import { RELATION, type Incident, type Relation } from "./types";
import { scrollRegion } from "@/lib/a11y";

export function EvidenceTable({ incident }: { incident: Incident }) {
  // relation of each evidence id to each hypothesis (an id can support one and contradict another)
  const rel = new Map<string, { rank: number; r: Relation }[]>();
  for (const h of incident.hypotheses) {
    for (const r of ["supporting", "contradicting", "missing"] as const) {
      for (const id of h[r]) rel.set(id, [...(rel.get(id) ?? []), { rank: h.rank, r }]);
    }
  }
  return (
    <Section title="پرونده شواهد" note={`${faNum(incident.evidence.length)} شاهد · هر ردیف خروجی یک ابزار فقط‌خواندنی`}>
      {incident.evidence.length === 0 ? (
        <Empty>شاهدی ثبت نشده است.</Empty>
      ) : (
        <div className="relative overflow-x-auto" {...scrollRegion("جدول شاهدها")}>
          <table className="w-full min-w-[620px] border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-line text-right text-xs text-muted">
                <th className="px-2 py-2.5 font-semibold">شاهد</th>
                <th className="px-2 py-2.5 font-semibold">ابزار</th>
                <th className="px-2 py-2.5 font-semibold">یافته</th>
                <th className="px-2 py-2.5 font-semibold">ردیف</th>
                <th className="px-2 py-2.5 font-semibold">رابطه با فرضیه</th>
              </tr>
            </thead>
            <tbody>
              {incident.evidence.map((e) => (
                <tr key={e.evidence_id} id={e.evidence_id} className="scroll-mt-6 border-b border-line last:border-0 target:bg-info-soft">
                  <td className="px-2 py-3">
                    <span className="ltr-code text-xs font-semibold text-info-ink">{e.evidence_id}</span>
                  </td>
                  <td className="px-2 py-3">
                    <span className="ltr-code text-xs">{e.tool}</span>
                  </td>
                  <td className="px-2 py-3 leading-6">
                    <ApiText text={e.summary} />
                  </td>
                  <td className="px-2 py-3">{faNum(e.rows)}</td>
                  <td className="px-2 py-3">
                    <div className="flex flex-wrap gap-1">
                      {(rel.get(e.evidence_id) ?? []).map((x) => (
                        <span key={`${x.rank}${x.r}`} className={cn("rounded-md px-2 py-0.5 text-[11.5px] font-semibold no-underline", RELATION[x.r].cls.replace(/line-through|decoration-\S+/g, ""))}>
                          فرضیه {faNum(x.rank)}: {RELATION[x.r].label}
                        </span>
                      ))}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}
