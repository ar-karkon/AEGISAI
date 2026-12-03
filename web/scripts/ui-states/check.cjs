/* eslint-disable @typescript-eslint/no-require-imports -- plain node script, playwright from the global install */
// Every page against a fake API that answers 501 / empty / slowly / not at all (لو-۲). Prints each page's text.
//   python3 scripts/ui-states/fake_api.py            (MODE=501|empty|slow, port 8001; stop it for MODE=down)
//   API_ORIGIN=http://localhost:8001 npx next dev -p 3001
//   NODE_PATH=$(npm root -g) node scripts/ui-states/check.cjs <mode> [wait_ms]
// Look for: no blank page, no «۰» or sample number where the API gave nothing, a Persian message for each failure.
const { chromium } = require("playwright");
const mode = process.argv[2] ?? "501";
const wait = Number(process.argv[3] ?? 3000);
const base = process.env.WEB_ORIGIN ?? "http://localhost:3001";
const pages = ["/", "/circulars", "/circulars/CIRC-1?ruleset=RS-1", "/rehearsal", "/rehearsal?report=RH-1", "/monitor", "/incidents",
  "/incidents/INC-1", "/memory", "/memory?incident=INC-1", "/lab", "/evaluation", "/traces", "/settings"];
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  p.on("pageerror", (e) => errors.push(`${p.url()} :: ${e.message}`));
  for (const path of pages) {
    await p.goto(base + path, { waitUntil: "domcontentloaded" });
    await p.waitForTimeout(wait);
    const text = (await p.innerText("main").catch(() => "<<no main>>")).replace(/\n+/g, " | ");
    console.log(`=== [${mode}] ${path}\n${text.slice(0, 900)}\n`);
  }
  console.log(errors.length ? `PAGE ERRORS:\n${errors.join("\n")}` : "no page errors");
  await b.close();
  process.exit(errors.length ? 1 : 0);
})();
