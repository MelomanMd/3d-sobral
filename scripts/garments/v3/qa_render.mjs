/**
 * Automated Three.js WebGL QA renderer for v3 garment looks.
 * Starts `vite preview`, loads the configured look in the real app,
 * switches through every palette in scripts/garments/refs/<look>.json,
 * captures front/left/back/right renders, and builds qa-shots/<look>-v3/compare.html.
 *
 * Usage:
 *   node scripts/garments/v3/qa_render.mjs strassenbau sobral_scan_strassenbau
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer';

const LOOK = process.argv[2] || 'strassenbau';
const PRODUCT_ID = process.argv[3] || `sobral_scan_${LOOK}`;
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const OUT = path.join(ROOT, 'qa-shots', `${LOOK}-v3`);
fs.mkdirSync(OUT, { recursive: true });

const refs = JSON.parse(fs.readFileSync(path.join(ROOT, 'scripts', 'garments', 'refs', `${LOOK}.json`), 'utf8'));

// The running Vite dev server serves src/ and public/ directly, so no build
// is needed and several looks can be checked at once. Without it, fall back
// to `vite preview` of dist/ (run `npm run build` first).
let BASE = process.env.QA_URL || 'http://127.0.0.1:5173/';
let server = null;
try {
  const r = await fetch(BASE);
  if (!r.ok) throw new Error(String(r.status));
} catch {
  const port = process.env.QA_PREVIEW_PORT || '4173';
  BASE = `http://127.0.0.1:${port}/`;
  server = spawn('npx', ['vite', 'preview', '--port', port, '--strictPort', '--host', '127.0.0.1'], { cwd: ROOT, stdio: 'ignore' });
}

async function waitForServer(url, ms = 15000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try {
      const r = await fetch(url);
      if (r.ok) return;
    } catch {}
    await new Promise(r => setTimeout(r, 250));
  }
  throw new Error('Preview server timeout');
}

try {
  await waitForServer(BASE);
  const browser = await puppeteer.launch({
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    headless: true,
    args: ['--no-sandbox', '--enable-unsafe-swiftshader']
  });
  try {
    const page = await browser.newPage();
    await page.setViewport({ width: 1440, height: 1000 });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => {
      if (m.type() === 'error') errors.push(m.text());
    });

    await page.goto(BASE, { waitUntil: 'networkidle2', timeout: 60000 });
    await page.waitForFunction(() => window.appViewer?.loadedModelUrl && window.appCatalog, { timeout: 60000 });

    const prevLoad = await page.evaluate((id) => {
      const p = window.appViewer._loadId;
      window.appCatalog.setActiveProduct(id);
      return p;
    }, PRODUCT_ID);

    await page.waitForFunction(
      (p, look) => window.appViewer._loadId > p && window.appViewer.loadedModelUrl?.includes(`${look}-v3`) && !window.appViewer.isModelLoading,
      { timeout: 60000 },
      prevLoad,
      LOOK
    );
    await new Promise(r => setTimeout(r, 1500));
    await page.evaluate(() => window.appViewer.setBackground('light'));

    const shots = {};
    for (const pal of refs.palettes) {
      await page.evaluate((pal) => {
        const v = window.appViewer;
        const st = v.getState();
        st.colors.primary = pal.primary;
        st.colors.trousers = pal.trousers || pal.primary;
        v.updateMaterialColor(st.colors);
      }, pal);
      await new Promise(r => setTimeout(r, 350));

      const slug = pal.name.replace(' / ', '-').replace(/\s+/g, '').toLowerCase();
      shots[pal.name] = [];
      for (const view of ['front', 'left', 'back', 'right']) {
        const dataUrl = await page.evaluate(async (view) => {
          return await window.appViewer.captureAngle(view, 700, 1100, true);
        }, view);
        const fname = `${slug}-${view}.png`;
        fs.writeFileSync(path.join(OUT, fname), Buffer.from(dataUrl.split(',')[1], 'base64'));
        shots[pal.name].push(fname);
      }
      console.log('Captured', pal.name);
    }

    const rows = refs.palettes.map(pal => {
      const imgs = shots[pal.name].map(n => `<img src="${n}">`).join('');
      const photos = (pal.photos || []).map(u => `<img src="${u}" loading="lazy">`).join('');
      return `<section><h2>${pal.name} <small>${pal.primary} / ${pal.secondary}</small></h2><div class="row"><div class="col"><h3>3D Three.js v3</h3>${imgs}</div><div class="col"><h3>sobral.ch</h3>${photos}</div></div></section>`;
    }).join('');
    fs.writeFileSync(path.join(OUT, 'compare.html'), `<!DOCTYPE html><meta charset="utf-8"><title>${LOOK} v3: 3D vs sobral.ch</title><style>body{font:14px system-ui;margin:16px;background:#f4f4f4}.row{display:flex;gap:16px}.col{flex:1;background:#fff;padding:8px}.col img{height:300px;margin:2px;background:#fff;object-fit:contain}</style><h1>${LOOK} v3: 3D vs sobral.ch</h1>${rows}`);

    console.log('Console/Page errors:', errors.length, errors);
    assert.equal(errors.length, 0, 'Expected zero console/page errors');
  } finally {
    await browser.close();
  }
} finally {
  if (server) server.kill();
}
