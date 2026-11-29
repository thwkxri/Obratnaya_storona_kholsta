const {chromium}=require('./test_runtime/node_modules/playwright-core');
const serveGame=require('./test_runtime/serve_game.cjs');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');

(async()=>{
  const source=fs.readFileSync(path.join(__dirname,'story.dsl.txt'),'utf8')
    .replace(/^startScene = s01$/m,'startScene = s15');
  const server=await serveGame(source);
  const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
  try{
    const page=await browser.newPage({viewport:{width:390,height:844}});
    const ready=()=>page.waitForFunction(()=>{
      const background=document.getElementById('bgLayer'),character=document.getElementById('charLayer');
      return window.VN_ENGINE_READY&&document.getElementById('textBox').textContent.length>0&&
        background.src.endsWith('/BG81.png')&&background.complete&&
        character.src.endsWith('/i04_normal_waist_day_dining_wl.png')&&character.complete&&
        !character.classList.contains('hidden');
    });
    const snapshot=()=>page.evaluate(()=>({
      text:document.getElementById('textBox').textContent,
      background:document.getElementById('bgLayer').src,
      character:document.getElementById('charLayer').src,
      bounds:document.getElementById('charLayer').getBoundingClientRect().toJSON(),
    }));
    await page.goto(server.url.replace('?nosave=1',''));
    await ready();
    const before=await snapshot();
    await page.waitForTimeout(800);
    await page.reload();
    await ready();
    assert.deepEqual(await snapshot(),before);
    fs.writeFileSync(path.join(__dirname,'browser_seated_save_report.json'),JSON.stringify({
      status:'passed',scene:'s15',background:'BG81',portrait:'i04_normal_waist_day_dining_wl',
      caption_camera_and_placement_restored:true,
    },null,2));
    console.log('Seated scene restored with its camera and character placement');
  }finally{await browser.close();server.close()}
})().catch(error=>{console.error(error);process.exit(1)});
