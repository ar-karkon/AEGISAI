import AxeBuilder from "@axe-core/playwright";
import { IDS, expect, test } from "./fixtures";

// لو-۹: WCAG 2.1 AA as axe-core checks it (contrast, names, roles, landmarks, focusable scroll regions), on every page
// with the mock's data, plus keyboard checks axe cannot make.
const PAGES = [
  "/",
  "/circulars",
  `/circulars/${IDS.circular}?ruleset=${IDS.ruleset}`,
  "/rehearsal",
  `/rehearsal?report=${IDS.report}`,
  "/lab",
  "/monitor",
  "/incidents",
  `/incidents/${IDS.incident}`,
  "/memory",
  "/traces",
  "/evaluation",
  "/settings",
];

for (const path of PAGES) {
  test(`axe: ${path}`, async ({ page }) => {
    await page.goto(path);
    await expect(page.locator("main h1").first()).toBeVisible();
    // let client data load: nothing is still in a loading state
    await expect(page.locator('main [role=status]:has-text("در حال بارگذاری")')).toHaveCount(0);
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    const summary = r.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(" ")).slice(0, 5).join(" ; ")}`);
    expect(summary).toEqual([]);
  });
}

test("keyboard: the first Tab reaches «پرش به محتوای اصلی», which moves focus to main", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("main h1").first()).toBeVisible();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "پرش به محتوای اصلی" });
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport();
  await page.keyboard.press("Enter");
  await expect(page.locator("main#main")).toBeFocused();
});

test("keyboard: every focusable control shows a visible focus ring", async ({ page }) => {
  await page.goto(`/incidents/${IDS.incident}`);
  await expect(page.getByRole("heading", { name: "درخت فرضیه‌ها" })).toBeVisible();
  const missing: string[] = [];
  for (let i = 0; i < 40; i++) {
    await page.keyboard.press("Tab");
    const info = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      // nextjs-portal is the dev-only Next.js overlay; it is not part of the app
      if (!el || el === document.body || el.tagName === "NEXTJS-PORTAL") return null;
      const s = getComputedStyle(el);
      const ring = (s.outlineStyle !== "none" && parseFloat(s.outlineWidth) >= 2) || s.boxShadow !== "none";
      return { ring, label: `${el.tagName.toLowerCase()} «${(el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 30)}»` };
    });
    if (info && !info.ring) missing.push(info.label);
  }
  expect(missing).toEqual([]);
});

test("names: icon-only controls and landmarks have Persian labels", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("navigation", { name: "منوی اصلی" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "fa");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  // every button and link has an accessible name, and none is an English-only aria-label
  const english = await page.locator("[aria-label]").evaluateAll((els) =>
    els.map((e) => e.getAttribute("aria-label")!).filter((l) => /^[\x20-\x7e]+$/.test(l) && /[a-z]/i.test(l)),
  );
  expect(english).toEqual([]);
});
