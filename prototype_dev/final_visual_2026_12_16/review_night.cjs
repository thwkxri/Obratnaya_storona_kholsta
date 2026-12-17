const { chromium } = require('../test_runtime/node_modules/playwright-core');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const serveGame = require('../test_runtime/serve_game.cjs');

(async () => {
  const dev = path.resolve(__dirname, '..');
  const output = path.join(dev, 'visual_review', 'final_night_20261217');
  const source = fs.readFileSync(path.join(dev, 'story.dsl.txt'), 'utf8')
    .replace(/^startScene = s01$/m, 'startScene = s06B')
    .replace(/^transitionMs = 250$/m, 'transitionMs = 0');
  const server = await serveGame(source);
  const browser = await chromium.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: true,
  });
  const steps = [
    ['BG04', 'Дверь галереи уже закрыта.', false],
    ['BG04', 'Илья? Вы тоже из-за света?', true],
    ['BG04', 'Из-за шагов. Всё в порядке?', true],
    ['BG04', 'Да. Я взяла воду.', true],
    ['BG05', 'Вера идёт к лестнице', false],
    ['BG04', 'Спокойной ночи.', true],
  ];
  try {
    await Promise.all(Object.entries({ desktop:[1440,960], mobile:[390,844] }).map(async ([name,[width,height]]) => {
      const folder = path.join(output, name);
      fs.mkdirSync(folder, {recursive:true});
      const page = await browser.newPage({viewport:{width,height}});
      const errors = [];
      page.on('pageerror', err => errors.push(err.message));
      await page.addInitScript(() => { let time=Date.now();Date.now=()=>time+=350; });
      await page.goto(server.url);
      for (let n=0;n<steps.length;n++) {
        if(n) await page.locator('#dialog').press('Enter');
        await page.waitForFunction(([id,caption,actor]) => {
          if(!window.VN_ENGINE_READY)return false;
          const bg=document.querySelector('#bgLayer'),character=document.querySelector('#charLayer');
          return bg.src.endsWith('/'+id+'.png')&&bg.complete&&bg.naturalWidth>0&&
            document.querySelector('#textBox').textContent.startsWith(caption)&&
            actor!==character.classList.contains('hidden')&&(!actor||(character.complete&&character.naturalWidth>0));
        }, steps[n]);
        await page.locator('#dialog').evaluate(e=>e.blur());
        await page.locator('#novelWindow').screenshot({path:path.join(folder,n+'_'+steps[n][0]+'.png')});
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }));
    fs.writeFileSync(path.join(output,'report.json'),JSON.stringify({status:'passed',scene:'s06B',steps},null,2));
    console.log('s06B: closed gallery door, separate library latch, return to the same hall camera; 6 steps in 2 sizes');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(error=>{ console.error(error); process.exitCode=1; });
