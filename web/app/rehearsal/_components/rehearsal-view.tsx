"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiErrorBox, Loading } from "@/components/ui/api-status";
import { ApiError, get, pollJob, post, type Job } from "@/lib/api";
import { CommercialAdvisory } from "../../society/_components/advisory-card";
import { CompareVersions } from "./compare-versions";
import { FailureTable } from "./failure-table";
import { FailuresByRule } from "./failures-by-rule";
import { JobProgress } from "./job-progress";
import { ReadinessReport } from "./readiness-report";
import { RunPanel } from "./run-panel";
import type { Family, Report, Version } from "./types";
import { Verdict } from "./verdict";

/**
 * Rehearsal page (design/screens/Rehearsal.dc.html).
 * POST /rehearsals → Job → poll GET /jobs/{id} until done → GET /rehearsals/{result_ref}/report.
 * `?report=RH-…` opens an existing report (e.g. linked from the overview).
 */
export function RehearsalView() {
  const router = useRouter();
  const params = useSearchParams();
  const reportId = params.get("report");
  // ?ruleset=<id>: the ruleset a circular page just locked; without it the API uses its demo ruleset
  const rulesetParam = params.get("ruleset");

  const [version, setVersion] = useState<Version>("buggy");
  const [faults, setFaults] = useState<Family[] | null>(null); // null = all five switches (API default)
  const [job, setJob] = useState<Job | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  // the latest report of each version run in this session, for the three-version comparison
  const [byVersion, setByVersion] = useState<Partial<Record<Version, Report>>>({});
  const abortRef = useRef<AbortController | null>(null);

  const keep = useCallback((r: Report) => {
    setReport(r);
    setByVersion((m) => ({ ...m, [r.sut_version]: r }));
  }, []);

  // open a report named in the URL
  useEffect(() => {
    if (!reportId || report?.rehearsal_id === reportId) return;
    const ctrl = new AbortController();
    setError(null);
    get<Report>(`/rehearsals/${encodeURIComponent(reportId)}/report`, ctrl.signal).then(
      (r) => {
        keep(r);
        setVersion(r.sut_version);
      },
      (e: unknown) => {
        if (e instanceof ApiError) setError(e);
      },
    );
    return () => ctrl.abort();
  }, [reportId, report?.rehearsal_id, keep]);

  useEffect(() => () => abortRef.current?.abort(), []);

  async function run() {
    // the ruleset stays the same across runs (buggy, then fixed, then normal), even after the URL names a report
    const rulesetId = rulesetParam ?? report?.ruleset_id ?? null;
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setRunning(true);
    setError(null);
    setReport(null);
    setJob(null);
    try {
      const body = { sut_version: version, ...(rulesetId ? { ruleset_id: rulesetId } : {}), ...(version === "buggy" && faults ? { faults } : {}) };
      const created = await post<Job>("/rehearsals", body, ctrl.signal);
      const done = await pollJob(created, { onUpdate: setJob, signal: ctrl.signal });
      if (done.state === "failed" || !done.result_ref) {
        throw new ApiError(500, `/jobs/${done.job_id}`, done.error ?? "job failed without a result");
      }
      const r = await get<Report>(`/rehearsals/${encodeURIComponent(done.result_ref)}/report`, ctrl.signal);
      keep(r);
      router.replace(`/rehearsal?report=${encodeURIComponent(r.rehearsal_id)}&ruleset=${encodeURIComponent(r.ruleset_id)}`, { scroll: false });
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return;
      setError(e instanceof ApiError ? e : new ApiError(0, "/rehearsals", String(e)));
    } finally {
      if (abortRef.current === ctrl) setRunning(false);
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <RunPanel
        version={version}
        onVersion={(v) => setVersion(v)}
        faults={faults}
        onFaults={setFaults}
        running={running}
        onRun={run}
        rulesetId={report?.ruleset_id ?? rulesetParam}
      />

      {running && <JobProgress job={job} version={version} />}
      {error && <ApiErrorBox error={error} onRetry={run} />}
      {!report && !running && !error && reportId && <Loading />}

      {report && (
        <>
          <Verdict report={report} />
          {/* the rule × product-family coverage matrix needs a field RehearsalReport does not have yet: not shown until it does */}
          <FailuresByRule failures={report.failures} />
          {report.failures.length > 0 && <FailureTable failures={report.failures} />}
          <div className="grid gap-5 xl:grid-cols-[3fr_2fr]">
            <CompareVersions byVersion={byVersion} />
            <ReadinessReport report={report} />
          </div>
          {/* advisory, from the AI society (web/app/society): never part of the rehearsal verdict above */}
          <CommercialAdvisory />
        </>
      )}
    </div>
  );
}
