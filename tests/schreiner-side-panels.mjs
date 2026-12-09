// Actual app regression: ten JUSTUS variants, fixed body, intact silhouette,
// independent insert materials, complete decals, desktop and mobile assets.
// Run with Vite: node tests/schreiner-side-panels.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer';
import { openViewer } from './capture-model.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const out = path.join(root, 'model-sources/optimization-runs/schreiner-tapered-side-panels/validation');
fs.mkdirSync(out, { recursive: true });
const browser = await puppeteer.launch({ headless: true,
  ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}) });
const report = [];
try {
  for (const mobile of [false, true]) {
    const page = await openViewer(browser, 'sobral_scan_schreiner', mobile);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const prefix = mobile ? 'mobile' : 'desktop';
    const modelRequests = await page.evaluate(() => performance.getEntriesByType('resource')
      .map(entry => entry.name).filter(name => name.includes('.glb')));
    assert(modelRequests.some(url => url.includes(mobile
      ? 'sobral-scan-schreiner-tapered-panels-mobile.glb'
      : 'sobral-scan-schreiner-tapered-panels.glb')));
    const palette = await page.evaluate(() => window.__appState.activeProduct.palettes.primary);
    assert.equal(palette.length, 10);
    const neutralBefore = await page.evaluate(() => window.appViewer.productMeshes
      .filter(mesh => mesh.name.startsWith('Worker_neutral'))
      .map(mesh => ({ name: mesh.name, vertices: mesh.geometry.attributes.position.count,
        material: mesh.material.color.getHexString(), texture: mesh.material.map?.uuid })));
    const captures = [];
    for (const entry of palette) {
      await page.$eval(`.figma-square-swatch[data-zone="primary"][data-hex="${entry.hex}"]`, el => el.click());
      await page.waitForFunction(hex => window.__appState.colors.primary.toLowerCase() === hex.toLowerCase(), {}, entry.hex);
      await page.evaluate(async () => { await window.appViewer.updateDecals(); });
      const materials = await page.evaluate(() => {
        const v = window.appViewer;
        return { inserts: [...v.materialGroups.get('fabric_primary')].map(m => m.color.getHexString()),
          body: [...v.materialGroups.get('vest_body_fixed')].map(m => m.color.getHexString()),
          logos: v.decalGroup.children.filter(m => m.userData.type === 'logo')
            .map(m => ({ id: m.userData.id, vertices: m.geometry.attributes.position.count })) };
      });
      assert(materials.inserts.every(color => color === entry.hex.slice(1).toLowerCase()));
      const expectedBody = entry.hex.toLowerCase() === '#e8eaed' ? '3b4048' : '131313';
      assert(materials.body.every(color => color === expectedBody));
      assert(materials.logos.length > 0 && materials.logos.every(logo => logo.vertices > 0));
      const views = {};
      for (const angle of ['front', 'back']) {
        views[angle] = await page.evaluate(angle => window.appViewer.captureAngle(angle, 600, 600), angle);
        fs.writeFileSync(path.join(out, `${prefix}-${entry.hex.slice(1)}-${angle}.png`),
          Buffer.from(views[angle].split(',')[1], 'base64'));
      }
      captures.push({ name: entry.name, hex: entry.hex, ...views });
      report.push({ breakpoint: prefix, color: entry, materials });
    }
    const neutralAfter = await page.evaluate(() => window.appViewer.productMeshes
      .filter(mesh => mesh.name.startsWith('Worker_neutral'))
      .map(mesh => ({ name: mesh.name, vertices: mesh.geometry.attributes.position.count,
        material: mesh.material.color.getHexString(), texture: mesh.material.map?.uuid })));
    assert.deepEqual(neutralAfter, neutralBefore, 'Hoodie/skin materials changed');
    // Geometry evidence: compare coverage against the intact immutable original.
    const finalCoverage = await page.evaluate(() => window.appViewer.captureAngle('front', 900, 900));
    await page.evaluate(mobile => {
      const product = window.__appState.activeProduct;
      product.modelUrl = `/models/sobral-scan-schreiner${mobile ? '-mobile' : ''}.glb`;
      product.mobileModelUrl = null;
      delete product.materialColorOverrides;
      window.appViewer.loadModel(product.modelUrl);
    }, mobile);
    await page.waitForFunction(() => !window.appViewer.isModelLoading);
    const originalCoverage = await page.evaluate(() => window.appViewer.captureAngle('front', 900, 900));
    const coverage = await page.evaluate(async ({ originalCoverage, finalCoverage, captures }) => {
      async function image(src) { const i = new Image(); i.src = src; await i.decode(); return i; }
      async function pixels(src) { const c = document.createElement('canvas'); c.width = c.height = 900;
        const ctx = c.getContext('2d'); ctx.drawImage(await image(src), 0, 0); return ctx.getImageData(0, 0, 900, 900).data; }
      const [a, b] = await Promise.all([pixels(originalCoverage), pixels(finalCoverage)]);
      let union = 0, mismatch = 0;
      for (let i = 3; i < a.length; i += 4) { const x = a[i] > 128, y = b[i] > 128;
        if (x || y) union++; if (x !== y) mismatch++; }
      const sheet = document.createElement('canvas'); sheet.width = 1200; sheet.height = 5 * 350;
      const ctx = sheet.getContext('2d'); ctx.fillStyle = '#303034'; ctx.fillRect(0, 0, sheet.width, sheet.height);
      for (let i = 0; i < captures.length; i++) {
        const x = (i % 2) * 600, y = Math.floor(i / 2) * 350;
        ctx.fillStyle = 'white'; ctx.font = '20px sans-serif'; ctx.fillText(captures[i].name, x + 15, y + 28);
        ctx.drawImage(await image(captures[i].front), x, y + 40, 300, 300);
        ctx.drawImage(await image(captures[i].back), x + 300, y + 40, 300, 300);
      }
      return { union, mismatch, mismatchFraction: mismatch / union, sheet: sheet.toDataURL('image/png') };
    }, { originalCoverage, finalCoverage, captures });
    // Draco requantization can affect subpixel silhouette edges, not open holes.
    assert(coverage.mismatchFraction < 0.003, `Silhouette changed: ${coverage.mismatchFraction}`);
    fs.writeFileSync(path.join(out, `${prefix}-all-colorways.png`), Buffer.from(coverage.sheet.split(',')[1], 'base64'));
    delete coverage.sheet;
    report.push({ breakpoint: prefix, coverage, modelRequests });
    assert.deepEqual(errors, []);
    console.log(`${prefix}: 10 colorways, body/insert isolation, decals, neutral materials PASS; silhouette mismatch ${coverage.mismatchFraction}`);
    await page.close();
  }
  for (const id of ['sobral_worker', 'sobral_scan_strassenbau', 'sobral_scan_qrux']) {
    const page = await openViewer(browser, id);
    assert.equal(await page.evaluate(() => window.appViewer.materialGroups.has('vest_body_fixed')), false);
    assert(await page.evaluate(() => window.appViewer.productMeshes.length > 0));
    await page.close();
    console.log(`${id}: unchanged-product smoke PASS`);
  }
  fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2) + '\n');
} finally {
  await browser.close();
}
