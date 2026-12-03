import { PENDING, bpPercent } from "@/lib/format";
import { cn } from "@/lib/utils";
import { VERSIONS, type Report, type Version } from "./types";

/** Same test suite on the three versions; only versions run in this session have numbers. */
export function CompareVersions({ byVersion }: { byVersion: Partial<Record<Version, Report>> }) {
  return (
    <section className="flex flex-col gap-4 rounded-card border border-line bg-card p-5 animate-card-in">
      <h2 className="text-base font-extrabold">سه نسخه، یک مجموعه تست</h2>
      {VERSIONS.map((v) => {
        const r = byVersion[v.key];
        const total = r ? Object.values(r.counts).reduce((a, b) => a + b, 0) : 0;
        const bp = (k: string) => (r && total ? Math.round(((r.counts[k] ?? 0) * 10000) / total) : 0);
        return (
          <div key={v.key} className="flex flex-col gap-2">
            <div className="flex justify-between text-[13.5px]">
              <span className="font-semibold">{v.long}</span>
              {r ? (
                <span className={cn("font-extrabold", r.readiness === "blocked" ? "text-stop-ink" : "text-ok-ink")}>
                  {r.readiness === "blocked" ? "متوقف" : "آماده"}
                </span>
              ) : (
                <span className="text-xs text-muted-2">{PENDING}</span>
              )}
            </div>
            <div
              className="flex h-2.5 origin-right animate-bar-grow overflow-hidden rounded-md bg-line"
              aria-label={r ? `عبور ${bpPercent(bp("pass"))}، نامعلوم ${bpPercent(bp("unknown"))}، شکست ${bpPercent(bp("fail"))}` : undefined}
              role={r ? "img" : undefined}
            >
              {r && (
                <>
                  <div className="bg-ok" style={{ width: `${bp("pass") / 100}%` }} />
                  <div className="bg-warn" style={{ width: `${bp("unknown") / 100}%` }} />
                  <div className="bg-stop" style={{ width: `${bp("fail") / 100}%` }} />
                </>
              )}
            </div>
          </div>
        );
      })}
      <div className="flex flex-wrap gap-4 text-xs text-muted">
        <Legend cls="bg-ok" label="عبور" />
        <Legend cls="bg-warn" label="نامعلوم" />
        <Legend cls="bg-stop" label="شکست" />
      </div>
    </section>
  );
}

function Legend({ cls, label }: { cls: string; label: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className={cn("size-2.5 rounded-sm", cls)} />
      {label}
    </span>
  );
}
