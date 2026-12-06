import http from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import puppeteer from 'puppeteer-core';
const here=path.dirname(fileURLToPath(import.meta.url));const root=path.resolve(here,'../../..');
const mime={'.html':'text/html','.js':'application/javascript','.wasm':'application/wasm','.glb':'model/gltf-binary','.png':'image/png'};
const server=http.createServer(async(req,res)=>{try{const p=path.resolve(root,'.'+decodeURIComponent(new URL(req.url,'http://localhost').pathname));if(!p.startsWith(root+path.sep))throw Error('outside root');const b=await fs.readFile(p);res.setHeader('Content-Type',mime[path.extname(p)]||'application/octet-stream');res.end(b);}catch{res.statusCode=404;res.end();}});
await new Promise(r=>server.listen(0,'127.0.0.1',r));
let browser;
try{
 browser=await puppeteer.launch({executablePath:'/tmp/worker-browser/chrome-headless-shell/mac_arm-158.0.8127.107/chrome-headless-shell-mac-arm64/chrome-headless-shell',headless:true,args:['--no-sandbox','--enable-webgl','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
 const page=await browser.newPage();await page.setViewport({width:640,height:640,deviceScaleFactor:1});page.on('pageerror',e=>console.error('PAGE',e));
 await page.goto(`http://127.0.0.1:${server.address().port}/model-sources/worker/normal-bake-experiment/evaluate.html`);await page.waitForFunction('window.ready===true');
 const prefix='/model-sources/worker/normal-bake-experiment';
 const n='worker-desktop-crease-baked-05pct-1024';
 const files=[['reference','/model-sources/worker/sobral-worker-desktop-raw.glb'],['plain',`${prefix}/variants/${n}.glb`],['meshopt',`${prefix}/compressed/${n}-meshopt.glb`],['uastc-normal',`${prefix}/compressed/${n}-meshopt-uastc-normal.glb`],['uastc-all',`${prefix}/compressed/${n}-meshopt-uastc-all.glb`]];
 for(const pct of ['05','10','20','30'])for(const res of [1024,2048]){
  if(pct==='05'&&res===1024)continue;
  const n=`worker-desktop-crease-baked-${pct}pct-${res}`;files.push([`${pct}pct-${res}`,`${prefix}/variants/${n}.glb`]);
 }
 const recommended='worker-desktop-crease-baked-20pct-1024';
 files.push(['selected-meshopt',`${prefix}/compressed/${recommended}-meshopt.glb`],['selected-uastc-normal',`${prefix}/compressed/${recommended}-meshopt-uastc-normal.glb`]);
 const results=[];
 for(const [tag,p] of files){
  const info=await page.evaluate(p=>window.loadWorker(p),p);const folder=path.join(here,'browser-renders',tag);await fs.mkdir(folder,{recursive:true});
  for(const view of ['front','back','side','closeup']){const png=await page.evaluate(v=>window.setView(v),view);await fs.writeFile(path.join(folder,view+'.png'),Buffer.from(png.split(',')[1],'base64'));}
  const custom=await page.evaluate(()=>window.testCustomization());await fs.writeFile(path.join(folder,'logo-test.png'),Buffer.from(custom.logo.image.split(',')[1],'base64'));delete custom.logo.image;
  if(custom.logo.uvImage){await fs.writeFile(path.join(folder,'uv-logo-test.png'),Buffer.from(custom.logo.uvImage.split(',')[1],'base64'));delete custom.logo.uvImage;}
  if(tag!=='uastc-all'&&!custom.logo.uvCanvasWorks)throw Error(`UV canvas logo failed ${tag}`);
  if(custom.recolor.some(x=>!x.independent||!x.renderChanges)||!custom.logo.decalTriangles)throw Error(`Customization failed ${tag}`);
  results.push({tag,path:p,info,custom});console.log('PASS',tag,JSON.stringify(info));
 }
 await fs.writeFile(path.join(here,'browser-validation.json'),JSON.stringify(results,null,2));
}finally{if(browser)await browser.close();await new Promise(r=>server.close(r));}
