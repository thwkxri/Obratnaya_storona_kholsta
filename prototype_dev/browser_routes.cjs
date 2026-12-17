const {chromium}=require('./test_runtime/node_modules/playwright-core');
const fs=require('fs'),path=require('path');
const verified=JSON.parse(fs.readFileSync(path.join(__dirname,'verification.json'),'utf8'));
const manifest=require('./build_manifest.json');
const general=manifest.backgrounds_planned.filter(bg=>bg.type==='Общий вид').map(bg=>path.basename(bg.path,'.png'));
const optionalScripts=['/story360.js','/license-key.js','/user.js'];
const serveGame=require('./test_runtime/serve_game.cjs');
const requestedCapture=process.env.CAPTURE_BACKGROUNDS?.split(',').filter(Boolean)||[];
const captureEnabled=!!process.env.GALLERY_CAPTURE||requestedCapture.length>0;
const captureFolder=path.join(__dirname,'visual_review',process.env.ROUTE_REVIEW_SET||'gallery_walkthrough');
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 const source=fs.readFileSync(path.join(__dirname,'story.dsl.txt'),'utf8').replace(/^transitionMs = 250$/m,'transitionMs = 0');
 const server=await serveGame(source);
 const results=[];
 try{
 for(const [name,example] of Object.entries(verified.examples)){
  if(process.env.CHECK_ROUTES&&!process.env.CHECK_ROUTES.split(',').includes(name))continue;
  const context=await browser.newContext({viewport:{width:390,height:844}});
  const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const galleryLog=[];
  const galleryPaths=manifest.backgrounds_planned.filter(bg=>
    (process.env.GALLERY_CAPTURE&&bg.description.startsWith('Галерея'))||requestedCapture.includes(bg.id)
  ).map(bg=>bg.path);
  const captured=new Set();
  if(captureEnabled){
    const folder=path.join(captureFolder,name);
    fs.mkdirSync(folder,{recursive:true});
    await page.exposeFunction('captureGallery',async record=>{
      galleryLog.push(record);
      const key=record.background+'_'+(record.who||'room');
      if(!captured.has(key)){
        captured.add(key);
        await page.locator('#novelWindow').screenshot({path:path.join(folder,key+'.png')});
      }
    });
  }
  page.on('requestfailed',request=>{
    if(!optionalScripts.some(script=>request.url().endsWith(script)))errors.push(request.url());
  });
  // Skip animation timing for the scripted walkthrough.
  await page.addInitScript(()=>{
    let testNow=Date.now();Date.now=()=>testNow+=350;
  });
  const sequence=example.choices_to_final_menu;
  await page.goto(server.url);
  await page.waitForFunction(()=>window.VN_ENGINE_READY===true);
  const outcome=await page.evaluate(async ({sequence,general,checkAllFiles,galleryPaths,captureGallery})=>{
    const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
    const checkedBackgrounds=new Set();
    const speakers={'Илья':'ilya','Аркадий':'arkady','Вера':'vera','Никита':'nikita','Софья':'sofia','Тамара':'tamara'};
    const textBox=document.getElementById('textBox');
    let textVersion=0;
    new MutationObserver(()=>textVersion++).observe(textBox,{childList:true,subtree:true,characterData:true});
    if(checkAllFiles){
      const files=new Set(Object.values(window.STORY.assets.backgrounds)
        .map(asset=>typeof asset==='string'?asset:asset.file));
      for(const file of files){
        const image=new Image();
        image.src=file;
        await image.decode();
        if(!image.naturalWidth)throw Error('Unreadable background: '+file);
      }
    }
    let choices=0,steps=0,itemViews=0,advanceFrom=-1;const start=performance.now();
    while(performance.now()-start<180000){
      const menu=document.getElementById('choices');
      if(!menu.classList.contains('hidden')){
        if(choices===sequence.length&&[...menu.querySelectorAll('.choiceLabel')].some(b=>b.textContent==='Не обвинять')){
          return {choices,steps,itemViews,backgrounds:[...checkedBackgrounds].sort(),reached_final_menu:true};
        }
        const btn=[...menu.querySelectorAll('.choiceBtn')].find(b=>b.querySelector('.choiceLabel').textContent===sequence[choices]);
        if(!btn)throw new Error('Unexpected menu '+choices+': '+menu.textContent+' expected '+sequence[choices]);
        advanceFrom=textVersion;
        btn.click();choices++;
      } else if(textBox.textContent&&textVersion!==advanceFrom){
        const caption=textBox.textContent;
        const speaker=document.getElementById('nameBox');
        const character=document.getElementById('charLayer');
        const bgLayer=document.getElementById('bgLayer');
        const item=caption.startsWith('Осмотр · ');
        const who=speaker.classList.contains('hidden')?null:speaker.textContent;
        const backgroundId=()=>bgLayer.src.match(/\/(BG\d+)\.png$/)?.[1];
        const matches=()=>{
          const background=backgroundId();
          const visibleCharacter=!character.classList.contains('hidden');
          if(caption.startsWith('Люди расходятся') && (!['BG24','BG232'].includes(background)||visibleCharacter))return false;
          if(caption.startsWith('На несколько минут разговор') &&
             (!visibleCharacter||!character.src.includes('_dinner_')))return false;
          if(caption.startsWith('Я убираю со стула') &&
             (!visibleCharacter||!character.src.includes('_private_')))return false;
          if(caption.startsWith('Я оставляю блокнот раскрытым') &&
             (!visibleCharacter||!character.src.includes('_public_')))return false;
          return background&&bgLayer.complete&&bgLayer.naturalWidth&&
            (!item||(!visibleCharacter&&!general.includes(background)))&&
            (!who||(who==='Илья'&&['BG24','BG232'].includes(background)&&!visibleCharacter)||(general.includes(background)&&visibleCharacter&&character.src.includes('/characters/'+speakers[who]+'/')&&character.complete&&character.naturalWidth));
        };
        const deadline=performance.now()+2500;
        while(!matches()&&performance.now()<deadline)await sleep(12);
        if(!matches()){
          throw Error(JSON.stringify({caption,who,bg:bgLayer.src,char:character.src}));
        }
        if(captureGallery&&galleryPaths.some(file=>bgLayer.src.endsWith('/'+file))){
          await window.captureGallery({caption,who,background:backgroundId(),character:character.src.split('/assets/')[1],item,visibleCharacter:!character.classList.contains('hidden')});
        }
        checkedBackgrounds.add(backgroundId());
        if(item)itemViews++;
        advanceFrom=textVersion;
        document.getElementById('dialog').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true}));
      }
      steps++;await sleep(5);
    }
    throw new Error('Timed out at '+document.getElementById('textBox').textContent);
  },{sequence,general,checkAllFiles:results.length===0,galleryPaths,captureGallery:captureEnabled});
  if(outcome.choices!==sequence.length||errors.length)throw new Error(JSON.stringify({name,outcome,errors}));
  results.push({route:name,...outcome,page_errors:errors});console.log(name,'passed',outcome.steps,'UI steps');
  if(captureEnabled)fs.writeFileSync(path.join(captureFolder,name,'timeline.json'),JSON.stringify(galleryLog,null,2));
  await context.close();
 }
 const reportName='browser_investigation_routes_report.json';
 fs.writeFileSync(path.join(__dirname,reportName),JSON.stringify({status:'passed',runtime:'Microsoft Edge, real engine and DOM controls; animations and click cooldown accelerated',decoded_backgrounds:manifest.active_backgrounds,results},null,2));
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exit(1)});
