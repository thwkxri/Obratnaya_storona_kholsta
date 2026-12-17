const {chromium}=require('./test_runtime/node_modules/playwright-core');
const serveGame=require('./test_runtime/serve_game.cjs');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');

(async()=>{
  const expectedBackground='BG81_ilya_group340';
  const expectedEmotion='ilya_bg81_solo_normal';
  const source=fs.readFileSync(path.join(__dirname,'story.dsl.txt'),'utf8')
    .replace(/^startScene = s01$/m,'startScene = s15');
  const server=await serveGame(source);
  const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
  try{
    const page=await browser.newPage({viewport:{width:390,height:844}});
    const ready=()=>page.waitForFunction(({expectedBackground,expectedEmotion})=>{
      const background=document.getElementById('bgLayer'),character=document.getElementById('charLayer');
      if(!window.VN_ENGINE_READY)return false;
      const file=window.STORY.assets.characters.ilya.images[expectedEmotion];
      const camera=window.STORY.assets.backgrounds[expectedBackground];
      const backgroundFile=typeof camera==='string'?camera:camera?.file;
      return document.getElementById('textBox').textContent.length>0&&
        backgroundFile&&background.src.endsWith('/'+backgroundFile)&&background.complete&&
        file&&character.src.endsWith('/'+file)&&character.complete&&
        !character.classList.contains('hidden');
    },{expectedBackground,expectedEmotion});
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
      status:'passed',scene:'s15',background:expectedBackground,portrait:expectedEmotion,
      caption_camera_and_placement_restored:true,
    },null,2));
    console.log('Seated scene restored with its camera and character placement');
  }finally{await browser.close();server.close()}
})().catch(error=>{console.error(error);process.exit(1)});
