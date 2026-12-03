import { compact } from "@/lib/cond";
import { scrollRegion } from "@/lib/a11y";

/** A DSL condition (Cond) or a given/when map, shown as readable code. */
export function CodeBlock({ value }: { value: unknown }) {
  return (
    <pre className="ltr-code overflow-x-auto rounded-xl bg-[#0B1B2B] p-3.5 text-left text-[12px] leading-5 text-[#E3E8EF]" {...scrollRegion("شرط تست")}>
      {JSON.stringify(compact(value), null, 2)}
    </pre>
  );
}
