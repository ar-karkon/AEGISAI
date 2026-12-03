"use client";

import Image from "next/image";
import Link from "next/link";
import { SEVERITY, type Alert } from "@/components/alerts/alert-card";
import { BenchCells } from "./_components/bench-cells";
import { LastRehearsal } from "./_components/last-rehearsal";
import { ApiErrorBox, Loading, stateValue } from "@/components/ui/api-status";
import { Badge } from "@/components/ui/badge";
import { PendingCard } from "@/components/ui/pending-card";
import { Empty, Section, Stat } from "@/components/ui/section";
import { useApi } from "@/hooks/use-api";
import type { Schema } from "@/lib/api";
import { FAULTS, WHERE_LABEL } from "@/lib/faults";
import { PENDING, faDateTime, faNum, rial, toman } from "@/lib/format";
import { cn } from "@/lib/utils";
import { scrollRegion } from "@/lib/a11y";

type Audit = Schema<"AuditEvent">;
type Job = Schema<"Job">;

export default function Page() {
  const alerts = useApi<Alert[]>("/alerts");
  const audit = useApi<Audit[]>("/audit?limit=200");
  const evaluation = useApi<Schema<"EvaluationReport">>("/evaluation");
  const jobs = useApi<Job[]>("/jobs?limit=20&type=rehearsal.run");

  const open = (alerts.data ?? []).filter((a) => a.state !== "closed");
  const impact = open.some((a) => a.impact_irr != null) ? open.reduce((s, a) => s + (a.impact_irr ?? 0), 0) : null;
  const cost = audit.data ? audit.data.reduce((s, e) => s + e.cost_irr, 0) : null;
  const lastRehearsal = jobs.data?.find((j) => j.state === "done" && j.result_ref)?.result_ref ?? null;
  const sorted = [...(alerts.data ?? [])].sort((a, b) => (b.impact_irr ?? 0) - (a.impact_irr ?? 0));
  const openStat = stateValue(alerts, () => faNum(open.length));
  const impactStat = stateValue(alerts, () => rial(impact));
  const costStat = stateValue(audit, () => toman(cost));

  return (
    <div className="flex flex-col gap-5">
      <section className="relative flex min-h-44 flex-col justify-center gap-4 overflow-hidden rounded-card bg-brand p-6 text-white animate-card-in">
        <div aria-hidden="true" className="absolute inset-y-0 left-0 hidden w-1/2 md:block">
          <Image src="/banner.jpg" alt="" fill priority sizes="50vw" className="object-cover object-center opacity-60 [mask-image:linear-gradient(to_left,transparent,black_40%)]" />
        </div>
        <div className="relative flex max-w-2xl flex-col gap-3">
          <h2 className="text-xl leading-9 font-extrabold sm:text-2xl">
            کمپین معیوب را پیش از عرضه متوقف کن؛ حادثه پس از عرضه را به تست دائمی تبدیل کن.
          </h2>
          <div className="flex flex-wrap gap-2">
            <Link href={lastRehearsal ? `/rehearsal?report=${encodeURIComponent(lastRehearsal)}` : "/rehearsal"} className="inline-flex min-h-11 items-center rounded-xl bg-ok px-4 text-sm font-bold text-brand">
              {lastRehearsal ? "آخرین پیش‌آزمون" : "اجرای پیش‌آزمون"}
            </Link>
            <Link href="/monitor" className="inline-flex min-h-11 items-center rounded-xl bg-white/15 px-4 text-sm font-bold text-white hover:bg-white/25">
              هشدارهای باز
            </Link>
          </div>
        </div>
      </section>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="هشدارهای باز" value={openStat.value} tone={openStat.ok ? (open.length ? "stop" : "ok") : undefined} source="GET /alerts" error={openStat.error?.userMessage} />
        <Stat label="مبلغ مغایرت برآوردی" value={impactStat.value} tone={impact ? "stop" : undefined} source="جمع اثر مالی هشدارهای باز" error={impactStat.error?.userMessage} />
        <Stat
          label="هزینه مدل (ثبت‌شده در ممیزی)"
          value={costStat.value}
          source={audit.data ? `${faNum(audit.data.length)} رویداد اخیر` : "GET /audit"}
          error={costStat.error?.userMessage}
        />
        <Stat label="تست‌های حافظه" value={PENDING} source="endpoint فهرست حافظه هنوز نیست" />
      </div>

      <PendingCard
        title="خط عرضه کمپین‌ها"
        reason="API هنوز فهرست کمپین‌ها و ایستگاه فعلی هر کمپین (بخشنامه، پیش‌آزمون، عرضه، پایش، تحقیق، یادگیری) را نمی‌دهد."
      />

      <div className="grid gap-5 xl:grid-cols-2">
        <PendingCard title="نرخ مغایرت مبلغ · ۳۰ روز" reason="سری زمانی شاخص‌ها هنوز endpoint ندارد؛ نمودار پس از آمدن آن رسم می‌شود." />
        <LastRehearsal rehearsalId={lastRehearsal} jobsState={jobs.status} />
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Section title="هشدارها به ترتیب اثر مالی" action={<Link href="/monitor" className="inline-flex min-h-11 items-center text-sm font-semibold text-info-ink hover:underline">همه هشدارها</Link>}>
          {alerts.status === "loading" ? (
            <Loading />
          ) : alerts.status === "error" ? (
            <ApiErrorBox error={alerts.error} onRetry={alerts.reload} />
          ) : sorted.length === 0 ? (
            <Empty>هشداری نیست.</Empty>
          ) : (
            <ul className="flex flex-col">
              {sorted.slice(0, 5).map((a) => (
                <li key={a.alert_id}>
                  <Link href="/incidents" className="flex min-h-14 items-center gap-3 border-b border-line py-2.5 last:border-0 hover:bg-bg">
                    <span className={cn("size-2.5 shrink-0 rounded-full", SEVERITY[a.severity].tone === "stop" ? "bg-stop" : SEVERITY[a.severity].tone === "warn" ? "bg-warn" : "bg-info")} />
                    <span className="flex min-w-0 flex-1 flex-col">
                      <span className="truncate text-[13.5px] font-semibold">{a.title}</span>
                      <span className="text-[11.5px] text-muted">
                        <span className="ltr-code">{a.alert_id}</span> · {faDateTime(a.detected_at)}
                      </span>
                    </span>
                    <span className={cn("text-[13px] font-extrabold", a.impact_irr ? "text-stop-ink" : "")}>{rial(a.impact_irr)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title="رویدادهای اخیر" action={<Link href="/traces" className="inline-flex min-h-11 items-center text-sm font-semibold text-info-ink hover:underline">ردپای کامل</Link>}>
          {audit.status === "loading" ? (
            <Loading />
          ) : audit.status === "error" ? (
            <ApiErrorBox error={audit.error} onRetry={audit.reload} />
          ) : audit.data.length === 0 ? (
            <Empty>رویدادی ثبت نشده است.</Empty>
          ) : (
            <ul className="flex flex-col">
              {audit.data.slice(0, 7).map((e) => (
                <li key={e.hash} className="flex items-center gap-3 border-b border-line py-2.5 text-[13px] last:border-0">
                  <ActorDot actor={e.actor} />
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="truncate">
                      <span className="ltr-code font-semibold">{e.action}</span> · <span className="ltr-code text-xs text-info-ink">{e.object_ref}</span>
                    </span>
                    <span className="ltr-code text-right text-[11px] text-muted-2">{e.actor}</span>
                  </span>
                  <span className="shrink-0 text-[11.5px] text-muted">{faDateTime(e.at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>

      <Section title="پوشش پنج خانواده خطا" action={<Link href="/evaluation" className="inline-flex min-h-11 items-center text-sm font-semibold text-info-ink hover:underline">بنچمارک</Link>}>
        <div className="relative overflow-x-auto" {...scrollRegion("جدول کمپین‌ها")}>
          <table className="w-full min-w-[640px] border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-line text-right text-xs text-muted">
                <th className="px-2 py-2.5 font-semibold">کد</th>
                <th className="px-2 py-2.5 font-semibold">خطا</th>
                <th className="px-2 py-2.5 font-semibold">الگوی واقعی</th>
                <th className="px-2 py-2.5 font-semibold">کجا باید کشف شود</th>
                <th className="px-2 py-2.5 font-semibold">کشف در بنچمارک</th>
                <th className="px-2 py-2.5 font-semibold">تأخیر کشف</th>
              </tr>
            </thead>
            <tbody>
              {FAULTS.map((f) => (
                <tr key={f.code} className="border-b border-line last:border-0">
                  <td className="ltr-code px-2 py-3 font-bold">{f.code}</td>
                  <td className="px-2 py-3">{f.name}</td>
                  <td className="px-2 py-3 text-muted">{f.real}</td>
                  <td className="px-2 py-3">
                    <Badge tone={f.where === "rehearsal" ? "ok" : "info"}>{WHERE_LABEL[f.where]}</Badge>
                  </td>
                  <BenchCells code={f.code} where={f.where} report={evaluation.data} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>
    </div>
  );
}

function ActorDot({ actor }: { actor: string }) {
  const kind = actor.split(":")[0];
  const cls = kind === "human" ? "bg-ok-soft text-ok-ink" : kind === "model" ? "bg-ai-soft text-ai-ink" : "bg-info-soft text-info-ink";
  const ch = kind === "human" ? "ا" : kind === "model" ? "م" : "س";
  return (
    <span aria-label={kind === "human" ? "انسان" : kind === "model" ? "مدل" : "سیستم"} className={cn("flex size-8 shrink-0 items-center justify-center rounded-full text-xs font-bold", cls)}>
      {ch}
    </span>
  );
}
