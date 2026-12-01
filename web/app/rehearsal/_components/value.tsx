import { DASH, rial } from "@/lib/format";

/** expected / actual are free-form in TestResult: integers are rials (contract: money is int rials), anything else is shown as JSON. */
export function TestValue({ v }: { v: unknown }) {
  if (v == null) return <>{DASH}</>;
  if (typeof v === "number" && Number.isInteger(v)) return <>{rial(v)}</>;
  if (typeof v === "string") return <>{v}</>;
  return <span className="ltr-code text-xs">{JSON.stringify(v)}</span>;
}
