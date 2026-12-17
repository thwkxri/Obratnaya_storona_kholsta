// Capture the actual background/portrait combinations reached by verification.
const {chromium}=require('./test_runtime/node_modules/playwright-core');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const serveGame=require('./test_runtime/serve_game.cjs');

(async()=>{
  const root=__dirname;
  const allFrames=JSON.parse(fs.readFileSync(path.join(root,process.env.REVIEW_STATES||'visual_states.json'),'utf8'));
  const manifest=JSON.parse(fs.readFileSync(path.join(root,'build_manifest.json'),'utf8'));
  const roomPaths=new Set(manifest.backgrounds_planned
    .filter(bg=>bg.description.startsWith(process.env.REVIEW_ROOM||'' )).map(bg=>bg.path));
  const indexes=process.env.REVIEW_INDICES?.split(',').map(Number);
  const frames=allFrames.filter((frame,index)=>
    (!indexes||indexes.includes(index))&&
    (!process.env.REVIEW_DETAIL||frame.show.emotion.includes(process.env.REVIEW_DETAIL))&&
    (!process.env.REVIEW_ROOM||roomPaths.has(frame.backgroundPath)));
  assert(frames.length>0);
  const output=path.join(root,'visual_review',process.env.REVIEW_SET||'');
  const backgrounds=[...new Set(JSON.parse(fs.readFileSync(path.join(root,'build_manifest.json'),'utf8'))
    .backgrounds_planned.map(({path:asset})=>asset)
    .filter(asset=>fs.existsSync(path.join(root,'../game',asset))))];
  const source=fs.readFileSync(path.join(root,'story.dsl.txt'),'utf8');
  const header=source.split('\n[scene]\n')[0].replace('startScene = s01','startScene = visual_review')
    .replace('autosave = true','autosave = false').replace('transitionMs = 250','transitionMs = 0');
  const quote=JSON.stringify;
  const preview=header+'\n[scene]\nscene visual_review\n'+frames.map(frame=>{
    const a=frame.show;
    return ['hide all','bg '+frame.background,
      `show ${a.charId} ${a.emotion} pos=center focusx=${a.focusX} focusy=${a.focusY} scale=${a.scale}`,
      `${a.charId}: ${quote(frame.text)}`].join('\n');
  }).join('\n');
  const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
  const server=await serveGame(preview);
  const records=[];
  fs.mkdirSync(output,{recursive:true});
  fs.writeFileSync(path.join(output,'frames.json'),JSON.stringify(frames,null,2));
  try{
    await Promise.all(Object.entries({desktop:{width:1440,height:960},mobile:{width:390,height:844}}).map(async ([name,viewport])=>{
      const folder=path.join(output,name);
      fs.mkdirSync(folder,{recursive:true});
      const page=await browser.newPage({viewport});
      const errors=[];
      page.on('pageerror',error=>errors.push(error.message));
      page.on('requestfailed',request=>{if(request.url().includes('/assets/'))errors.push(request.url())});
      await page.addInitScript(()=>{
        let clock=Date.now();Date.now=()=>clock+=350;
        window.stagingCaptionChanges=0;
        new MutationObserver(records=>{
          if(records.some(record=>record.target.id==='textBox'))window.stagingCaptionChanges++;
        }).observe(document,{subtree:true,childList:true});
      });
      await page.goto(server.url);
      await page.waitForFunction(()=>window.VN_ENGINE_READY===true);
      if(name==='desktop'){
        await page.evaluate(async assets=>{
          for(const asset of assets){
            const image=new Image();
            image.src=asset;
            await image.decode();
          }
        },backgrounds);
      }
      for(let index=0;index<frames.length;index++){
        const frame=frames[index];
        const previousCaption=index?await page.evaluate(()=>window.stagingCaptionChanges):0;
        if(index)await page.locator('#dialog').press('Enter');
        await page.waitForFunction(({previousCaption,frame})=>{
          const char=document.getElementById('charLayer'),bg=document.getElementById('bgLayer');
          const caption=document.getElementById('textBox');
          const expected=window.STORY.assets.characters[frame.show.charId].images[frame.show.emotion];
          return window.stagingCaptionChanges>previousCaption&&caption.textContent===frame.text&&
            char.src.endsWith('/'+expected)&&
            char.complete&&char.naturalWidth>0&&!char.classList.contains('hidden')&&
            bg.complete&&bg.naturalWidth>0&&bg.src.endsWith('/'+frame.backgroundPath);
        },{previousCaption,frame});
        const geometry=await page.locator('#charLayer').evaluate(element=>{
          const stage=document.getElementById('novelWindow').getBoundingClientRect();
          const rect=element.getBoundingClientRect();
          const backdrop=document.getElementById('bgLayer');
          const style=getComputedStyle(backdrop);
          const zoom=new DOMMatrix(style.transform==='none'?undefined:style.transform).a;
          const backgroundWidth=Math.max(stage.width,backdrop.naturalWidth*stage.height/backdrop.naturalHeight)*zoom;
          const pan=parseFloat(getComputedStyle(backdrop).objectPosition)/100;
          return {filter:style.filter,zoom,origin:parseFloat(style.objectPosition.split(" ")[1])/100,top:(rect.top-stage.top)/stage.height,height:rect.height/stage.height,
                  offsetX:(rect.left+rect.width/2-stage.left-stage.width/2)/stage.height,
                  backgroundFocus:(.5*stage.width+pan*(backgroundWidth-stage.width))/backgroundWidth};
        });
        if (/BG(210|213|227)\.png$/.test(frame.backgroundPath)) assert(geometry.filter.includes('saturate'),frame.background);
        assert(Math.abs(geometry.zoom-frame.zoom)<.002,JSON.stringify({index,geometry,frame}));
        assert(Math.abs(geometry.origin-frame.origin)<.002,JSON.stringify({index,geometry,frame}));
        const anchor=geometry.top+(frame.rimRatio??frame.footRatio??0)*geometry.height;
        assert(Math.abs(anchor-(frame.tableEdge??frame.footY??frame.top))<.002,JSON.stringify({index,geometry,frame}));
        assert(Math.abs(geometry.offsetX-frame.seatX)<.002,JSON.stringify({index,geometry,frame}));
        if(frame.backgroundFocus!==null){
          assert(Math.abs(geometry.backgroundFocus-frame.backgroundFocus)<.003,JSON.stringify({index,geometry,frame}));
        }
        await page.locator('#dialog').evaluate(element=>element.blur());
        await page.locator('#novelWindow').screenshot({path:path.join(folder,String(index).padStart(3,'0')+'.png')});
        if(process.env.REVIEW_CONTACT) {
          const caption=await page.addStyleTag({content:'#dialog { visibility: hidden !important; }'});
          await page.locator('#novelWindow').screenshot({path:path.join(folder,String(index).padStart(3,'0')+'-floor.png')});
          await caption.evaluate(element=>element.remove());
        }
        records.push({viewport:name,index,...geometry});
      }
      assert.deepEqual(errors,[]);
      console.log(name,frames.length,'background/portrait combinations captured');
      await page.close();
    }));
    records.sort((a,b)=>a.viewport.localeCompare(b.viewport)||a.index-b.index);
    fs.writeFileSync(path.join(output,'report.json'),JSON.stringify({
      status:'passed',backgroundsDecoded:backgrounds.length,frames:frames.length,
      seatedFrames:frames.filter(frame=>frame.tableEdge!==null).length,records
    },null,2));
  }finally{await browser.close();server.close()}
})().catch(error=>{console.error(error);process.exit(1)});
