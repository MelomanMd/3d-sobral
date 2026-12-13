// Actual-app QRUX regression: cleaned hand geometry must not lose striped textures.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const out = process.env.ARTIFACT_DIR || path.join(root, 'model-sources/optimization-runs/qrux-active-hands-check');
await fs.mkdir(out, { recursive: true });
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const browser = await puppeteer.launch({ headless: true,
  ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}) });
const results = [];
try {
  for (const mobile of [false, true]) {
    const context = await browser.createBrowserContext();
    try {
      const page = await context.newPage();
      await page.setViewport(mobile ? { width: 390, height: 844, isMobile: true, hasTouch: true } : { width: 1440, height: 1100 });
      const filename = mobile ? 'sobral-scan-qrux-mobile-clean-hands.glb' : 'sobral-scan-qrux-clean-hands-helmet-trim.glb';
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      const modelResponse = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/' + filename));
      await page.goto(new URL('?product=sobral_scan_qrux', process.env.BASE_URL || 'http://localhost:5173/').href, { waitUntil: 'networkidle0' });
      const response = await modelResponse;
      assert.equal(response.status(), 200);
      assert.equal(hash(await response.buffer()), hash(await fs.readFile(path.join(root, 'public/models', filename))));
      await page.waitForFunction(() => window.appViewer?.loadedModelUrl?.includes('qrux-clean-hands') && !window.appViewer.isModelLoading, { timeout: 60000 });
      const initial = await page.evaluate(() => {
        const v = window.appViewer;
        const jacket = [...v.materialGroups.get('fabric_primary')][0];
        window.__qruxOriginalMap = jacket.map;
        window.__qruxTrouserMaps = [...v.materialGroups.get('trousers')].map(m => m.map);
        const trousersPreserved = [...v.materialGroups.get('trousers')].every(m => m.map && m.color.getHexString() === 'ffffff');
        const protectedColors = Object.fromEntries([...v.materialGroups].filter(([r]) => r !== 'fabric_primary').map(([r, materials]) => [r, [...materials].map(m => m.color.getHexString())]));
        return { map: !!jacket.map, dimensions: [jacket.map?.image?.width, jacket.map?.image?.height], color: jacket.color.getHexString(),
          trousersPreserved, trousersTextureNames: [...v.materialGroups.get('trousers')].map(m => m.map?.name),
          names: v.productMeshes.map(m => m.name), controls: v.getColorControls().map(c => c.id), protectedColors };
      });
      assert.ok(initial.map && initial.dimensions.every(n => n > 0));
      assert.equal(initial.color, 'ffffff', 'do not tint away embedded gray stripes');
      assert.ok(initial.trousersPreserved, 'original trouser stripes and dark panels must retain their texture');
      assert.ok(initial.trousersTextureNames.every(name => name?.includes(`qrux-beaqon-trousers-clean${mobile ? '-mobile' : ''}.webp`)),
        'corrected Beaqon texture must replace the uncleaned scan albedo');
      assert.ok(await page.evaluate(() => {
        const v = window.appViewer;
        v.updateMaterialColor({ ...v.getState().colors, trousers: '#ff0000' });
        const intact = [...v.materialGroups.get('trousers')].every((m, i) => m.map === window.__qruxTrouserMaps[i] && m.color.getHexString() === 'ffffff');
        v.updateMaterialColor(v.getState().colors);
        return intact;
      }), 'trouser color updates must not erase original-design panels');
      assert.ok(initial.names.includes('Worker_torso') && initial.names.includes('Worker_fabric_primary'));
      const colorways = [];
      for (const [hex, name] of [['#EDF801', 'yellow-black'], ['#FD062B', 'red-black'], ['#FE5500', 'orange-navy'], ['#E4F21C', null]]) {
        await page.$eval(`.figma-square-swatch[data-zone="primary"][data-hex="${hex}"]`, el => el.click());
        await page.waitForNetworkIdle();
        const state = await page.evaluate(name => {
          const v = window.appViewer, material = [...v.materialGroups.get('fabric_primary')][0];
          return { map: !!material.map, color: material.color.getHexString(), mapName: material.map?.name,
            originalRestored: material.map === window.__qruxOriginalMap,
            trousersPreserved: [...v.materialGroups.get('trousers')].every((m, i) => m.map && m.map === window.__qruxTrouserMaps[i] && m.color.getHexString() === 'ffffff'),
            protectedColors: Object.fromEntries([...v.materialGroups].filter(([r]) => r !== 'fabric_primary').map(([r, materials]) => [r, [...materials].map(m => m.color.getHexString())])) };
        }, name);
        assert.ok(state.map); assert.equal(state.color, 'ffffff');
        assert.ok(state.trousersPreserved, 'jacket colorway must not replace the trousers texture');
        assert.deepEqual(state.protectedColors, initial.protectedColors);
        if (name) assert.ok(state.mapName.includes(`qrux-${name}${mobile ? '-mobile' : ''}.jpg`), state.mapName);
        else assert.ok(state.originalRestored, 'default striped texture restored');
        colorways.push({ hex, ...state });
      }
      // The inner shirt remains independently editable; its changes must not replace the jacket map.
      // Sioen WELLIT colours (the torso material has no texture: plain tint).
      await page.$eval('.figma-square-swatch[data-zone="torso"][data-hex="#FE0222"]', el => el.click());
      await page.waitForFunction(() => [...window.appViewer.materialGroups.get('torso')].every(m => m.color.r > m.color.g * 4), { timeout: 20000 });
      assert.ok(await page.evaluate(() => {
        const v = window.appViewer;
        return [...v.materialGroups.get('torso')].every(m => m.color.r > m.color.g * 4 && m.color.r > m.color.b * 4) &&
          [...v.materialGroups.get('fabric_primary')].every(m => m.map === window.__qruxOriginalMap && m.color.getHexString() === 'ffffff');
      }));
      await page.$eval('.figma-square-swatch[data-zone="torso"][data-hex="#F6F301"]', el => el.click());
      const trouserColorways = [];
      for (const [hex, name] of [['#EDF801', 'yellow-black'], ['#FD062B', 'red-black'], ['#FE5500', 'orange-navy'], ['#E4F21C', 'clean']]) {
        await page.$eval(`.figma-square-swatch[data-zone="trousers"][data-hex="${hex}"]`, el => el.click());
        const expected = `qrux-beaqon-trousers-${name}${mobile ? '-mobile' : ''}.webp`;
        await page.waitForFunction(expected => [...window.appViewer.materialGroups.get('trousers')].every(m => m.map?.name.includes(expected)), { timeout: 20000 }, expected);
        const check = await page.evaluate(() => {
          const v = window.appViewer;
          return { mapName: [...v.materialGroups.get('trousers')][0].map.name,
            jacketUnchanged: [...v.materialGroups.get('fabric_primary')].every(m => m.map === window.__qruxOriginalMap),
            whiteTint: [...v.materialGroups.get('trousers')].every(m => m.color.getHexString() === 'ffffff') };
        });
        assert.ok(check.jacketUnchanged && check.whiteTint, 'trouser swatches must retain texture and leave the jacket alone');
        const image = await page.evaluate(() => window.appViewer.captureAngle('front', 1000, 1000));
        await fs.writeFile(path.join(out, `${mobile ? 'mobile' : 'desktop'}-trousers-${name}.png`), Buffer.from(image.split(',')[1], 'base64'));
        trouserColorways.push({ hex, ...check });
      }
      const png = await page.evaluate(() => window.appViewer.captureAngle('front', 1000, 1000));
      await fs.writeFile(path.join(out, `${mobile ? 'mobile' : 'desktop'}-front.png`), Buffer.from(png.split(',')[1], 'base64'));
      await page.screenshot({ path: path.join(out, `${mobile ? 'mobile' : 'desktop'}-ui.png`) });
      assert.deepEqual(errors, []);
      results.push({ mobile, filename, initial, colorways, trouserColorways, errors });
      console.log(`PASS ${mobile ? 'mobile' : 'desktop'}: cleaned QRUX fetched; embedded stripes, all colorways and independent shirt preserved`);
    } finally { await context.close(); }
  }
  await fs.writeFile(path.join(out, 'report.json'), JSON.stringify(results, null, 2));
} finally { await browser.close(); }
