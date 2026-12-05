"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { ApiErrorBox, Loading } from "@/components/ui/api-status";
import { Badge, ProposalBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, Section } from "@/components/ui/section";
import { JobStatus } from "@/components/ui/job-status";
import { useApi } from "@/hooks/use-api";
import { useJob } from "@/hooks/use-job";
import { ApiError, post, type Schema } from "@/lib/api";
import { CodeBlock } from "./cond";
import { Validation, isValid } from "./validation";

type ProposedTest = Schema<"ProposedTest">;
type TestCase = Schema<"TestCase">;
type Incident = Schema<"Incident">;

const KIND: Record<TestCase["kind"], string> = { positive: "مثبت", negative: "منفی", boundary: "مرزی", regression: "رگرسیون" };
const STATUS: Record<TestCase["status"], { label: string; tone: "ok" | "ai" | "warn" }> = {
  draft: { label: "پیش‌نویس", tone: "ai" },
  active: { label: "فعال در حافظه", tone: "ok" },
  needs_review: { label: "نیازمند بازبینی", tone: "warn" },
};

/**
 * Incident → regression test (design/screens/Memory.dc.html).
 * There is no GET for the whole test memory yet; the page works on one incident: `/memory?incident=INC-…`.
 */
export function MemoryView() {
  const incidentId = useSearchParams().get("incident");
  return incidentId ? <IncidentTest incidentId={incidentId} /> : <PickIncident />;
}

function PickIncident() {
  const router = useRouter();
  const [v, setV] = useState("");
  return (
    <Section title="تست از حادثه">
      <p className="text-sm leading-7 text-muted">
        تست جدید از یک حادثه با علت تأییدشده ساخته می‌شود. از صفحه پرونده «ساخت تست از این حادثه» را بزنید یا شناسه پرونده را وارد کنید.
      </p>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (v.trim()) router.push(`/memory?incident=${encodeURIComponent(v.trim())}`);
        }}
      >
        <label className="flex flex-col gap-1.5 text-xs font-semibold text-muted">
          شناسه پرونده
          <input
            value={v}
            onChange={(e) => setV(e.target.value)}
            placeholder="INC-0001"
            dir="ltr"
            className="ltr-code min-h-11 rounded-xl border border-line bg-card px-3 text-sm text-ink"
          />
        </label>
        <Button type="submit" disabled={!v.trim()}>
          باز کردن
        </Button>
      </form>
      <Empty>تست‌ها از پرونده‌ها ساخته می‌شوند: در صفحه یک پرونده با علت تأییدشده «ساخت تست از این حادثه» را بزنید.</Empty>
    </Section>
  );
}

function IncidentTest({ incidentId }: { incidentId: string }) {
  const enc = encodeURIComponent(incidentId);
  const incident = useApi<Incident>(`/incidents/${enc}`);
  const proposed = useApi<ProposedTest>(`/incidents/${enc}/proposed-test`);
  const job = useJob();
  const [approved, setApproved] = useState<TestCase | null>(null);
  const [approving, setApproving] = useState(false);
  const [approveErr, setApproveErr] = useState<ApiError | null>(null);

  const confirmed = incident.data?.confirmed_rank != null;
  const noTest = proposed.status === "error" && proposed.error.status === 404;

  async function propose() {
    const id = await job.run(`/incidents/${enc}/propose-test`);
    if (id) proposed.reload();
  }

  async function approve(testId: string) {
    setApproving(true);
    setApproveErr(null);
    try {
      setApproved(await post<TestCase>(`/tests/${encodeURIComponent(testId)}/approve`, { by: "sales_expert" }));
    } catch (e) {
      setApproveErr(e instanceof ApiError ? e : new ApiError(0, "/approve", String(e)));
    } finally {
      setApproving(false);
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <section className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-line bg-card p-5">
        <span className="text-sm">
          از پرونده{" "}
          <Link href={`/incidents/${enc}`} className="ltr-code font-bold text-info-ink hover:underline">
            {incidentId}
          </Link>
          {incident.data && (
            <>
              {" · "}
              {confirmed ? <Badge tone="ok">علت تأییدشده</Badge> : <Badge tone="warn">علت هنوز تأیید نشده</Badge>}
            </>
          )}
        </span>
        <Button onClick={propose} disabled={job.running || !confirmed} title={!confirmed ? "اول علت را در پرونده تأیید کنید" : undefined}>
          {job.running ? "در حال ساخت و اعتبارسنجی…" : proposed.data ? "ساخت دوباره تست" : "ساخت تست از حادثه"}
        </Button>
        <JobStatus job={job.job} running={job.running} />
      </section>
      {job.error && <ApiErrorBox error={job.error} />}
      {incident.status === "error" && <ApiErrorBox error={incident.error} onRetry={incident.reload} />}

      {proposed.status === "loading" ? (
        <Loading />
      ) : noTest ? (
        <Empty>{confirmed ? "هنوز تستی برای این حادثه ساخته نشده است." : "برای ساخت تست، اول علت را در صفحه پرونده تأیید کنید."}</Empty>
      ) : proposed.status === "error" ? (
        <ApiErrorBox error={proposed.error} onRetry={proposed.reload} />
      ) : (
        <TestDetail
          p={proposed.data}
          approved={approved}
          approving={approving}
          approveErr={approveErr}
          onApprove={() => approve(proposed.data.test.test_id)}
        />
      )}
    </div>
  );
}

function TestDetail({
  p,
  approved,
  approving,
  approveErr,
  onApprove,
}: {
  p: ProposedTest;
  approved: TestCase | null;
  approving: boolean;
  approveErr: ApiError | null;
  onApprove: () => void;
}) {
  const t = approved ?? p.test;
  const valid = isValid(p.validation);
  const st = STATUS[t.status];
  const isActive = t.status === "active";

  return (
    <div className="grid gap-5 xl:grid-cols-[1fr_360px]">
      <Section title={t.title} action={<ProposalBadge />}>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="ltr-code font-bold text-info-ink">{t.test_id}</span>
          <Badge tone={st.tone}>{st.label}</Badge>
          <Badge>{KIND[t.kind]}</Badge>
          <span className="text-muted">
            منشأ: {t.origin === "incident" ? "حادثه" : "قاعده"} <span className="ltr-code">{t.origin_ref}</span>
          </span>
        </div>
        <p className="m-0 text-[13.5px] leading-7 text-ink-2">
          این تست همان وضعیتی را که حادثه را ساخت دوباره می‌سازد و بررسی می‌کند سامانه درست رفتار کند. عنوان بالا قاعده‌ای است که تست
          نگه می‌دارد؛ اعتبارسنجی کنار صفحه نشان می‌دهد که تست واقعاً همان خطا را می‌گیرد و روی سامانه سالم هشدار اشتباه نمی‌دهد.
        </p>
        <details className="group rounded-xl border border-line bg-bg p-3">
          <summary className="cursor-pointer text-[13px] font-semibold text-info-ink">جزئیات فنی تست (شرایط، رخداد، انتظار)</summary>
          {Object.keys(t.scope).length > 0 && <p className="ltr-code mt-2 mb-0 text-xs text-muted">{JSON.stringify(t.scope)}</p>}
        <div className="mt-3 grid gap-3 lg:grid-cols-3">
          <Part label="Given · شرایط">
            <CodeBlock value={t.given} />
          </Part>
          <Part label="When · رخداد">
            <CodeBlock value={t.when} />
          </Part>
          <Part label="Expect · انتظار">
            <CodeBlock value={t.expect} />
          </Part>
        </div>
        </details>
      </Section>

      <aside className="flex flex-col gap-5">
        <Section title="اعتبارسنجی سه‌نسخه‌ای">
          <Validation v={p.validation} />
        </Section>
        <section className="flex flex-col gap-3 rounded-card border border-line bg-card p-5">
          {isActive ? (
            <div className="flex flex-col gap-1 rounded-xl bg-ok-soft p-3 text-[13px] text-ok-ink">
              <span className="font-bold">وارد حافظه شد. از این پس هر پیش‌آزمون این تست را اجرا می‌کند.</span>
              {t.approved_by && (
                <span>
                  تأییدکننده: <span className="ltr-code">{t.approved_by}</span>
                </span>
              )}
            </div>
          ) : (
            <>
              <span className="text-[13px] leading-6 text-ink-2">
                {valid
                  ? "تست روی نسخه خطادار شکست و روی نسخه‌های اصلاح‌شده و عادی عبور کرد. تأیید ورود به حافظه با شماست."
                  : "اعتبارسنجی کامل نیست؛ تست معتبر نیست و قابل تأیید نیست."}
              </span>
              <Button onClick={onApprove} disabled={!valid || approving}>
                {approving ? "در حال ثبت…" : "تأیید و ورود به حافظه — تصمیم شما"}
              </Button>
            </>
          )}
          {approveErr && <ApiErrorBox error={approveErr} />}
          {isActive && (
            <Link href="/rehearsal" className="inline-flex min-h-11 items-center text-sm font-bold text-info-ink hover:underline">
              پیش‌آزمون کمپین بعدی ←
            </Link>
          )}
        </section>
      </aside>
    </div>
  );
}

function Part({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <span className="text-xs font-semibold text-muted">{label}</span>
      {children}
    </div>
  );
}
