"use client";

import { useState } from "react";
import { ApiErrorBox } from "@/components/ui/api-status";
import { Badge, ProposalBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, Section } from "@/components/ui/section";
import { ApiError, post, type Schema } from "@/lib/api";
import { bpPercent, faNum, rial } from "@/lib/format";

type Offer = Schema<"SocietyOffer">;
type Voices = Schema<"SocietyVoices">;

const DECISION: Record<string, { label: string; tone: "ok" | "warn" | "stop" }> = {
  buy: { label: "می‌خرم", tone: "ok" },
  maybe: { label: "شاید", tone: "warn" },
  no: { label: "نمی‌خرم", tone: "stop" },
};

/** A few agents speak, written by the language model on the Arvan gateway. Text only: never counted in a number. */
export function Voices({ offer, n }: { offer: Offer; n: number }) {
  const [v, setV] = useState<Voices | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const ask = async () => {
    setBusy(true);
    setError(null);
    try {
      setV(await post<Voices>("/society/voices", { offer, n_agents: n, seed: 42, n_voices: 8 }));
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "/society/voices", String(e)));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Section
      title="صدای ایجنت‌ها"
      note="۸ ایجنت از کم‌احتمال تا پراحتمال؛ متن را مدل زبانی می‌نویسد"
      action={<Button variant="secondary" disabled={busy} onClick={() => void ask()}>{busy ? "در حال پرسیدن از ایجنت‌ها…" : v ? "پرسیدن دوباره" : "پرسیدن از ایجنت‌ها"}</Button>}
    >
      {error && <ApiErrorBox error={error} onRetry={() => void ask()} />}
      {!v && !error && <Empty>برای هر ایجنت، مشخصاتش و بسته تازه به مدل زبانی داده می‌شود تا واکنش طبیعی او را بنویسد. هیچ عددی از این متن ساخته نمی‌شود.</Empty>}
      {v && (
        <>
          <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
            <ProposalBadge />
            <span>هم‌جهتی با مدل انتخاب: <b className="text-ink-2">{bpPercent(v.agreement_bp, 0)}</b></span>
            <span data-tech>مدل <span className="ltr-code">{v.model}</span> · {faNum(v.tokens_in + v.tokens_out)} توکن · هزینه {rial(v.cost_irr)}</span>
          </div>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            {v.voices.map((x) => {
              const d = DECISION[x.decision];
              return (
                <article key={x.agent_id} className="flex flex-col gap-2 rounded-xl border border-line bg-bg p-3.5 animate-card-in">
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone={d.tone}>{d.label}</Badge>
                    <span className="text-[11px] text-muted">مدل انتخاب: {bpPercent(x.model_p_offer_bp, 0)}{x.agrees ? "" : " · ناهم‌جهت"}</span>
                  </div>
                  <p className="text-[12.5px] leading-6 text-ink">«{x.reason_fa}»</p>
                  {x.question_fa && <p className="text-[12px] leading-6 text-info-ink">؟ {x.question_fa}</p>}
                  <p className="mt-auto text-[11px] leading-5 text-muted">{x.persona_fa}</p>
                </article>
              );
            })}
          </div>
        </>
      )}
    </Section>
  );
}
