import { ApiText } from "@/components/ui/api-text";
import type { Schema } from "@/lib/api";
import { UNMEASURED } from "@/lib/format";

type Report = Schema<"EvaluationReport">;
const PRE_LAUNCH = "کشف پیش از عرضه"; // metric name as bench/run.py writes it

/**
 * The two «بنچمارک» cells of a fault family on the overview, straight from GET /evaluation:
 * a family caught before launch shows bench's pre-launch metric (F1 and F4 together, as bench measures it);
 * a family caught after launch shows its monitor row (detected share, median time from fault start to alert).
 */
export function BenchCells({ code, where, report }: { code: string; where: string; report: Report | null }) {
  const bench = report?.bench ?? null;
  let detected: string | null = null;
  let delay: string | null = null;
  if (bench && where === "rehearsal") {
    const m = bench.metrics.find((x) => x.name === PRE_LAUNCH);
    detected = m && m.value !== "—" ? m.value : null;
    delay = detected ? "پیش از عرضه" : null;
  } else if (bench) {
    const f = (bench.families ?? []).find((x) => x.family === code);
    detected = f?.detected ?? null;
    delay = f && f.median_time_to_detect !== "—" ? f.median_time_to_detect : null;
  }
  const cell = (v: string | null) =>
    v ? <ApiText text={v} /> : <span className="text-xs text-muted-2">{UNMEASURED}</span>;
  return (
    <>
      <td className="px-2 py-3">{cell(detected)}</td>
      <td className="px-2 py-3">{cell(delay)}</td>
    </>
  );
}
