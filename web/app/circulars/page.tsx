"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiErrorBox } from "@/components/ui/api-status";
import { Button } from "@/components/ui/button";
import { Section } from "@/components/ui/section";
import { ApiError, post, type Schema } from "@/lib/api";

type Document = Schema<"Document">;

const ID_RE = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;

/** Upload a Persian circular as text (POST /documents); it is split into clauses on the server. */
export default function Page() {
  const router = useRouter();
  const [id, setId] = useState("");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [openId, setOpenId] = useState("");
  const idOk = ID_RE.test(id);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const doc = await post<Document>("/documents", { id, title, text });
      router.push(`/circulars/${encodeURIComponent(doc.id)}`);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "/documents", String(err)));
      setBusy(false);
    }
  }

  async function readFile(f: File | undefined) {
    if (!f) return;
    setText(await f.text());
    if (!title) setTitle(f.name.replace(/\.[^.]+$/, ""));
  }

  return (
    <div className="grid gap-5 xl:grid-cols-[1fr_340px]">
      <Section title="بارگذاری بخشنامه">
        <p className="-mt-2 text-xs leading-5 text-muted">
          متن بخشنامه «داده» است، نه دستور. مدل از هر بند قاعده پیشنهاد می‌دهد؛ قاعده بدون بند مرجع رد می‌شود و هیچ قاعده‌ای بدون تأیید انسان اجرا نمی‌شود.
        </p>
        <form onSubmit={submit} className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="flex flex-col gap-1.5 text-xs font-semibold text-muted">
              شناسه بخشنامه
              <input
                required
                value={id}
                onChange={(e) => setId(e.target.value)}
                dir="ltr"
                placeholder="CIRC-1405-07"
                aria-invalid={id !== "" && !idOk}
                className="ltr-code min-h-11 rounded-xl border border-line bg-card px-3 text-sm text-ink aria-invalid:border-warn"
              />
            </label>
            <label className="flex flex-col gap-1.5 text-xs font-semibold text-muted">
              عنوان
              <input required value={title} onChange={(e) => setTitle(e.target.value)} className="min-h-11 rounded-xl border border-line bg-card px-3 text-sm text-ink" />
            </label>
          </div>
          <label className="flex flex-col gap-1.5 text-xs font-semibold text-muted">
            متن بخشنامه (بندها شماره‌دار)
            <textarea
              required
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={12}
              className="rounded-xl border border-line bg-card p-3 text-sm leading-7 text-ink"
            />
          </label>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="inline-flex min-h-11 cursor-pointer items-center rounded-xl border border-dashed border-line px-4 text-sm font-semibold text-ink-2 hover:bg-bg">
              یا انتخاب فایل متنی (.txt)
              <input type="file" accept=".txt,text/plain" className="sr-only" onChange={(e) => readFile(e.target.files?.[0])} />
            </label>
            <Button type="submit" disabled={busy || !idOk || !title || !text}>
              {busy ? "در حال بارگذاری…" : "بارگذاری و تفکیک بندها"}
            </Button>
          </div>
          {error && <ApiErrorBox error={error} />}
        </form>
      </Section>

      <Section title="باز کردن بخشنامه یا قاعده‌نامه">
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (openId.trim()) router.push(`/circulars/${encodeURIComponent(openId.trim())}`);
          }}
        >
          <label className="flex flex-col gap-1.5 text-xs font-semibold text-muted">
            شناسه بخشنامه
            <input
              value={openId}
              onChange={(e) => setOpenId(e.target.value)}
              dir="ltr"
              placeholder="CIRC-1405-07"
              className="ltr-code min-h-11 rounded-xl border border-line bg-card px-3 text-sm text-ink"
            />
          </label>
          <Button type="submit" variant="secondary" disabled={!openId.trim()}>
            باز کردن
          </Button>
        </form>
        <Link
          href="/circulars/CIRC-1405-07?ruleset=RS-07-DEMO"
          className="inline-flex min-h-11 items-center text-sm font-semibold text-info-ink hover:underline"
        >
          قاعده‌نامه دمو <span className="ltr-code mx-1">RS-07-DEMO</span> ←
        </Link>
      </Section>
    </div>
  );
}
