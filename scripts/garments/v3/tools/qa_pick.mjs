/**
 * Ray-pick what is under given pixels of a qa_shots.mjs view: mesh name, hit
 * point (scene units), UV (three.js v: 1 - Blender v) and material. Use it to
 * tell a paint (zone map) defect from geometry or hardware poking through.
 *
 *   node scripts/garments/v3/tools/qa_pick.mjs <look> <version> '[{"name":"x","target":[..],"pos":[..],"pts":[[px,py],..]}]'
 *
 * Pixels are in the 600x1000 canvas of qa_shots.mjs images. Hits on hardware
 * show the swatch tile UV (Blender (0.09,0.09) primary, (0.21,0.09) secondary,
 * (0.32,0.08) black hardware).
 */
import puppeteer from 'puppeteer';

const [LOOK, VER, JOBS] = process.argv.slice(2);
const jobs = JSON.parse(JOBS);
const BASE = process.env.QA_URL || 'http://127.0.0.1:5173/';
const b = await puppeteer.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true, args: ['--no-sandbox', '--enable-unsafe-swiftshader'] });
try {
  const p = await b.newPage(); await p.setViewport({ width: 1000, height: 1000 });
  await p.goto(BASE, { waitUntil: 'networkidle2', timeout: 60000 });
  await p.waitForFunction(() => window.appViewer?.loadedModelUrl && window.appCatalog, { timeout: 60000 });
  await p.evaluate((l) => window.appCatalog.setActiveProduct(`sobral_scan_${l}`), LOOK);
  await p.waitForFunction((l, v) => window.appViewer.loadedModelUrl?.includes(`${l}-v3.glb?v=${v}`) && !window.appViewer.isModelLoading, { timeout: 90000 }, LOOK, VER);
  const res = await p.evaluate((jobs) => {
    const v = window.appViewer; const out = [];
    for (const j of jobs) {
      v.controls.target.set(...j.target); v.camera.position.set(...j.pos); v.controls.update(); v.camera.updateMatrixWorld();
      const el = v.renderer.domElement; const W = el.width, H = el.height;
      for (const [px, py] of j.pts) {
        v.raycaster.setFromCamera({ x: (px / W) * 2 - 1, y: -(py / H) * 2 + 1 }, v.camera);
        const hits = v.raycaster.intersectObjects(v.scene.children, true).filter(h => h.object.isMesh && h.object.visible).slice(0, 4);
        out.push({ shot: j.name, px, py, hits: hits.map(h => ({ name: h.object.name, d: +h.distance.toFixed(4), p: h.point.toArray().map(x => +x.toFixed(4)), uv: h.uv ? [+h.uv.x.toFixed(4), +h.uv.y.toFixed(4)] : null, mat: h.object.material?.name })) });
      }
    }
    return out;
  }, jobs);
  for (const r of res) console.log(r.shot, r.px, r.py, JSON.stringify(r.hits));
} finally { await b.close(); }
