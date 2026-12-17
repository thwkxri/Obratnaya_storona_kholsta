// Real standalone launch: no local HTTP server or substituted story script.
const { chromium } = require('../test_runtime/node_modules/playwright-core');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');

(async () => {
  const root = path.resolve(__dirname, '../..');
  const targets = ['game/index.html', 'Obratnaya_storona_kholsta_prototype_v1/Obratnaya_storona_kholsta/index.html'];
  const browser = await chromium.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: true,
  });
  const results = [];
  try {
    for (const target of targets) {
      const context = await browser.newContext({ viewport: { width: 390, height: 844 }, offline: true });
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      page.on('requestfailed', req => {
        if (req.url().startsWith('file:') && /\/(?:assets|engine|lib)\//.test(req.url())) errors.push(req.url());
      });
      await page.goto(pathToFileURL(path.join(root, target)).href);
      await page.waitForFunction(() => {
        const bg = document.querySelector('#bgLayer');
        return window.VN_ENGINE_READY && bg.complete && bg.naturalWidth > 0 &&
          document.querySelector('#textBox').textContent.trim().length > 0;
      });
      const first = await page.locator('#textBox').textContent();
      await page.waitForTimeout(500);
      await page.locator('#dialog').press('Enter');
      await page.waitForFunction(first => document.querySelector('#textBox').textContent !== first, first);
      const info = await page.evaluate(() => ({
        caption: document.querySelector('#textBox').textContent,
        background: document.querySelector('#bgLayer').src.split('/').pop(),
        viewport: [innerWidth, innerHeight],
        assets: Object.keys(window.STORY.assets.backgrounds).length,
      }));
      assert.deepEqual(errors, []);
      results.push({ target, ...info });
      await context.close();
    }
    fs.writeFileSync(path.join(__dirname, 'offline_launch.json'), JSON.stringify({ status: 'passed', results }, null, 2));
    console.log('Main game and unpacked release ran from file URLs offline');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
