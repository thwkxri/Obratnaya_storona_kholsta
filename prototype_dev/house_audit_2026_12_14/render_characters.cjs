const {chromium}=require('../test_runtime/node_modules/playwright-core');
const fs=require('node:fs'),path=require('node:path'),http=require('node:http'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'../..'),jobsPath=process.argv[2];
const sha=data=>crypto.createHash('sha256').update(data).digest('hex');
(async()=>{
 const input=JSON.parse(fs.readFileSync(jobsPath,'utf8')),cachePath=path.join(__dirname,'atlas_render/character_cache.json');
 const old=fs.existsSync(cachePath)?JSON.parse(fs.readFileSync(cachePath,'utf8')):{};
 const jobs=input.jobs.filter(job=>{const dest=path.join(root,'game',job.destination),key=sha(JSON.stringify({scene:input.sceneHash,...job}));job.recipe=key;return !fs.existsSync(dest)||old[job.destination]?.recipe!==key||sha(fs.readFileSync(dest))!==old[job.destination]?.sha256;});
 const result={sceneHash:input.sceneHash,jobs:input.jobs.length,rendered:jobs.length};
 const projectionChecks=[];
 if(!jobs.length){console.log(JSON.stringify(result));return;}
 const server=http.createServer((req,res)=>{const pathname=new URL(req.url,'http://localhost').pathname;const f=path.resolve(root,'.'+decodeURIComponent(pathname));if(!f.startsWith(root+path.sep)||!fs.existsSync(f)){res.writeHead(404).end();return}res.setHeader('Content-Type',f.endsWith('.html')?'text/html':f.endsWith('.js')?'text/javascript':f.endsWith('.json')?'application/json':'image/png');fs.createReadStream(f).pipe(res);});
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1254,height:1254}});page.on('pageerror',e=>{throw e});
  await page.goto(`http://127.0.0.1:${server.address().port}/prototype_dev/house_audit_2026_12_14/gallery_atlas_scene.html`);await page.waitForFunction(()=>window.gallery?.renderCharacters||window.FAILURE);const error=await page.evaluate(()=>window.FAILURE);if(error)throw Error(error);
  for(const job of jobs){const png=await page.evaluate(job=>window.gallery.renderCharacters(job),job);const bytes=Buffer.from(png.split(',')[1],'base64'),dest=path.join(root,'game',job.destination);fs.mkdirSync(path.dirname(dest),{recursive:true});fs.writeFileSync(dest,bytes);old[job.destination]={recipe:job.recipe,sha256:sha(bytes)};}
  const checkJob=input.jobs.filter(job=>job.layers.some(layer=>layer.character==='Илья'));
  for(const job of checkJob){
   await page.evaluate(job=>window.gallery.renderCharacters(job),job);
   projectionChecks.push(...await page.evaluate(()=>window.gallery.characterProjectionReport));
  }
  for(const check of projectionChecks)if(Math.abs(check.horizontalSlope)>1e-6||Math.abs(check.verticalSlope)>1e-6)throw Error('Skewed character card: '+JSON.stringify(check));
  fs.writeFileSync(path.join(__dirname,'atlas_render/character_projection_check.json'),JSON.stringify({status:'passed',checks:projectionChecks},null,2));
  fs.writeFileSync(cachePath,JSON.stringify(old,null,2));console.log(JSON.stringify({...result,projectionChecks:projectionChecks.length}));
 }finally{await browser.close();server.close();}
})().catch(error=>{console.error(error);process.exit(1)});
