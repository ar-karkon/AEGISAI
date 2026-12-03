/* eslint-disable @typescript-eslint/no-require-imports -- plain node script, playwright from the global install */
// Latin digits outside ids/code on every page (لو-۵): run against `make demo` + a started web app on :3000.
//   NODE_PATH=$(npm root -g) node scripts/ui-states/digits.cjs   → prints «OK» per page or the offending texts
//   REPORT=<rehearsal id> also checks a finished rehearsal report; the script replays demo/F2 first so alerts exist.
const { chromium } = require('playwright');
const pages = ['/', '/circulars', '/circulars/CIRC-1405-07?ruleset=RS-07-DEMO', process.env.REPORT ? '/rehearsal?report=' + process.env.REPORT : '/rehearsal', '/monitor', '/incidents', '/incidents/INC-0001', '/memory', '/memory?incident=INC-0001', '/lab', '/evaluation', '/traces', '/settings'];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1440, height: 1000 } });
  await p.goto((process.env.WEB_ORIGIN ?? 'http://localhost:3000') + '/monitor', { waitUntil: 'networkidle' });
  await p.locator('select').first().selectOption('demo/F2');
  await p.getByRole('button', { name: 'اجرای بازپخش' }).click();
  await p.waitForFunction(() => /تمام شد/.test(document.querySelector('main').innerText), null, { timeout: 120000 });
  for (const path of pages) {
    await p.goto((process.env.WEB_ORIGIN ?? 'http://localhost:3000') + path, { waitUntil: 'networkidle' }); await p.waitForTimeout(1200);
    const hits = await p.evaluate(() => {
      const out = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      const skip = (el) => el.closest('.ltr-code, code, pre, bdi[dir="ltr"], script, style, option, input, textarea, svg, [data-ltr]');
      for (let n; (n = w.nextNode());) {
        const t = n.textContent; if (!/[0-9]/.test(t)) continue;
        const el = n.parentElement; if (!el || skip(el)) continue;
        if (getComputedStyle(el).direction === 'ltr') continue;
        out.push(t.trim().slice(0, 90));
      }
      return [...new Set(out)];
    });
    console.log(path, hits.length ? JSON.stringify(hits) : 'OK');
  }
  await b.close();
})();
