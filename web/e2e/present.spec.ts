import { IDS, expect, test } from "./fixtures";

// لو-۱۱: ?present=1 zooms the page, hides technical details, starts from home and survives in-app navigation.
const zoom = (page: import("@playwright/test").Page) => page.evaluate(() => getComputedStyle(document.documentElement).zoom);

test("?present=1 on a deep link starts from home, zoomed, with technical details hidden", async ({ page }) => {
  await page.goto(`/incidents/${IDS.incident}?present=1`);
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator("html")).toHaveAttribute("data-present", "1");
  expect(await zoom(page)).toBe("1.25");
  await expect(page.getByRole("heading", { level: 1, name: "پیشخوان" })).toBeVisible();
  // technical: the search box and the endpoint under the stat cards
  await expect(page.getByPlaceholder(/جست‌وجوی کمپین/)).toBeHidden();
  await expect(page.getByText("GET /alerts")).toBeHidden();
  // never hidden: the synthetic-data label
  await expect(page.getByText("داده نمونه مصنوعی")).toBeVisible();

  // the mode stays on across links inside the app, without the parameter
  await page.getByRole("navigation", { name: "منوی اصلی" }).locator('a[href="/monitor"]').first().click();
  await expect(page).toHaveURL(/\/monitor$/);
  await expect(page.locator("html")).toHaveAttribute("data-present", "1");
  await expect(page.getByText("GET /alerts")).toBeHidden();

  // at 125% the 1440 px window is 1152 CSS px: still no horizontal scroll
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test("?present=0 turns it off and keeps the page", async ({ page }) => {
  await page.goto("/?present=1");
  await expect(page.locator("html")).toHaveAttribute("data-present", "1");
  await page.goto("/monitor?present=0");
  await expect(page).toHaveURL(/\/monitor$/);
  await expect(page.locator("html")).not.toHaveAttribute("data-present", "1");
  expect(await zoom(page)).toBe("1");
  await expect(page.getByText("GET /alerts")).toBeVisible();
});

test("without the parameter the app is unchanged", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "پیشخوان" })).toBeVisible();
  await expect(page.locator("html")).not.toHaveAttribute("data-present", "1");
  await expect(page.getByPlaceholder(/جست‌وجوی کمپین/)).toBeVisible();
});
