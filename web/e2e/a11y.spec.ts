import AxeBuilder from "@axe-core/playwright";

import { PAGES, expect, test } from "./fixtures";

// لو-۹: WCAG 2.1 A/AA rules of axe-core on every page, plus keyboard reachability of the main navigation.

for (const p of PAGES) {
  test(`axe: ${p.path}`, async ({ page, errors }) => {
    await page.goto(p.path);
    await expect(page.getByRole("heading", { name: p.heading, exact: true }).first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(1200); // let entrance animations (card-in, dots) finish: half-faded text is not what users read
    // @axe-core/playwright types follow a newer playwright-core Page than the pinned 1.63 (same runtime API)
    const r = await new AxeBuilder({ page: page as unknown as ConstructorParameters<typeof AxeBuilder>[0]["page"] }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    const found = r.violations.map((v) => `${v.id} (${v.impact}) ×${v.nodes.length}: ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`);
    expect(found, p.path).toEqual([]);
    void errors;
  });
}

test("keyboard: Tab reaches every sidebar link with a visible focus ring", async ({ page, errors }) => {
  await page.goto("/");
  const seen = new Set<string>();
  for (let i = 0; i < 40 && seen.size < 10; i++) {
    await page.keyboard.press("Tab");
    const info = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      if (!el || el.tagName !== "A" || !el.closest("nav, aside")) return null;
      const s = getComputedStyle(el);
      return { href: el.getAttribute("href"), ring: s.outlineStyle !== "none" || s.boxShadow !== "none" };
    });
    if (info) {
      expect(info.ring, `focus ring on ${info.href}`).toBe(true);
      seen.add(info.href ?? "");
    }
  }
  expect(seen.size).toBeGreaterThanOrEqual(10);
  void errors;
});
