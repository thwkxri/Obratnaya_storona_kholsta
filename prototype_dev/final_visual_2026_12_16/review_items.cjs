const {chromium}=require('../test_runtime/node_modules/playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const serveGame=require('../test_runtime/serve_game.cjs');
(async()=>{
 const root=path.resolve(__dirname,'..'),dsl=fs.readFileSync(path.join(root,'story.dsl.txt'),'utf8');
 const header=dsl.split('\n[scene]\n')[0].replace('startScene = s01','startScene = item_review').replace('autosave = true','autosave = false').replace('transitionMs = 250','transitionMs = 0');
 const all=[...new Map([...dsl.matchAll(/\nbg (BG\d+)\r?\n"(Осмотр · [^"\n]+)"/g)].map(m=>[m[1],{id:m[1],caption:m[2]}])).values()];
 assert(all.length>30,all.length);
 const wanted=process.env.REVIEW_IDS?.split(',').filter(Boolean);
 const items=wanted ? all.filter(j=>wanted.includes(j.id)) : all;
 assert(items.length && (!wanted || items.length===new Set(wanted).size), 'Unknown inspection frame');
 const set=process.env.REVIEW_SET||'final_items_cycle1_20261216';
 const out=path.join(root,'visual_review',set);fs.mkdirSync(out,{recursive:true});fs.writeFileSync(path.join(out,'frames.json'),JSON.stringify(items,null,2));
 const preview=header+'\n[scene]\nscene item_review\n'+items.map(j=>'hide all\nbg '+j.id+'\n'+JSON.stringify(j.caption)).join('\n');
 const server=await serveGame(preview),browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 const records=[];
 try{await Promise.all(Object.entries({desktop:{width:1440,height:960},mobile:{width:390,height:844}}).map(async([size,viewport])=>{
  const dir=path.join(out,size);fs.mkdirSync(dir,{recursive:true});const p=await browser.newPage({viewport});const errors=[];p.on('pageerror',e=>errors.push(e.message));
  await p.addInitScript(()=>{let clock=Date.now();Date.now=()=>clock+=350;});await p.goto(server.url);await p.waitForFunction(()=>window.VN_ENGINE_READY===true);
  for(let i=0;i<items.length;i++){
   const j=items[i];if(i)await p.locator('#dialog').press('Enter');
   await p.waitForFunction(j=>document.querySelector('#textBox').textContent===j.caption&&document.querySelector('#bgLayer').src.endsWith('/'+j.id+'.png')&&document.querySelector('#bgLayer').complete,j);
   assert(await p.locator('#charLayer').evaluate(e=>e.classList.contains('hidden')),j.id);
   await p.locator('#dialog').evaluate(e=>e.blur());await p.locator('#novelWindow').screenshot({path:path.join(dir,j.id+'.png')});
   const geometry=await p.locator('#bgLayer').evaluate(e=>({natural:[e.naturalWidth,e.naturalHeight],position:getComputedStyle(e).objectPosition,transform:getComputedStyle(e).transform}));records.push({viewport:size,id:j.id,...geometry});
  }assert.deepEqual(errors,[]);await p.close();console.log(size,items.length,'item views captured');
 }));fs.writeFileSync(path.join(out,'report.json'),JSON.stringify({status:'passed',frames:items.length,records},null,2));}
 finally{await browser.close();server.close()}
})().catch(e=>{console.error(e);process.exit(1)});
