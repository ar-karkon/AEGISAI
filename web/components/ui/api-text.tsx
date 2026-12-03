import { Fragment } from "react";
import { faDateTime } from "@/lib/format";

// Free text the API writes (tool summaries, signal notes, model output) mixes Persian with ids, ISO times, numbers and
// English. In an RTL paragraph the bidi algorithm reorders those runs («2026-11-14T…» shows as «14-11-2026…»).
// ApiText keeps the paragraph RTL, isolates each Latin run as LTR, shows ISO times in Tehran time and bare numbers with
// Persian digits. The text itself is never changed or translated: only how it is laid out.
const TOKEN = new RegExp(
  [
    String.raw`(?<iso>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)`,
    // a Latin run: starts with a letter (or an id like ev_12), may continue over spaces while words stay Latin
    String.raw`(?<latin>\(?[A-Za-z_][\w\-.:/=!<>()+*'"]*(?:[ \t]+[\w\-.:/=!<>()+*'"]+)*)`,
    String.raw`(?<num>\d+(?:\.\d+)?)`,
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
  return n.includes(".") ? decFmt.format(Number(n)) : intFmt.format(Number(n));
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
            <bdi title={p.text}>{faDateTime(p.text)}</bdi>
          ) : (
            <bdi>{faNumberText(p.text)}</bdi>
          )}
        </Fragment>
      ))}
    </span>
  );
}
