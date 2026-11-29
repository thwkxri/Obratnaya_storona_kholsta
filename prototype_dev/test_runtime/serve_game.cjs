// The sandbox reads story.js directly, so tests serve their DSL as a file.
const http=require('node:http');
const fs=require('node:fs');
const path=require('node:path');

module.exports=async function serveGame(story){
  const game=path.resolve(__dirname,'../../game');
  const server=http.createServer((request,response)=>{
    const relative=decodeURIComponent(new URL(request.url,'http://localhost').pathname).slice(1)||'index.html';
    const file=path.resolve(game,relative);
    if(!file.startsWith(game+path.sep)){response.writeHead(403).end();return}
    if(relative==='story.js'){
      response.setHeader('Content-Type','text/javascript; charset=utf-8');
      response.end('window.STORY_TEXT = '+JSON.stringify(story)+';');return;
    }
    if(!fs.existsSync(file)||!fs.statSync(file).isFile()){response.writeHead(404).end();return}
    const types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.png':'image/png'};
    response.setHeader('Content-Type',types[path.extname(file)]||'application/octet-stream');
    fs.createReadStream(file).pipe(response);
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  return {url:'http://127.0.0.1:'+server.address().port+'/index.html?nosave=1',
          close:()=>server.close()};
};
