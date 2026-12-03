import { Fragment } from "react";
import { faDateTime, faDigits } from "@/lib/format";

// Free text the API writes (tool summaries, signal notes, model output) mixes Persian with ids, ISO times, numbers and
// English. In an RTL paragraph the bidi algorithm reorders those runs («2026-11-14T…» shows as «14-11-2026…»).
// ApiText keeps the paragraph RTL, isolates each Latin run as LTR, shows ISO times in Tehran time and bare numbers with
// Persian digits. The text itself is never changed or translated: only how it is laid out.
const W = String.raw`[\w\-.:/=!<>()+*'"]`; // characters a Latin word may hold
const TOKEN = new RegExp(
  [
    // ISO 8601, or bench's «2026-12-03 21:52 UTC»; a bare date too
    String.raw`(?<iso>\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2}| UTC)?)?)`,
    // a Latin run: starts with a letter (or «(» / an id like ev_12); continues over spaces while the next word has a
    // letter or is an operator («!=», «x», «/»). A bare number ends it, so «F2: 0%» keeps Persian digits for the 0.
    String.raw`(?<latin>\(?[A-Za-z_]${W}*(?:[ \t]+(?:${W}*[A-Za-z_]${W}*|[=!<>+*/-]+))*)`,
    // a number, a percentage or a fraction «14/15» (one token, laid out LTR so it never reads «15/14»)
    String.raw`(?<num>\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)?%?)`,
  ].join("|"),
  "g",
);

const intFmt = new Intl.NumberFormat("fa-IR");
const decFmt = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 6 });

export type Piece = { kind: "text" | "latin" | "iso" | "num"; text: string };

/** Split API text into display pieces (exported for tests and reuse). */
export function splitApiText(s: string): Piece[] {
  const out: Piece[] = [];
  let last = 0;
  for (const m of s.matchAll(TOKEN)) {
    const i = m.index ?? 0;
    if (i > last) out.push({ kind: "text", text: s.slice(last, i) });
    const g = m.groups ?? {};
    if (g.iso) out.push({ kind: "iso", text: g.iso });
    else if (g.latin) out.push({ kind: "latin", text: g.latin });
    else out.push({ kind: "num", text: g.num ?? m[0] });
    last = i + m[0].length;
  }
  if (last < s.length) out.push({ kind: "text", text: s.slice(last) });
  return out;
}

export function faNumberText(n: string): string {
  if (n.includes("/")) return n.split("/").map(faNumberText).join("/");
  const pct = n.endsWith("%");
  const v = pct ? n.slice(0, -1) : n;
  const out = v.includes(".") ? decFmt.format(Number(v)) : intFmt.format(Number(v));
  return pct ? `${out}٪` : out;
}

/** An ISO time (or «YYYY-MM-DD HH:MM UTC») in Tehran time; a bare date with Persian digits. */
export function faIsoText(s: string): string {
  if (s.length === 10) return faDigits(s);
  const iso = s.replace(" UTC", "Z").replace(" ", "T");
  return Number.isNaN(new Date(iso).getTime()) ? faDigits(s) : faDateTime(iso);
}

export function ApiText({ text, className }: { text: string | null | undefined; className?: string }) {
  if (!text) return null;
  return (
    <span className={className}>
      {splitApiText(text).map((p, i) => (
        <Fragment key={i}>
          {p.kind === "text" ? (
            p.text
          ) : p.kind === "latin" ? (
            <bdi dir="ltr">{p.text}</bdi>
          ) : p.kind === "iso" ? (
            <bdi title={p.text}>{faIsoText(p.text)}</bdi>
          ) : (
            <bdi dir={p.text.includes("/") ? "ltr" : undefined}>{faNumberText(p.text)}</bdi>
          )}
        </Fragment>
      ))}
    </span>
  );
}
