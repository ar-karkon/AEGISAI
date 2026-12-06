import { test as base, expect, type Page } from "@playwright/test";

/** Every test fails if a page throws or logs a console error: the demo must run clean. */
export const test = base.extend<{ errors: string[] }>({
  errors: async ({ page }, provide) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(`console: ${m.text()}`);
    });
    await provide(errors);
    expect(errors, "no page errors").toEqual([]);
  },
});

export { expect };

export const main = (page: Page) => page.locator("main");

/** The demo path in the order the video shows it (docs/VIDEO_SCRIPT.md), plus the technical pages. */
export const PAGES: { path: string; heading: string }[] = [
  { path: "/", heading: "پیشخوان" },
  { path: "/circulars", heading: "بخشنامه و قواعد" },
  { path: "/circulars/CIRC-1405-07?ruleset=RS-07-v3", heading: "قواعد پیشنهادی" },
  { path: "/rehearsal", heading: "پیش‌آزمون" },
  { path: "/monitor", heading: "هشدارها" },
  { path: "/incidents", heading: "پرونده‌ها" },
  { path: "/incidents/INC-0142", heading: "درخت فرضیه‌ها" },
  { path: "/memory", heading: "حافظه تست‌ها" },
  { path: "/society", heading: "جامعه مصنوعی" },
  { path: "/lab", heading: "داده و تزریق خطا" },
  { path: "/evaluation", heading: "ارزیابی و بنچمارک" },
  { path: "/traces", heading: "ردپا و لاگ‌ها" },
  { path: "/settings", heading: "تنظیمات" },
];
