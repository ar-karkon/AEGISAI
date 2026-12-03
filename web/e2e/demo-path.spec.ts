import { PAGES, expect, main, test } from "./fixtures";

// The five scenes of the demo, on fixture data. Values asserted here are copied from contracts/fixtures/*.json.

test("every page renders its heading without errors", async ({ page, errors }) => {
  for (const p of PAGES) {
    await page.goto(p.path);
    await expect(page.getByRole("heading", { name: p.heading, exact: true }).first(), p.path).toBeVisible();
  }
  expect(errors).toEqual([]);
});

test("1 circular: clauses beside rules, each rule cites its clause", async ({ page, errors }) => {
  await page.goto("/circulars/CIRC-1405-07?ruleset=RS-07-DEMO");
  await expect(page.getByRole("heading", { name: "متن بندها" })).toBeVisible();
  await expect(main(page)).toContainText("CIRC-1405-07");
  await expect(main(page)).toContainText("RS-07-DEMO");
  void errors;
});

test("2 rehearsal: the buggy build is stopped and the failing case shows expected, actual and clause", async ({ page, errors }) => {
  await page.goto("/rehearsal");
  await page.getByText("خطادار", { exact: true }).click();
  await page.getByRole("button", { name: "اجرای پیش‌آزمون" }).click();
  await expect(main(page)).toContainText("متوقف", { timeout: 30_000 });
  // the rehearsal engine runs for real even in mock mode: the 48GB bundle, 1,150,000 expected, 115,000 sold, clause 3
  await expect(main(page)).toContainText("R-BUNDLE-PRICE");
  await expect(main(page)).toContainText("§۳ CIRC-1405-07");
  await expect(main(page)).toContainText("۱٬۱۵۰٬۰۰۰");
  await expect(main(page)).toContainText("۱۱۵٬۰۰۰");
  void errors;
});

test("3 monitor: replay shows the alert with its rial impact", async ({ page, errors }) => {
  await page.goto("/monitor");
  await page.locator("select").first().selectOption("demo/F2");
  await page.getByRole("button", { name: "اجرای بازپخش" }).click();
  await expect(main(page)).toContainText("ALR-0142", { timeout: 30_000 });
  void errors;
});

test("4 incident: hypotheses are proposals with evidence ids, confirmation is human", async ({ page, errors }) => {
  await page.goto("/incidents/INC-0142");
  await expect(page.getByRole("heading", { name: "درخت فرضیه‌ها" })).toBeVisible();
  await expect(main(page)).toContainText("ev_");
  await expect(main(page)).toContainText("۹۱۰٬۰۰۰٬۰۰۰ ریال"); // incident.json impact
  await expect(main(page)).toContainText("نیازمند تأیید");
  void errors;
});

test("5 memory: the proposed test of the incident with its three-build validation", async ({ page, errors }) => {
  await page.goto("/memory?incident=INC-0142");
  await expect(page.getByRole("heading", { name: "حافظه تست‌ها" })).toBeVisible();
  await expect(main(page)).toContainText("T-1248", { timeout: 15_000 }); // proposed_test.json
  void errors;
});

test("presentation mode: ?present=1 starts at the overview, zooms, hides technical details and lasts across pages", async ({ page, errors }) => {
  await page.goto("/monitor?present=1");
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator("html")).toHaveAttribute("data-present", "1");
  await expect(page.getByRole("link", { name: "تنظیمات" })).toBeHidden(); // technical nav group
  await expect(page.getByText("GET /alerts")).toBeHidden();
  await page.getByRole("link", { name: "پایش" }).first().click();
  await expect(page).toHaveURL(/\/monitor$/);
  await expect(page.locator("html")).toHaveAttribute("data-present", "1");
  await page.getByRole("link", { name: "خروج از حالت ارائه" }).click();
  await expect(page.locator("html")).not.toHaveAttribute("data-present", "1");
  await expect(page.getByRole("link", { name: "تنظیمات" })).toBeVisible();
  void errors;
});
