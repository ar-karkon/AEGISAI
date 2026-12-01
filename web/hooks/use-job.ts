"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, pollJob, post, type Job } from "@/lib/api";

/**
 * POST something that answers with a Job, poll it until done/failed, and hand back its `result_ref`.
 * A job in state `failed` (or done without a result) becomes an ApiError with the job's own error text.
 */
export function useJob() {
  const [job, setJob] = useState<Job | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const ctrlRef = useRef<AbortController | null>(null);

  useEffect(() => () => ctrlRef.current?.abort(), []);

  const run = useCallback(async (path: string, body?: unknown): Promise<string | null> => {
    ctrlRef.current?.abort();
    const ctrl = new AbortController();
    ctrlRef.current = ctrl;
    setRunning(true);
    setError(null);
    setJob(null);
    try {
      const created = await post<Job>(path, body, ctrl.signal);
      const done = await pollJob(created, { onUpdate: setJob, signal: ctrl.signal });
      if (done.state === "failed" || !done.result_ref) {
        throw new ApiError(500, `/jobs/${done.job_id}`, done.error ?? "job finished without a result");
      }
      return done.result_ref;
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return null;
      setError(e instanceof ApiError ? e : new ApiError(0, path, String(e)));
      return null;
    } finally {
      if (ctrlRef.current === ctrl) setRunning(false);
    }
  }, []);

  return { job, running, error, run, clearError: () => setError(null) };
}
