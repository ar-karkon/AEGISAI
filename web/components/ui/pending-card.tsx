import { PENDING } from "@/lib/format";

/** A design card whose data the API does not provide yet: says so instead of drawing sample numbers. */
export function PendingCard({ title, reason }: { title: string; reason: string }) {
  return (
    <section className="flex flex-col gap-3 rounded-card border border-dashed border-line bg-card p-5 animate-card-in">
      <h2 className="text-base font-extrabold">{title}</h2>
      <p className="text-sm font-semibold text-muted-2">{PENDING}</p>
      <p className="text-[13px] leading-6 text-muted">{reason}</p>
    </section>
  );
}
