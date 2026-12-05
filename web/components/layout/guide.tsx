"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { STAGES, activeItem } from "@/lib/nav";

// The guide under the page title: which step of the path this page is, what to do on it, what you should see, and
// the next step. On the overview it lists the whole path. It can be closed (remembered in localStorage) and reopened.
const KEY = "aegis.guide.hidden";
const fa = (n: number) => new Intl.NumberFormat("fa-IR").format(n);

export function Guide() {
  const pathname = usePathname();
  const item = activeItem(pathname);
  const idx = STAGES.findIndex((s) => s.key === item.stage);
  const [hidden, setHidden] = useState(false);

  useEffect(() => setHidden(localStorage.getItem(KEY) === "1"), []);
  const toggle = (h: boolean) => {
    setHidden(h);
    if (h) localStorage.setItem(KEY, "1");
    else localStorage.removeItem(KEY);
  };

  // technical pages (lab, evaluation, traces, settings) are not part of the user's path
  if (item.key !== "overview" && idx < 0) return null;

  if (hidden) {
    return (
      <button type="button" onClick={() => toggle(false)} className="self-start text-[13px] font-semibold text-info-ink hover:underline">
        نمایش راهنمای قدم‌به‌قدم
      </button>
    );
  }

  if (idx < 0) {
    return (
      <section aria-label="راهنمای شروع" className="flex flex-col gap-4 rounded-card border border-line bg-card p-5 animate-card-in">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex flex-col gap-1">
            <h2 className="m-0 text-[17px] font-extrabold">از کجا شروع کنم؟</h2>
            <p className="m-0 text-[13.5px] leading-7 text-ink-2">
              فرض کنید کارشناس اپراتورید و می‌خواهید یک بسته یا کمپین تازه عرضه کنید. این پنج قدم را به ترتیب بروید؛ هر قدم یک صفحه است و
              بالای هر صفحه نوشته چه کاری بکنید.
            </p>
          </div>
          <CloseButton onClick={() => toggle(true)} />
        </div>
        <ol className="m-0 grid list-none gap-2.5 p-0 sm:grid-cols-2 xl:grid-cols-5">
          {STAGES.map((s, i) => (
            <li key={s.key}>
              <Link href={s.href} className="flex h-full flex-col gap-1.5 rounded-xl border border-line bg-bg p-3.5 transition-colors hover:border-brand">
                <span className="flex items-center gap-2 text-[14px] font-extrabold text-brand">
                  <StepNum n={i + 1} />
                  {s.label}
                </span>
                <span className="text-[12.5px] leading-6 text-ink-2">{s.what}</span>
              </Link>
            </li>
          ))}
        </ol>
        <Link href={STAGES[0].href} className="inline-flex min-h-11 items-center self-start rounded-xl bg-brand px-5 text-sm font-bold text-white hover:opacity-90">
          شروع از قدم ۱ ←
        </Link>
      </section>
    );
  }

  const s = STAGES[idx];
  const next = STAGES[(idx + 1) % STAGES.length];
  return (
    <section aria-label="راهنمای این قدم" className="flex flex-col gap-3 rounded-card border border-[#CFE3F7] bg-info-soft p-4 animate-card-in">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h2 className="m-0 flex items-center gap-2 text-[15px] font-extrabold text-brand">
          <StepNum n={idx + 1} />
          قدم {fa(idx + 1)} از {fa(STAGES.length)} · {s.what}
        </h2>
        <CloseButton onClick={() => toggle(true)} />
      </div>
      <dl className="m-0 grid gap-2 text-[13.5px] leading-7 md:grid-cols-2">
        <div>
          <dt className="font-bold text-ink">الان چه کنم؟</dt>
          <dd className="m-0 text-ink-2">{s.todo}</dd>
        </div>
        <div>
          <dt className="font-bold text-ink">چه می‌بینم؟</dt>
          <dd className="m-0 text-ink-2">{s.see}</dd>
        </div>
      </dl>
      <Link href={next.href} className="inline-flex min-h-10 items-center gap-1.5 self-end rounded-xl bg-brand px-4 text-[13.5px] font-bold text-white hover:opacity-90">
        قدم بعد: {s.next} ←
      </Link>
    </section>
  );
}

function StepNum({ n }: { n: number }) {
  return <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-ok text-xs font-bold text-brand">{fa(n)}</span>;
}

function CloseButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="min-h-9 rounded-lg px-2.5 text-[12.5px] font-semibold text-muted hover:bg-white/60">
      بستن راهنما
    </button>
  );
}
