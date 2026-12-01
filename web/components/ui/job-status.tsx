"use client";

import { useEffect, useState } from "react";
import type { Job } from "@/lib/api";
import { bpPercent, faNum } from "@/lib/format";

const STATE: Record<Job["state"], string> = { queued: "در صف", running: "در حال اجرا", done: "تمام", failed: "شکست" };

/** Live state of a polled job; warns when it sits in the queue (no worker picking it up). */
export function JobStatus({ job, running }: { job: Job | null; running: boolean }) {
  const [since, setSince] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const queued = running && job?.state === "queued";

  useEffect(() => {
    if (!queued) {
      setSince(null);
      return;
    }
    setSince((s) => s ?? Date.now());
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [queued]);

  if (!running || !job) return null;
  const waited = since ? Math.floor((now - since) / 1000) : 0;
  return (
    <span aria-live="polite" className="flex flex-col items-end gap-0.5 text-[11.5px] text-muted">
      <span>
        {STATE[job.state]}
        {job.state === "running" ? ` · ${bpPercent(job.progress_bp, 0)}` : ""} · <span className="ltr-code">{job.job_id}</span>
      </span>
      {queued && waited >= 20 && (
        <span className="font-semibold text-warn-ink">{faNum(waited)} ثانیه در صف؛ آیا worker در حال اجراست؟</span>
      )}
    </span>
  );
}
