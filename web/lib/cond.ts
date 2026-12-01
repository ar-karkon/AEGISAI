/** Drop null/undefined keys recursively: a Cond serialises every operator, only the set ones matter. */
export function compact(v: unknown): unknown {
  if (Array.isArray(v)) return v.map(compact);
  if (v && typeof v === "object") {
    return Object.fromEntries(
      Object.entries(v as Record<string, unknown>)
        .filter(([, x]) => x != null)
        .map(([k, x]) => [k, compact(x)]),
    );
  }
  return v;
}
