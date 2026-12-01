import { cn } from "@/lib/utils";
import { RELATION, type Relation } from "./types";

/** Clickable evidence id: jumps to its row in the evidence table. */
export function EvidenceChip({ id, rel }: { id: string; rel: Relation }) {
  return (
    <a
      href={`#${id}`}
      title={RELATION[rel].label}
      className={cn("ltr-code inline-flex min-h-8 items-center rounded-lg px-2.5 text-xs font-semibold hover:underline", RELATION[rel].cls)}
    >
      {id}
    </a>
  );
}
