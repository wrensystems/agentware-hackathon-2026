// Verification walk for the public showcase. Run inside a Playwright session with a fresh context:
// loads the public URL at two sizes, visits every workspace, exercises the showcase controls and
// reports page errors, console errors and failed network requests.
async (page) => {
  const URL = 'https://cognitive-habitat.vercel.app';
  const SHOTS = 'C:/Users/louis/OneDrive/Desktop/Agentware/review-package/showcase/';
  const VIEWS = ['today', 'conversation', 'life', 'memory', 'world', 'connections', 'automations', 'activity', 'settings'];
  const browser = page.context().browser();
  const report = {};
  for (const [name, vp] of [['desktop', { width: 1440, height: 900 }], ['mobile', { width: 390, height: 844 }]]) {
    const ctx = await browser.newContext({ viewport: vp });
    const p = await ctx.newPage();
    const r = report[name] = { pageErrors: [], consoleErrors: [], failed: [], bad: [], views: {}, steps: {} };
    p.on('pageerror', (e) => r.pageErrors.push(String(e.message).slice(0, 200)));
    p.on('console', (m) => { if (m.type() === 'error') r.consoleErrors.push(m.text().slice(0, 200)); });
    p.on('requestfailed', (q) => r.failed.push(q.url()));
    p.on('response', (s) => { if (s.status() >= 400) r.bad.push(s.status() + ' ' + s.url()); });
    const shot = (n) => p.screenshot({ path: `${SHOTS}${n}-${name}.png` });
    const step = async (n, fn) => { try { r.steps[n] = await fn(); } catch (e) { r.steps[n] = 'FAILED: ' + String(e.message).slice(0, 160); } };
    await p.goto(URL + '/', { waitUntil: 'networkidle' });
    for (const v of VIEWS) {
      await p.goto(`${URL}/#/${v}`); await p.waitForTimeout(1100);
      r.views[v] = await p.evaluate(() => { const m = document.getElementById('main'); return { chars: m.innerText.length, skeletons: m.querySelectorAll('.skeleton').length, broken: /could not be shown|not part of this build/.test(m.innerText) }; });
      if (['today', 'life', 'world'].includes(v)) await shot(v);
    }
    await step('conversation', async () => {
      await p.goto(`${URL}/#/conversation`); await p.waitForTimeout(900);
      const n = await p.evaluate(() => {
        const items = [...document.querySelectorAll('.v-conversation button, .v-conversation a')].filter((b) => b.querySelector('b') && b.querySelector('span'));
        const pick = items.find((b) => !/Notices/.test(b.innerText)) || items[0]; if (pick) pick.click(); return items.length;
      });
      await p.waitForTimeout(900); await shot('conversation');
      return { threads: n, messages: await p.locator('.v-conversation .m').count() };
    });
    await step('memoryConnections', async () => {
      await p.goto(`${URL}/#/memory`); await p.waitForTimeout(900);
      await p.locator('.v-memory').getByRole('button', { name: /^Connections/ }).first().click();
      await p.waitForTimeout(1200); await shot('memory-connections');
      return { svgNodes: await p.locator('.v-memory svg circle').count() };
    });
    await step('about', async () => {
      await p.getByRole('button', { name: 'About this showcase' }).click(); await p.waitForTimeout(300);
      const ok = await p.locator('.sc-panel').innerText(); await shot('about');
      await p.keyboard.press('Escape'); return ok.length;
    });
    await step('replay', async () => {
      await p.getByRole('button', { name: 'Replay the recorded mission' }).click(); await p.waitForTimeout(6000);
      const mid = { bar: await p.locator('.sc-msg').innerText(), who: await p.locator('#cluster .who').innerText(), hash: await p.evaluate(() => location.hash) };
      await shot('replay');
      await p.waitForFunction(() => !window.__showcase.isReplaying(), null, { timeout: 110000 });
      await p.waitForTimeout(1200);
      return { mid, after: await p.locator('#cluster .who').innerText() };
    });
    await step('stopResume', async () => {
      await p.getByRole('button', { name: 'Stop everything' }).click(); await p.waitForTimeout(900);
      const banner = await p.locator('#killbanner').innerText(); await shot('stopped');
      await p.locator('#killbanner').getByRole('button', { name: 'Resume' }).click(); await p.waitForTimeout(900);
      return { banner: banner.slice(0, 260), after: await p.locator('#cluster').innerText() };
    });
    await step('approve', async () => {
      await p.goto(`${URL}/#/today`); await p.waitForTimeout(1000);
      const before = await p.evaluate(() => fetch('/api/approvals?state=pending').then((x) => x.json()).then((a) => a.length));
      if (!before) return 'no pending approval in this snapshot';
      await p.getByRole('button', { name: /Allow once/ }).first().click(); await p.waitForTimeout(900);
      const toasts = await p.locator('#toasts').innerText();
      const after = await p.evaluate(() => fetch('/api/approvals?state=pending').then((x) => x.json()).then((a) => a.length));
      return { before, after, toasts: toasts.slice(0, 300) };
    });
    await step('sendMessage', async () => {
      await p.goto(`${URL}/#/conversation`); await p.waitForTimeout(900);
      await p.evaluate(() => { const items = [...document.querySelectorAll('.v-conversation button, .v-conversation a')].filter((b) => b.querySelector('b') && b.querySelector('span')); const pick = items.find((b) => !/Notices/.test(b.innerText)); if (pick) pick.click(); });
      await p.waitForTimeout(700);
      const ta = p.locator('.v-conversation textarea').first(); await ta.fill('Is anyone there?'); await ta.press('Enter'); await p.waitForTimeout(1600);
      return (await p.locator('.v-conversation .m.habitat').last().innerText()).slice(0, 120);
    });
    await ctx.close();
  }
  return JSON.stringify(report, null, 1);
}
