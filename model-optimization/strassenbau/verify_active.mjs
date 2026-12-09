// Verify the approved asset in the existing local app, without overrides.
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const name = 'sobral-scan-strassenbau-regions-v3-clean-hands.glb';
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const expected = hash(await fs.readFile(path.join(root, 'public/models', name)));
const out = process.env.ARTIFACT_DIR || path.join(root, 'model-sources/optimization-runs/strassenbau-active-check');
await fs.mkdir(out, { recursive: true });
const browser = await puppeteer.launch({ headless: true,
  ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}) });
const reports = [];
try {
  for (const mobile of [false, true]) {
    const context = await browser.createBrowserContext();
    try {
      const page = await context.newPage();
      const errors = [], requests = [];
      page.on('pageerror', e => errors.push(e.message));
      page.on('request', r => { if (r.url().includes('strassenbau') && r.url().includes('.glb')) requests.push(r.url()); });
      await page.setViewport(mobile ? { width: 390, height: 844, isMobile: true, hasTouch: true } : { width: 1440, height: 1100 });
      const responsePromise = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/' + name));
      await page.goto(new URL('?product=sobral_scan_strassenbau', process.env.BASE_URL || 'http://localhost:5173/').href, { waitUntil: 'networkidle0' });
      const response = await responsePromise;
      assert.equal(response.status(), 200);
      assert.equal(hash(await response.buffer()), expected, 'served file matches approved runtime copy');
      await page.waitForFunction(() => window.appViewer?.loadedModelUrl?.includes('strassenbau-regions-v3-clean-hands') && !window.appViewer.isModelLoading, { timeout: 60000 });
      const result = await page.evaluate(async () => {
        const v = window.appViewer, state = v.getState(), product = state.activeProduct;
        const original = { ...state.colors };
        const names = v.productMeshes.map(m => m.name).sort();
        const controls = [];
        const all = [...new Set([...v.materialGroups.values()].flatMap(s => [...s]))];
        const render = () => { v.renderer.render(v.scene, v.camera); return v.renderer.domElement.toDataURL(); };
        v.setView('front', false);
        for (const control of v.getColorControls()) {
          v.updateMaterialColor(original);
          const targets = new Set(control.roles.flatMap(r => [...(v.materialGroups.get(r) || [])]));
          const before = new Map(all.map(m => [m, m.color.getHex()]));
          v.updateMaterialColor({ ...original, [control.id]: '#ff0000' });
          const red = render();
          const redWorks = [...targets].every(m => m.color.getHex() === 0xff0000);
          const independent = all.every(m => targets.has(m) || m.color.getHex() === before.get(m));
          v.updateMaterialColor({ ...original, [control.id]: '#0000ff' });
          const blue = render();
          controls.push({ id: control.id, redWorks, blueWorks: [...targets].every(m => m.color.getHex() === 0x0000ff), independent, pixelsChange: red !== blue });
        }
        v.updateMaterialColor(original);
        const canvas = document.createElement('canvas'); canvas.width = 256; canvas.height = 128;
        const ctx = canvas.getContext('2d'); ctx.fillStyle = '#ffff00'; ctx.fillRect(0, 0, 256, 128); ctx.fillStyle = '#000000'; ctx.font = 'bold 64px sans-serif'; ctx.fillText('TEST', 24, 84);
        await v.updateDecals({ ...state, texts: [], logos: [{ id: 'active-model-check', visible: true, src: canvas.toDataURL(), zone: 'chest_left', scale: 0.5, rotation: 0, offsetX: 0, offsetY: 0, targetArticle: 'primary' }] });
        const logo = v.decalGroup.children.find(o => o.userData.id === 'active-model-check');
        const logoTriangles = logo ? (logo.geometry.index?.count || logo.geometry.attributes.position.count) / 3 : 0;
        await v.updateDecals();
        const { DEFAULT_PRODUCTS } = await import('/src/core/products.js');
        const qrux = DEFAULT_PRODUCTS.find(p => p.id === 'sobral_scan_qrux');
        return { modelUrl: product.modelUrl, mobileModelUrl: product.mobileModelUrl, fabricMask: product.fabricMask,
          names, controls, logoTriangles, qrux: { modelUrl: qrux.modelUrl, colorways: !!qrux.materialColorways, fabricMask: qrux.fabricMask } };
      });
      assert.equal(result.modelUrl, result.mobileModelUrl, 'same approved file on both breakpoints');
      assert.equal(result.fabricMask, null, 'incompatible rebuilt-model masks disabled');
      assert.ok(result.names.includes('Worker_torso') && result.names.includes('Worker_fabric_primary'));
      assert.deepEqual(result.controls.map(c => c.id).sort(), ['boots', 'helmet', 'primary', 'torso', 'trousers']);
      assert.ok(result.controls.every(c => c.redWorks && c.blueWorks && c.independent && c.pixelsChange), JSON.stringify(result.controls));
      assert.ok(result.logoTriangles > 0, 'actual projected logo geometry');
      assert.ok(result.qrux.modelUrl.includes('sobral-scan-qrux-clean-hands.glb') && result.qrux.colorways && result.qrux.fabricMask === null);
      assert.ok(requests.every(url => new URL(url).pathname.endsWith('/' + name)), 'no old Strassenbau GLB fetched');
      assert.deepEqual(errors, []);
      await page.screenshot({ path: path.join(out, `${mobile ? 'mobile' : 'desktop'}.png`) });
      reports.push({ mobile, requests, result, errors });
      console.log(`PASS ${mobile ? 'mobile' : 'desktop'}: approved asset, separate shirt/jacket, five independent color controls, projected logo`);
    } finally { await context.close(); }
  }
  await fs.writeFile(path.join(out, 'report.json'), JSON.stringify(reports, null, 2));
} finally { await browser.close(); }
