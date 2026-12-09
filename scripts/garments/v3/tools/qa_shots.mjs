/**
 * Close-up QA renders of a scan look in the running dev server (127.0.0.1:5173).
 *
 *   node scripts/garments/v3/tools/qa_shots.mjs <look> <version> <outDir> '<json>'
 *
 * <json> is a list of [label, target[x,y,z], cameraPos[x,y,z]] in three.js
 * scene units (figure ~0.72 tall, y up, +z = front). Waits until the look's
 * v3 GLB with ?v=<version> is loaded, then writes <outDir>/<label>.png.
 * Before every shot it checks the look is still loaded: a products.js edit
 * (HMR) reloads the page with the default product, so it selects the look
 * again and waits, instead of capturing another figure.
 */
import fs from 'node:fs';
import puppeteer from 'puppeteer';

const [LOOK, VER, OUT, JOBS] = process.argv.slice(2);
const shots = JSON.parse(JOBS);
const BASE = process.env.QA_URL || 'http://127.0.0.1:5173/';
const b = await puppeteer.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true, args: ['--no-sandbox', '--enable-unsafe-swiftshader'] });
try {
  const p = await b.newPage(); await p.setViewport({ width: 1000, height: 1000 });
  await p.goto(BASE, { waitUntil: 'networkidle2', timeout: 60000 });
  const want = `${LOOK}-v3.glb?v=${VER}`;
  const ensureLook = async () => {
    const ok = await p.evaluate((w) => !!(window.appViewer?.loadedModelUrl?.includes(w) && !window.appViewer.isModelLoading), want);
    if (ok) return false;
    await p.waitForFunction(() => window.appViewer?.loadedModelUrl && window.appCatalog, { timeout: 60000 });
    await p.evaluate((l) => window.appCatalog.setActiveProduct(`sobral_scan_${l}`), LOOK);
    await p.waitForFunction((w) => window.appViewer.loadedModelUrl?.includes(w) && !window.appViewer.isModelLoading, { timeout: 90000 }, want);
    await new Promise(r => setTimeout(r, 1500));
    return true;
  };
  await ensureLook();
  fs.mkdirSync(OUT, { recursive: true });
  for (const [label, target, pos] of shots) {
    if (await ensureLook()) console.log('page reloaded, look selected again before', label);
    await p.evaluate(([target, pos]) => { const v = window.appViewer; v.controls.target.set(...target); v.camera.position.set(...pos); v.controls.update(); v.renderer.render(v.scene, v.camera); }, [target, pos]);
    await new Promise(r => setTimeout(r, 150));
    const [url, cur] = await p.evaluate(() => [window.appViewer.renderer.domElement.toDataURL('image/png'), window.appViewer.loadedModelUrl]);
    if (!cur?.includes(want)) throw new Error(`model changed during ${label}: ${cur}`);
    fs.writeFileSync(`${OUT}/${label}.png`, Buffer.from(url.split(',')[1], 'base64'));
  }
  console.log('CAPTURED', shots.length);
} finally { await b.close(); }
