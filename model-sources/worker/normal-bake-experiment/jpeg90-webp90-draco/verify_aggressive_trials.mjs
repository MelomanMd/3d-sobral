// Fixed verification of the three requested worker trials in the real local app.
import puppeteer from 'puppeteer-core';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const root=path.dirname(fileURLToPath(import.meta.url));
const browser=await puppeteer.launch({executablePath:'/tmp/worker-browser/chrome-headless-shell/mac_arm-158.0.8127.107/chrome-headless-shell-mac-arm64/chrome-headless-shell',headless:true,args:['--no-sandbox','--enable-webgl','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
const trials=[['5','05',38492,31535],['2.5','02p5',19242,18491],['1','01',7692,9474],['0.5','00p5',3844,5807]];
const checks=[];
try{
 for(const [ratio,tag,expectedTriangles,expectedVertices] of trials){
  const page=await browser.newPage();await page.setViewport({width:1440,height:1000});const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const url=`http://localhost:5173/?product=sobral_worker&workerTrial=${ratio}`;
  await page.goto(url,{waitUntil:'networkidle0'});
  await page.waitForFunction(tag=>window.appViewer?.loadedModelUrl?.includes(`-${tag}pct-normal1024-draco-jpeg90-webp90`)&&window.appViewer.productMeshes.length===5,{timeout:60000},tag);
  const result=await page.evaluate(async()=>{
   const v=window.appViewer,state=v.getState(),savedColors={...state.colors};v.setView('front',false);
   const render=()=>{v.renderer.render(v.scene,v.camera);return v.renderer.domElement.toDataURL();};
   const recolor=[];
   for(const control of v.getColorControls()){
    const targets=control.roles.flatMap(r=>[...(v.materialGroups.get(r)||[])]);const original=new Map([...v.clonedMaterials.values()].map(m=>[m,m.color.getHex()]));
    v.updateMaterialColor({...savedColors,[control.id]:'#ff0000'});const red=render();const redWorks=targets.every(m=>m.color.getHex()===0xff0000);
    const independent=[...original].every(([m,color])=>targets.includes(m)||m.color.getHex()===color);
    v.updateMaterialColor({...savedColors,[control.id]:'#0000ff'});const blue=render();const blueWorks=targets.every(m=>m.color.getHex()===0x0000ff);
    recolor.push({control:control.id,redWorks,blueWorks,independent,pixelsChange:red!==blue});v.updateMaterialColor(savedColors);
   }
   const c=document.createElement('canvas');c.width=256;c.height=128;const ctx=c.getContext('2d');ctx.fillStyle='#ffcc00';ctx.fillRect(0,0,256,128);ctx.fillStyle='black';ctx.font='bold 65px sans-serif';ctx.fillText('TEST',25,85);
   await v.updateDecals({...state,texts:[],logos:[{id:'worker-trial-logo-test',visible:true,src:c.toDataURL(),zone:'chest_left',scale:.5,rotation:0,offsetX:0,offsetY:0,targetArticle:'primary'}]});
   const logo=v.decalGroup.children.find(o=>o.userData.id==='worker-trial-logo-test');
   const logoTriangles=logo?.geometry.attributes.position.count/3||0;const logoImage=render();await v.updateDecals();
   const meshes=v.productMeshes.map(o=>({name:o.name,material:o.material.name,triangles:o.geometry.index.count/3,vertices:o.geometry.attributes.position.count,uv:!!o.geometry.attributes.uv,normalSize:[o.material.normalMap?.image?.width,o.material.normalMap?.image?.height]}));
   return {url:v.loadedModelUrl,meshes,recolor,logoTriangles,logoImage};
  });
  if(result.meshes.reduce((s,m)=>s+m.triangles,0)!==expectedTriangles||result.meshes.reduce((s,m)=>s+m.vertices,0)!==expectedVertices)throw Error(`Geometry mismatch ${ratio}`);
  if(result.recolor.length!==4||result.recolor.some(c=>!c.redWorks||!c.blueWorks||!c.independent||!c.pixelsChange)||!result.logoTriangles)throw Error(`Customization failed ${ratio}`);
  if(result.meshes.some(m=>!m.uv||m.normalSize[0]!==1024||m.normalSize[1]!==1024))throw Error(`Missing attributes ${ratio}`);
  await fs.writeFile(path.join(root,`${tag}pct-actual-logo.png`),Buffer.from(result.logoImage.split(',')[1],'base64'));delete result.logoImage;
  await page.screenshot({path:path.join(root,`${tag}pct-local-customizer.png`)});
  for(const view of ['front','back','left','closeup']){
   const canvas=await page.evaluate(view=>{const v=window.appViewer;v.setView(view==='closeup'?'front':view,false);if(view==='closeup'){v.controls.target.set(0,.14,0);v.camera.position.set(0,.14,.66);v.controls.update();}v.renderer.render(v.scene,v.camera);return v.renderer.domElement.toDataURL();},view);
   await fs.writeFile(path.join(root,`${tag}pct-${view}.png`),Buffer.from(canvas.split(',')[1],'base64'));
  }
  if(errors.length)throw Error(JSON.stringify(errors));checks.push({ratio,url,result,errors});console.log('PASS',ratio,JSON.stringify({...result,recolor:result.recolor.map(c=>c.control)}));await page.close();
 }
 // Unknown query values must fall back, not interpolate arbitrary paths.
 const p=await browser.newPage();await p.goto('http://localhost:5173/?product=sobral_worker&workerTrial=../../bad',{waitUntil:'networkidle0'});
 await p.waitForFunction(()=>window.appViewer?.loadedModelUrl?.includes('-02p5pct-'),{timeout:60000});
 const unrelated=await p.evaluate(async()=>{const {DEFAULT_PRODUCTS}=await import('/src/core/products.js');return DEFAULT_PRODUCTS.filter(x=>x.id!=='sobral_worker').every(x=>!x.modelUrl.includes('crease-baked-02p5'));});
 if(!unrelated)throw Error('Worker query leaked to another product');await p.close();
 const mobileContext=await browser.createBrowserContext();const mobile=await mobileContext.newPage();await mobile.setViewport({width:390,height:844,isMobile:true,hasTouch:true});const requested=[];mobile.on('response',r=>{if(r.url().includes('.glb'))requested.push({url:r.url(),status:r.status()});});
 await mobile.goto('http://localhost:5173/?product=sobral_worker&workerTrial=0.5',{waitUntil:'networkidle0'});
 await mobile.waitForFunction(()=>window.appViewer?.loadedModelUrl&&window.appViewer.productMeshes.length>0,{timeout:60000});
 const mobileState=await mobile.evaluate(()=>({width:innerWidth,mobile:window.appViewer.getState().activeProduct.mobileModelUrl}));
 console.log('MOBILE',JSON.stringify({requested,mobileState}));
 if(!requested.some(x=>x.url.includes('sobral-worker-mobile-simplified-draco-webp-q90.glb')&&x.status===200))throw Error('Mobile model changed: '+JSON.stringify({requested,mobileState}));await mobileContext.close();
 await fs.writeFile(path.join(root,'aggressive-browser-checks.json'),JSON.stringify({trials:checks,unknownQueryFallsBack:true,unrelatedProductsUnchanged:unrelated,mobileRequests:requested},null,2));
}finally{await browser.close();}
