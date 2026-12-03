/* eslint-disable @typescript-eslint/no-require-imports -- plain node script, playwright from the global install */
// The five demo screens for the deck and the video (لو-۶), at 2x, from a running AEGIS — normally the server.
//
//   make demo                                   # on the server, so the data is the demo start state
//   BASE=https://<domain> DEMO_USER=demo DEMO_PASS='…' \
//     NODE_PATH=$(npm root -g) node web/scripts/screens.cjs            # writes design/assets/screens/*.png
//
// It walks the demo path like a viewer would: circular and its locked ruleset → rehearsal on the buggy build →
// replay of demo/F2 → the incident of its alert (investigation started if none exists) → test memory.
// Nothing is typed into a page except the choices a presenter makes; every number comes from the running system.
// OUT=<dir> writes elsewhere (e.g. a scratch folder for a local trial). Exits non-zero if a step fails.
const { chromium } = require("playwright");
const path = require("path");

const BASE = (process.env.BASE ?? "http://localhost:3000").replace(/\/$/, "");
const OUT = process.env.OUT ?? path.resolve(__dirname, "../../design/assets/screens");
const RULESET = process.env.RULESET ?? "RS-07-DEMO";
const DATASET = process.env.DATASET ?? "demo/F2";
const auth = process.env.DEMO_USER ? { username: process.env.DEMO_USER, password: process.env.DEMO_PASS ?? "" } : undefined;

async function main() {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, httpCredentials: auth, locale: "fa-IR" });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const shot = async (name) => {
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(1500); // card and bar animations finish
    const file = path.join(OUT, `${name}.png`);
    await page.screenshot({ path: file, fullPage: true });
    console.log("wrote", file);
  };
  const api = async (p) => {
    const r = await page.request.get(`${BASE}/api/v1${p}`);
    if (!r.ok()) throw new Error(`GET ${p} → ${r.status()}`);
    return r.json();
  };

  // 1 circular and rules
  const rs = await api(`/rulesets/${RULESET}`);
  const doc = rs.rules?.[0]?.source?.document_id;
  if (!doc) throw new Error(`ruleset ${RULESET} has no source document`);
  await page.goto(`${BASE}/circulars/${encodeURIComponent(doc)}?ruleset=${encodeURIComponent(RULESET)}`);
  await page.getByRole("heading", { name: "قواعد پیشنهادی" }).waitFor();
  await shot("01-circular");

  // 2 rehearsal on the buggy build, all fault switches as the page defaults them
  await page.goto(`${BASE}/rehearsal`);
  await page.getByText("خطادار", { exact: true }).click();
  await page.getByRole("button", { name: "اجرای پیش‌آزمون" }).click();
  await page.waitForFunction(() => /متوقف|آماده عرضه/.test(document.querySelector("main")?.innerText ?? ""), null, { timeout: 300_000 });
  await shot("02-rehearsal");

  // 3 monitor: replay with the fault, wait for the alert
  await page.goto(`${BASE}/monitor`);
  await page.locator("select").first().selectOption(DATASET);
  await page.getByRole("button", { name: "اجرای بازپخش" }).click();
  await page.waitForFunction(() => /تمام شد/.test(document.querySelector("main")?.innerText ?? ""), null, { timeout: 300_000 });
  await shot("03-monitor");

  // 4 incident: the open alert's investigation (started here if the alert has none yet)
  const alerts = await api("/alerts");
  const alert = alerts.filter((a) => a.state !== "closed").sort((a, b) => (b.impact_irr ?? 0) - (a.impact_irr ?? 0))[0];
  if (!alert) throw new Error("no open alert after the replay");
  await page.goto(`${BASE}/incidents`);
  const start = page.getByRole("button", { name: "شروع تحقیق ایجنت" }).first();
  await start.waitFor({ timeout: 60_000 });
  await start.click();
  // the investigation is a job (model calls, up to the agent's time budget); the page opens the incident when it ends
  await page.waitForURL(/\/incidents\/[^/?]+/, { timeout: 360_000 }).catch(() => {});
  if (!/\/incidents\/[^/?]+/.test(page.url())) throw new Error("could not open the incident page");
  await page.waitForFunction(() => !/در حال بارگذاری|در حال تحقیق/.test(document.querySelector("main")?.innerText ?? ""), null, { timeout: 360_000 });
  const incidentId = decodeURIComponent(new URL(page.url()).pathname.split("/").pop());
  await shot("04-incident");

  // 5 memory: the test proposed from this incident (the page says what is missing if the cause is not confirmed yet)
  await page.goto(`${BASE}/memory?incident=${encodeURIComponent(incidentId)}`);
  await shot("05-memory");

  await browser.close();
  if (errors.length) {
    console.error("page errors:\n" + errors.join("\n"));
    process.exit(1);
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
