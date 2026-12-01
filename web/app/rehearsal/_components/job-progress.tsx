import type { Job } from "@/lib/api";
import { bpPercent } from "@/lib/format";
import { versionLabel, type Version } from "./types";

export function JobProgress({ job, version }: { job: Job | null; version: Version }) {
  const bp = job?.progress_bp ?? 0;
  return (
    <section aria-live="polite" className="flex flex-col gap-2.5 rounded-card border border-line bg-card p-5">
      <div className="flex justify-between text-sm">
        <span className="font-semibold">در حال اجرا روی {versionLabel(version)}…</span>
        <span>{job ? bpPercent(bp, 0) : "—"}</span>
      </div>
      <div
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={10000}
        aria-valuenow={bp}
        className="h-2.5 overflow-hidden rounded-md bg-line"
      >
        <div className="h-full rounded-md bg-linear-to-l from-ok to-info transition-[width]" style={{ width: `${bp / 100}%` }} />
      </div>
      {job && (
        <span className="ltr-code text-right text-xs text-muted-2">
          {job.job_id} · {job.state}
          {job.worker ? ` · ${job.worker}` : ""}
        </span>
      )}
    </section>
  );
}
