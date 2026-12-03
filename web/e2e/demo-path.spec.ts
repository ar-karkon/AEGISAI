import { IDS, expect, test } from "./fixtures";

// The demo path (docs/DEMO_SCRIPT order): home → circular and rules → rehearsal report → monitor → incident → memory.
// Runs on `make api-mock`, so it checks that every screen renders the contract's data and that the links between them
// work; actions that write (POST) need the real API and are out of scope here.

test("home: campaigns, last rehearsal and alerts, with links onward", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "پیشخوان" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "خط عرضه کمپین‌ها" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "آخرین پیش‌آزمون" })).toBeVisible();
  await expect(page.getByRole("region", { name: "جدول کمپین‌ها" })).toBeVisible();
  // no error box anywhere: every call the page makes is served by the mock
  await expect(page.locator("main [role=alert]")).toHaveCount(0);

  await page.locator(`main a[href="/rehearsal?report=${IDS.report}"]`).first().click();
  await expect(page).toHaveURL(new RegExp(`/rehearsal\\?report=${IDS.report}$`));
  await expect(page.getByRole("heading", { name: "گزارش آمادگی عرضه" })).toBeVisible();
});

test("circular: clauses and proposed rules of the ruleset", async ({ page }) => {
  await page.goto(`/circulars/${IDS.circular}?ruleset=${IDS.ruleset}`);
  await expect(page.getByRole("heading", { name: "متن بندها" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "قواعد پیشنهادی" })).toBeVisible();
  // approving is a human decision and the button says so
  await expect(page.getByRole("button", { name: /تأیید و قفل قاعده‌نامه/ })).toBeVisible();
  // the DSL of a rule is folded under its card; opening it shows the code as a keyboard-scrollable region
  await page.getByText("شرط قاعده (DSL)").first().click();
  await expect(page.getByRole("region", { name: "متن DSL قاعده" }).first()).toBeVisible();
});

test("rehearsal report: failures by rule, coverage, failed tests and release verdict", async ({ page }) => {
  await page.goto(`/rehearsal?report=${IDS.report}`);
  for (const name of ["شکست به تفکیک قاعده", "تست‌های شکست‌خورده", "گزارش آمادگی عرضه"]) {
    await expect(page.getByRole("heading", { name })).toBeVisible();
  }
  await expect(page.getByRole("region", { name: "جدول تست‌های شکست‌خورده" })).toBeVisible();
  await expect(page.getByRole("button", { name: "اجرای پیش‌آزمون" })).toBeEnabled();
});

test("monitor → incident: alert card, investigation and hypotheses with evidence", async ({ page }) => {
  await page.goto("/monitor");
  await expect(page.getByRole("heading", { name: "هشدارها", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "همه هشدارها" })).toBeVisible();
  await expect(page.getByRole("button", { name: "شروع تحقیق ایجنت" })).toBeVisible();
  await expect(page.getByRole("region", { name: "جدول همه هشدارها" })).toContainText(IDS.alert);

  await page.goto(`/incidents/${IDS.incident}`);
  await expect(page.getByRole("heading", { name: "درخت فرضیه‌ها" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "پرونده شواهد" })).toBeVisible();
  // the agent only proposes; confirming the cause is a person's decision
  await expect(page.getByRole("button", { name: /تأیید علت ۱/ })).toBeVisible();
  await expect(page.getByText("پیشنهاد — نیازمند تأیید").first()).toBeVisible();

  // an evidence chip jumps to its row in the evidence table
  const chip = page.locator('main a[href^="#ev_"]').first();
  const target = (await chip.getAttribute("href"))!;
  await chip.click();
  await expect(page).toHaveURL(new RegExp(`${target}$`));

  await page.getByRole("tab", { name: "ردپای ایجنت" }).click();
  await expect(page.getByRole("tab", { name: "ردپای ایجنت" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("heading", { name: /ردپای ایجنت/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "درخت فرضیه‌ها" })).toBeHidden();
});

test("memory: the test made from the incident", async ({ page }) => {
  await page.goto("/memory");
  await expect(page.getByRole("heading", { level: 1, name: "حافظه تست‌ها" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "تست از حادثه" })).toBeVisible();
  await page.getByLabel("شناسه پرونده").fill(IDS.incident);
  await page.getByRole("button", { name: "باز کردن" }).click();
  await expect(page.getByRole("region", { name: "شرط تست" }).first()).toBeVisible();
});

test("sidebar walks every section without a crash", async ({ page }) => {
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "منوی اصلی" });
  const hrefs = await nav.locator("a").evaluateAll((as) => [...new Set(as.map((a) => a.getAttribute("href")!))]);
  expect(hrefs.length).toBeGreaterThan(5);
  for (const href of hrefs) {
    await nav.locator(`a[href="${href}"]`).first().click();
    await expect(page).toHaveURL(new RegExp(`${href.replace(/[?]/g, "\\?")}$`));
    await expect(page.locator("main h1").first()).toBeVisible();
  }
});
