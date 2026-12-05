"use client";

import Link from "next/link";
import { ApiText } from "@/components/ui/api-text";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiErrorBox, Loading } from "@/components/ui/api-status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, Section } from "@/components/ui/section";
import { useApi } from "@/hooks/use-api";
import { JobStatus } from "@/components/ui/job-status";
import { useJob } from "@/hooks/use-job";
import { ApiError, get, patch, post, type Schema } from "@/lib/api";
import { faDateTime, faDigits, faNum } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ClauseText } from "./clause-text";
import { RuleCard } from "./rule-card";

type Document = Schema<"Document">;
type RuleSet = Schema<"RuleSet-Output">;
type Extraction = Schema<"ExtractionOut">;
type Rule = Schema<"Rule-Output">;

const ACTOR = "human:sales_expert";

interface Loaded {
  ruleset: RuleSet;
  rejected: Record<string, unknown>[];
  unresolved: string[];
}

const REJECT_REASON: Record<string, string> = {
  missing_source: "بدون بند مرجع",
  wrong_clause: "بند اشتباه",
  quote_not_in_clause: "نقل‌قول در متن بند نیست",
  bad_condition: "شرط نامعتبر",
  unknown_field: "فیلد ناشناخته",
  number_not_in_clause: "عدد در متن بند نیست",
  llm_error: "خطای مدل",
};

/** GET /extractions/{id} (draft + rejected proposals); a ruleset stored without an extraction falls back to GET /rulesets/{id}. */
async function loadRuleset(id: string, signal: AbortSignal): Promise<Loaded> {
  const enc = encodeURIComponent(id);
  try {
    const x = await get<Extraction>(`/extractions/${enc}`, signal);
    return { ruleset: x.ruleset, rejected: x.rejected, unresolved: x.unresolved_clauses };
  } catch (e) {
    if (!(e instanceof ApiError) || (e.status !== 404 && e.status !== 501)) throw e;
    const rs = await get<RuleSet>(`/rulesets/${enc}`, signal);
    const unresolved = [...new Set(rs.rules.filter((r) => r.status === "unresolved").map((r) => r.source.clause_no))];
    return { ruleset: rs, rejected: [], unresolved };
  }
}

export function CircularView({ id }: { id: string }) {
  const router = useRouter();
  const rsParam = useSearchParams().get("ruleset");
  const doc = useApi<Document>(`/documents/${encodeURIComponent(id)}`);
  const job = useJob();
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [rsError, setRsError] = useState<ApiError | null>(null);
  const [clause, setClause] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null); // "approve" or a rule id being changed
  const [actError, setActError] = useState<ApiError | null>(null);

  // human decisions only (actor human:<role>); the server refuses anything else and locks on approval
  async function act<T>(key: string, fn: () => Promise<T>, apply: (x: T) => void) {
    setBusy(key);
    setActError(null);
    try {
      apply(await fn());
    } catch (e) {
      setActError(e instanceof ApiError ? e : new ApiError(0, key, String(e)));
    } finally {
      setBusy(null);
    }
  }

  const approve = () =>
    loaded &&
    act(
      "approve",
      () => post<RuleSet>(`/rulesets/${encodeURIComponent(loaded.ruleset.id)}/approve`, { actor: ACTOR }),
      (rs) => setLoaded((l) => (l ? { ...l, ruleset: rs } : l)),
    );

  const setStatus = (ruleId: string, status: Rule["status"]) =>
    loaded &&
    act(
      ruleId,
      () => patch<Rule>(`/rulesets/${encodeURIComponent(loaded.ruleset.id)}/rules/${encodeURIComponent(ruleId)}`, { actor: ACTOR, status }),
      (rule) =>
        setLoaded((l) => (l ? { ...l, ruleset: { ...l.ruleset, rules: l.ruleset.rules.map((r) => (r.rule_id === rule.rule_id ? rule : r)) } } : l)),
    );

  useEffect(() => {
    if (!rsParam) return;
    const ctrl = new AbortController();
    setRsError(null);
    loadRuleset(rsParam, ctrl.signal).then(setLoaded, (e: unknown) => {
      if (e instanceof ApiError) setRsError(e);
    });
    return () => ctrl.abort();
  }, [rsParam]);

  async function extract() {
    const rs = await job.run(`/documents/${encodeURIComponent(id)}/extract`);
    if (rs) {
      router.replace(`/circulars/${encodeURIComponent(id)}?ruleset=${encodeURIComponent(rs)}`, { scroll: false });
      doc.reload(); // extraction can mark ambiguous terms on the clauses
    }
  }

  const rules = loaded?.ruleset.rules ?? [];
  const shown = clause ? rules.filter((r) => r.source.clause_no === clause) : rules;
  const byStatus = (s: string) => rules.filter((r) => r.status === s).length;
  const clauses = doc.data?.clauses ?? [];
  const docMissing = doc.status === "error" && doc.error.status === 404;

  return (
    <div className="flex flex-col gap-5">
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-card border border-line bg-card p-5 animate-card-in">
        <div className="flex min-w-0 flex-col gap-1">
          <span className="text-[15px] font-extrabold">{doc.data?.title ?? id}</span>
          <span className="text-xs text-muted">
            <span className="ltr-code">{id}</span>
            {doc.data && (
              <>
                {" · "}
                {faNum(clauses.length)} بند · بارگذاری {faDateTime(doc.data.uploaded_at)} ·{" "}
                <span className="ltr-code" title={doc.data.sha256}>
                  sha256 {doc.data.sha256.slice(0, 10)}
                </span>
              </>
            )}
            {loaded && (
              <>
                {" · قاعده‌نامه "}
                <span className="ltr-code text-info-ink">{loaded.ruleset.id}</span> نسخه {faNum(loaded.ruleset.version)}
              </>
            )}
          </span>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={extract} disabled={job.running || !doc.data}>
            {job.running ? "مدل در حال استخراج قواعد…" : loaded ? "استخراج دوباره" : "استخراج قواعد با مدل"}
          </Button>
          <Button
            variant="secondary"
            onClick={approve}
            disabled={!loaded || loaded.ruleset.locked || busy !== null || !loaded.ruleset.rules.some((r) => r.status === "draft" || r.status === "approved")}
            title="همه قواعد پیش‌نویس تأیید و نسخه قفل می‌شود؛ قواعد مبهم و ردشده بیرون می‌مانند"
          >
            {loaded?.ruleset.locked ? "قفل‌شده" : busy === "approve" ? "در حال ثبت…" : "تأیید و قفل قاعده‌نامه — تصمیم شما"}
          </Button>
        </div>
      </section>
      <JobStatus job={job.job} running={job.running} />
      {actError && <ApiErrorBox error={actError} />}
      {job.error && <ApiErrorBox error={job.error} />}
      {rsError && <ApiErrorBox error={rsError} />}
      {loaded?.ruleset.locked && (
        <p className="rounded-xl bg-ok-soft px-4 py-3 text-sm text-ok-ink">
          قاعده‌نامه قفل و تأیید شده{loaded.ruleset.locked_by ? <> توسط <span className="ltr-code">{loaded.ruleset.locked_by}</span></> : null}
          {loaded.ruleset.locked_at ? ` · ${faDateTime(loaded.ruleset.locked_at)}` : ""}.{" "}
          <Link href={`/rehearsal?ruleset=${encodeURIComponent(loaded.ruleset.id)}`} className="font-bold underline">
            اجرای پیش‌آزمون با همین قاعده‌نامه ←
          </Link>
        </p>
      )}

      {loaded && (
        <div className="flex flex-wrap gap-2 text-xs">
          <Badge tone="ai">پیش‌نویس {faNum(byStatus("draft"))}</Badge>
          <Badge tone="ok">تأییدشده {faNum(byStatus("approved"))}</Badge>
          <Badge tone="warn">مبهم {faNum(byStatus("unresolved"))}</Badge>
          <Badge>ردشده {faNum(byStatus("rejected") + loaded.rejected.length)}</Badge>
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-2">
        <Section title="متن بندها" note={clause ? `فیلتر: §${faDigits(clause)}` : "برای فیلتر قواعد روی یک بند بزنید"}>
          {doc.status === "loading" ? (
            <Loading />
          ) : docMissing ? (
            <Empty>متن این بخشنامه در سرور نیست{loaded ? "؛ فقط قاعده‌نامه نمایش داده می‌شود." : "."}</Empty>
          ) : doc.status === "error" ? (
            <ApiErrorBox error={doc.error} onRetry={doc.reload} />
          ) : (
            <ol className="flex flex-col gap-2">
              {clauses.map((c) => {
                const on = clause === c.no;
                const ambiguous = c.ambiguous_terms.length > 0 || loaded?.unresolved.includes(c.no);
                const n = rules.filter((r) => r.source.clause_no === c.no).length;
                return (
                  <li key={c.no}>
                    <button
                      type="button"
                      aria-pressed={on}
                      onClick={() => setClause(on ? null : c.no)}
                      className={cn(
                        "flex w-full gap-3 rounded-xl border p-3 text-right text-[14px] leading-8 transition-colors",
                        on ? "border-info bg-info-soft" : ambiguous ? "border-warn/60 bg-warn-soft/40 hover:bg-warn-soft" : "border-line hover:bg-bg",
                      )}
                    >
                      <span className="shrink-0 font-black text-muted">§{faDigits(c.no)}</span>
                      <span className="flex-1">
                        <ClauseText text={c.text} terms={c.ambiguous_terms} />
                      </span>
                      {loaded && <span className="shrink-0 self-start text-xs text-muted">{faNum(n)} قاعده</span>}
                    </button>
                  </li>
                );
              })}
            </ol>
          )}
        </Section>

        <Section title="قواعد پیشنهادی" note={loaded ? `${faNum(shown.length)} قاعده` : undefined}>
          {!loaded && !rsParam ? (
            <Empty>هنوز قاعده‌ای استخراج نشده است.</Empty>
          ) : !loaded && !rsError ? (
            <Loading />
          ) : !loaded && rsError ? (
            <Empty>قاعده‌نامه بارگذاری نشد؛ علت در پیام بالای صفحه است.</Empty>
          ) : shown.length === 0 ? (
            <Empty>برای این بند قاعده‌ای نیست.</Empty>
          ) : (
            <div className="flex flex-col gap-3">
              {shown.map((r) => (
                <RuleCard
                  key={r.rule_id}
                  rule={r}
                  locked={loaded?.ruleset.locked ?? true}
                  busy={busy === r.rule_id}
                  onStatus={(st) => setStatus(r.rule_id, st)}
                />
              ))}
            </div>
          )}
        </Section>
      </div>

      {loaded && loaded.rejected.length > 0 && (
        <Section title="پیشنهادهای ردشده توسط کد" note="قاعده بدون بند مرجع یا با عدد ساختگی پذیرفته نمی‌شود">
          <ul className="flex flex-col gap-2 text-[13px]">
            {loaded.rejected.map((r, i) => (
              <li key={i} className="flex flex-wrap gap-2 rounded-xl bg-bg px-3 py-2">
                <span className="font-bold">§{faDigits(String(r.clause_no ?? "—"))}</span>
                {r.rule_id != null && <span className="ltr-code text-xs">{String(r.rule_id)}</span>}
                <span className="text-warn-ink">{REJECT_REASON[String(r.reason)] ?? String(r.reason)}</span>
                {r.detail ? <ApiText className="text-muted" text={String(r.detail)} /> : null}
              </li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  );
}
