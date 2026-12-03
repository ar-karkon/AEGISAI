/**
 * Props for a horizontally scrolling box (wide tables, code blocks): keyboard users can focus it and scroll with the
 * arrow keys, and screen readers announce it by its Persian name (axe: scrollable-region-focusable).
 */
export function scrollRegion(label: string) {
  return { role: "region", "aria-label": label, tabIndex: 0 } as const;
}
