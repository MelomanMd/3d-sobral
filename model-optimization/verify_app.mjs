#!/usr/bin/env node
/** Real-app checks via an isolated Vite server; never edits active product files. */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import puppeteer from 'puppeteer';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const job = JSON.parse(await fs.readFile(process.argv[2], 'utf8'));
const out = path.resolve(job.directory);
const productId = job.config.product_id;
const prefix = '/__model_optimization__/';
const files = new Map([
  ['baseline.glb', job.source], ['candidate.glb', job.candidate],
  ...Object.entries(job.output_maps).map(([key, value]) => [`maps/${key}.png`, value]),
  ...Object.entries(job.output_colorways || {}).flatMap(([control, palette]) => Object.entries(palette).map(([hex, file]) => [`colorways/${control}-${hex.slice(1)}.webp`, file])),
]);
const colorwayOverrides = Object.fromEntries(Object.entries(job.output_colorways || {}).map(([control, palette]) => [control,
  Object.fromEntries(Object.keys(palette).map(hex => [hex, { desktop: `${prefix}colorways/${control}-${hex.slice(1)}.webp`, mobile: `${prefix}colorways/${control}-${hex.slice(1)}.webp` }]))]));
const patch = `\n// Isolated optimization validator override, not production code.\n{
 const p = DEFAULT_PRODUCTS.find(p => p.id === ${JSON.stringify(productId)});
 if (!p) throw new Error('Optimization product missing');
 const candidate = new URLSearchParams(window.location.search).get('optimizationCandidate') === '1';
 p.modelUrl = p.mobileModelUrl = ${JSON.stringify(prefix)} + (candidate ? 'candidate.glb' : 'baseline.glb');
 if (candidate && p.fabricMask) p.fabricMask = { ...p.fabricMask, ...${JSON.stringify(Object.fromEntries(Object.keys(job.output_maps).map(k => [k, `${prefix}maps/${k}.png`])))} };
 if (candidate) {
   const overrides = ${JSON.stringify(colorwayOverrides)};
   p.materialColorways = { ...p.materialColorways };
   for (const [control, palette] of Object.entries(overrides)) p.materialColorways[control] = { ...p.materialColorways[control], ...palette };
 }
}\n`;
let browser;
let server;
try {
  server = await createServer({
    root, configFile: false, logLevel: 'warn',
    plugins: [{
      name: 'isolated-model-optimization', enforce: 'pre',
      transform(code, id) {
        if (id.split('?')[0] === path.join(root, 'src/core/products.js')) return code + patch;
      },
      configureServer(vite) {
        vite.middlewares.use(prefix, async (req, res) => {
          try {
            const key = decodeURIComponent(new URL(req.url, 'http://localhost').pathname).replace(/^\//, '');
            const file = files.get(key);
            if (!file) { res.statusCode = 404; res.end(); return; }
            res.setHeader('Content-Type', file.endsWith('.glb') ? 'model/gltf-binary' : file.endsWith('.webp') ? 'image/webp' : 'image/png');
            res.end(await fs.readFile(file));
          } catch (error) { res.statusCode = 500; res.end(String(error)); }
        });
      },
    }],
    server: { host: '127.0.0.1', port: 0 },
  });
  await server.listen();
  const port = server.httpServer.address().port;
  browser = await puppeteer.launch({
    ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}),
    headless: true, args: ['--no-sandbox', '--enable-webgl', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
  });
  const results = {};
  let matchedCameras;
  for (const candidate of [false, true]) {
    const label = candidate ? 'candidate' : 'baseline';
    const dir = path.join(out, label);
    await fs.mkdir(dir, { recursive: true });
    const context = await browser.createBrowserContext();
    try {
      const page = await context.newPage();
      const mobile = job.variant === 'mobile';
      await page.setViewport(mobile ? { width: 390, height: 844, isMobile: true, hasTouch: true } : { width: 1280, height: 1000 });
      const errors = [], responses = [];
      page.on('pageerror', e => errors.push(e.message));
      page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
      page.on('response', r => { if (r.url().includes(prefix)) responses.push({ url: r.url(), status: r.status() }); });
      page.on('requestfailed', req => { if (req.url().includes(prefix)) errors.push(req.failure()?.errorText || 'asset request failed'); });
      await page.goto(`http://127.0.0.1:${port}/?product=${encodeURIComponent(productId)}&optimizationCandidate=${Number(candidate)}`, { waitUntil: 'networkidle0', timeout: 120000 });
      await page.waitForFunction(expected => {
        const v = window.appViewer;
        return v?.loadedModelUrl?.endsWith(expected) && v.productMeshes?.length && !v.isModelLoading;
      }, { timeout: 120000 }, `${label}.glb`);
      const metrics = await page.evaluate(async () => {
        const v = window.appViewer;
        const meshes = v.productMeshes;
        const box = (await import('/node_modules/three/build/three.module.js')).Box3;
        const bounds = new box();
        for (const mesh of meshes) bounds.expandByObject(mesh);
        const uploads = new Set();
        let decodedGeometryBytes = 0;
        for (const mesh of meshes) for (const attribute of [mesh.geometry.index, ...Object.values(mesh.geometry.attributes)].filter(Boolean)) {
          const upload = attribute.isInterleavedBufferAttribute ? attribute.data : attribute;
          if (!uploads.has(upload)) { uploads.add(upload); decodedGeometryBytes += upload.array.byteLength; }
        }
        const images = new Set();
        for (const mesh of meshes) for (const m of (Array.isArray(mesh.material) ? mesh.material : [mesh.material])) {
          for (const key of ['map', 'normalMap', 'roughnessMap', 'metalnessMap']) if (m[key]) images.add(m[key]);
        }
        const textureInfo = [...images].map(t => ({ width: t.image?.width, height: t.image?.height }));
        return {
          meshes: meshes.map(m => ({ name: m.name, triangles: (m.geometry.index?.count || m.geometry.attributes.position.count) / 3,
            vertices: m.geometry.attributes.position.count, attributes: Object.keys(m.geometry.attributes).sort(),
            normal: !!m.material.normalMap })),
          bounds: { min: bounds.min.toArray(), max: bounds.max.toArray() },
          embeddedTextures: textureInfo, decodedGeometryBytes,
        };
      });
      if (job.expected_counts) for (const key of ['triangles', 'vertices']) {
        assert.equal(metrics.meshes.reduce((n, m) => n + m[key], 0), job.expected_counts[label][key], `${label}: decoded ${key} mismatch`);
      }
      const cameras = {};
      for (const view of ['front', 'back', 'left', 'closeup']) {
        const capture = await page.evaluate(async ({ view, camera }) => {
          const THREE = await import('/node_modules/three/build/three.module.js');
          const v = window.appViewer;
          v.setView(view === 'closeup' ? 'front' : view, false);
          if (camera) {
            v.camera.position.fromArray(camera.position);
            v.camera.quaternion.fromArray(camera.quaternion);
            v.controls.target.fromArray(camera.target);
            v.camera.zoom = camera.zoom;
            v.camera.updateProjectionMatrix();
            v.controls.update();
          } else if (view === 'closeup') {
            v.camera.position.lerp(v.controls.target, 0.45);
            v.controls.update();
          }
          v.renderer.render(v.scene, v.camera);
          const png = v.renderer.domElement.toDataURL();
          const materials = new Map(v.productMeshes.map(m => [m, m.material]));
          const grayMaterials = [];
          let gray, geometry, silhouette;
          try {
            for (const [mesh, original] of materials) {
              const makeGray = material => {
                const m = material.clone();
                m.color.set(0x808080); m.map = null; m.metalness = 0; m.roughness = 0.65;
                m.roughnessMap = m.metalnessMap = m.aoMap = m.emissiveMap = null;
                m.emissive?.set(0); m.onBeforeCompile = () => {};
                m.customProgramCacheKey = () => 'optimization-neutral-gray';
                grayMaterials.push(m); return m;
              };
              mesh.material = Array.isArray(original) ? original.map(makeGray) : makeGray(original);
            }
            v.renderer.render(v.scene, v.camera);
            gray = v.renderer.domElement.toDataURL();
            for (const m of grayMaterials) { m.normalMap = null; m.needsUpdate = true; }
            v.renderer.render(v.scene, v.camera);
            geometry = v.renderer.domElement.toDataURL();
          } finally {
            for (const [mesh, material] of materials) mesh.material = material;
            grayMaterials.forEach(m => m.dispose());
          }
          const hidden = [], productMeshes = new Set(v.productMeshes);
          const previousOverride = v.scene.overrideMaterial, previousBackground = v.scene.background;
          const previousClear = v.renderer.getClearColor(new THREE.Color()), previousAlpha = v.renderer.getClearAlpha();
          const white = new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide });
          try {
            v.scene.traverse(o => { if (o.isMesh && !productMeshes.has(o) && o.visible) { hidden.push(o); o.visible = false; } });
            v.scene.overrideMaterial = white; v.scene.background = null; v.renderer.setClearColor(0, 0);
            v.renderer.render(v.scene, v.camera);
            silhouette = v.renderer.domElement.toDataURL();
          } finally {
            hidden.forEach(o => { o.visible = true; });
            v.scene.overrideMaterial = previousOverride; v.scene.background = previousBackground;
            v.renderer.setClearColor(previousClear, previousAlpha); white.dispose();
          }
          return { png, gray, geometry, silhouette, camera: { position: v.camera.position.toArray(), quaternion: v.camera.quaternion.toArray(), target: v.controls.target.toArray(), zoom: v.camera.zoom } };
        }, { view, camera: matchedCameras?.[view] });
        cameras[view] = capture.camera;
        for (const [suffix, data] of [['', capture.png], ['-gray', capture.gray], ['-geometry', capture.geometry], ['-silhouette', capture.silhouette]]) {
          await fs.writeFile(path.join(dir, `${view}${suffix}.png`), Buffer.from(data.split(',')[1], 'base64'));
        }
      }
      if (!candidate) matchedCameras = cameras;
      const customization = await page.evaluate(async () => {
        const v = window.appViewer, state = v.getState();
        v.setView('front', false);
        const saved = { ...state.colors };
        const all = [...new Set([...v.materialGroups.values()].flatMap(s => [...s]))];
        const fingerprint = m => JSON.stringify({ color: m.color?.getHex(), map: m.map?.uuid, tint: m.userData.sobralZones?.sobralTint.value.getHex(),
          tint2: m.userData.sobralZones?.sobralTint2.value.getHex(), legacy: m.userData.sobralMask?.sobralTint?.value?.getHex() });
        const render = () => { v.renderer.render(v.scene, v.camera); return v.renderer.domElement.toDataURL(); };
        const controls = [];
        for (const control of v.getColorControls()) {
          v.updateMaterialColor(saved);
          const targets = new Set(control.roles.flatMap(r => [...(v.materialGroups.get(r) || [])]));
          const before = new Map(all.map(m => [m, fingerprint(m)]));
          const fixed = control.roles.every(r => state.activeProduct.preserveTextureRoles?.includes(r));
          const palette = state.activeProduct.materialColorways?.[control.id];
          if (palette && Object.keys(palette).length) {
            const originalMaps = new Map([...targets].map(m => [m, m.map]));
            const colorways = [];
            for (const [hex, value] of Object.entries(palette)) {
              const url = window.matchMedia('(max-width: 860px)').matches ? value.mobile : value.desktop;
              v.updateMaterialColor({ ...saved, [control.id]: hex });
              const deadline = performance.now() + 20000;
              while (![...targets].every(m => m.map && (url ? m.map.name === url : m.map === originalMaps.get(m)))) {
                if (performance.now() > deadline) throw Error(`Colorway texture failed: ${control.id} ${hex}`);
                await new Promise(r => setTimeout(r, 30));
              }
              colorways.push({ hex, mapped: [...targets].every(m => m.map && m.color.getHex() === 0xffffff), image: render() });
            }
            const independent = all.every(m => targets.has(m) || fingerprint(m) === before.get(m));
            controls.push({ id: control.id, targetCount: targets.size, fixed, redWorks: colorways.every(c => c.mapped),
              blueWorks: colorways.every(c => c.mapped), independent,
              pixelsChange: new Set(colorways.map(c => c.image)).size > 1,
              colorways: colorways.map(({ image, ...check }) => check) });
            v.updateMaterialColor(saved);
            const defaultValue = palette[(saved[control.id] || state.activeProduct.colors[control.id]).toLowerCase()];
            const defaultUrl = window.matchMedia('(max-width: 860px)').matches ? defaultValue.mobile : defaultValue.desktop;
            const deadline = performance.now() + 20000;
            while (![...targets].every(m => m.map && (defaultUrl ? m.map.name === defaultUrl : m.map === originalMaps.get(m)))) {
              if (performance.now() > deadline) throw Error('Default texture restoration failed');
              await new Promise(r => setTimeout(r, 30));
            }
            continue;
          }
          v.updateMaterialColor({ ...saved, [control.id]: '#ff0000' });
          const red = render();
          const redWorks = [...targets].every(m => fixed || m.color.getHex() === 0xff0000 || m.userData.sobralZones?.sobralTint.value.getHex() === 0xff0000);
          const independent = all.every(m => targets.has(m) || fingerprint(m) === before.get(m));
          v.updateMaterialColor({ ...saved, [control.id]: '#0000ff' });
          const blue = render();
          const blueWorks = [...targets].every(m => fixed || m.color.getHex() === 0x0000ff || m.userData.sobralZones?.sobralTint.value.getHex() === 0x0000ff);
          controls.push({ id: control.id, targetCount: targets.size, fixed, redWorks, blueWorks, independent, pixelsChange: red !== blue });
          v.updateMaterialColor(saved);
        }
        const canvas = document.createElement('canvas'); canvas.width = 256; canvas.height = 128;
        const ctx = canvas.getContext('2d'); ctx.fillStyle = '#ffcc00'; ctx.fillRect(0, 0, 256, 128); ctx.fillStyle = 'black'; ctx.font = 'bold 64px sans-serif'; ctx.fillText('TEST', 24, 84);
        const src = canvas.toDataURL();
        await v.updateDecals({ ...state, texts: [], logos: [{ id: 'optimization-logo-test', visible: true, src,
          zone: 'chest_left', scale: 0.5, rotation: 0, offsetX: 0, offsetY: 0, targetArticle: 'primary' }] });
        const logo = v.decalGroup.children.find(o => o.userData.id === 'optimization-logo-test');
        const triangles = logo ? (logo.geometry.index?.count || logo.geometry.attributes.position.count) / 3 : 0;
        const logoImage = render();
        // Ensure decoded base color is a CanvasImageSource for existing compositor paths.
        let canvasCompatible = true;
        try { for (const mesh of v.productMeshes) if (mesh.material.map?.image) ctx.drawImage(mesh.material.map.image, 0, 0, 16, 16); }
        catch { canvasCompatible = false; }
        await v.updateDecals();
        return { controls, logoTriangles: triangles, logoImage, canvasCompatible };
      });
      await fs.writeFile(path.join(dir, 'logo.png'), Buffer.from(customization.logoImage.split(',')[1], 'base64'));
      delete customization.logoImage;
      assert.ok(customization.controls.length, `${label}: no color controls`);
      for (const c of customization.controls) {
        assert.ok(c.targetCount && c.redWorks && c.blueWorks && c.independent && (c.fixed || c.pixelsChange), `${label}: color regression ${JSON.stringify(c)}`);
      }
      assert.ok(customization.logoTriangles > 0, `${label}: projected logo geometry missing`);
      assert.ok(customization.canvasCompatible, `${label}: base color not canvas-compatible`);
      assert.ok(responses.some(r => r.url.endsWith(`${label}.glb`) && r.status === 200), 'Expected variant was not fetched');
      assert.ok(responses.every(r => r.status === 200), 'Asset HTTP failure');
      assert.deepEqual(errors, [], `${label}: browser/decoder/shader errors`);
      results[label] = { ...metrics, customization, responses, cameras, errors };
    } finally { await context.close(); }
  }
  const before = results.baseline, after = results.candidate;
  assert.deepEqual(after.meshes.map(m => m.name).sort(), before.meshes.map(m => m.name).sort(), 'Runtime mesh regions changed');
  for (const mesh of before.meshes) {
    const next = after.meshes.find(m => m.name === mesh.name);
    assert.ok(!mesh.normal || next.normal, `${mesh.name}: normal binding lost`);
    for (const attribute of mesh.attributes) assert.ok(next.attributes.includes(attribute), `${mesh.name}: attribute ${attribute} lost`);
  }
  const span = Math.max(...before.bounds.max.map((n, i) => n - before.bounds.min[i]));
  for (const end of ['min', 'max']) for (let i = 0; i < 3; i++) assert.ok(Math.abs(after.bounds[end][i] - before.bounds[end][i]) <= span * 0.02, 'Runtime bounds drift exceeds 2%');
  const metricPage = await browser.newPage();
  const comparisons = {};
  try {
    for (const view of ['front', 'back', 'left', 'closeup']) {
      const inputs = {};
      for (const label of ['baseline', 'candidate']) for (const suffix of ['', '-gray', '-silhouette']) {
        inputs[label + suffix] = (await fs.readFile(path.join(out, label, `${view}${suffix}.png`))).toString('base64');
      }
      comparisons[view] = await metricPage.evaluate(async inputs => {
        const images = {};
        let width, height;
        for (const [key, value] of Object.entries(inputs)) {
          const image = new Image(); image.src = 'data:image/png;base64,' + value; await image.decode();
          const canvas = document.createElement('canvas'); canvas.width = image.width; canvas.height = image.height;
          if (width && (width !== image.width || height !== image.height)) throw Error('Matched-view dimensions differ');
          width = image.width; height = image.height;
          const ctx = canvas.getContext('2d'); ctx.drawImage(image, 0, 0); images[key] = ctx.getImageData(0, 0, width, height).data;
        }
        let union = 0, intersection = 0, colorError = 0, grayError = 0;
        for (let i = 0; i < width * height * 4; i += 4) {
          const a = images['baseline-silhouette'][i + 3] > 127, b = images['candidate-silhouette'][i + 3] > 127;
          if (a && b) intersection++;
          if (!a && !b) continue;
          union++;
          for (let c = 0; c < 3; c++) {
            colorError += Math.abs(images.baseline[i + c] - images.candidate[i + c]);
            grayError += Math.abs(images['baseline-gray'][i + c] - images['candidate-gray'][i + c]);
          }
        }
        if (!union) throw Error('Empty foreground in matched comparison');
        return { silhouetteIoU: intersection / union, foregroundMAE255: colorError / (union * 3), grayForegroundMAE255: grayError / (union * 3), foregroundPixels: union };
      }, inputs);
    }
  } finally { await metricPage.close(); }
  const report = { browser: await browser.version(), variant: job.variant, results, comparisons, visualAcceptance: 'pending',
    limitations: ['Matched views and real color/logo checks are automated; visual fidelity and logo anchor drift require human review. No performance or memory budget has been certified.'] };
  await fs.writeFile(path.join(out, 'browser-report.json'), JSON.stringify(report, null, 2));
  const rows = ['front', 'back', 'left', 'closeup', 'front-gray', 'back-gray', 'left-gray', 'closeup-gray', 'front-geometry', 'back-geometry', 'closeup-geometry', 'logo'].map(view => `<h2>${view}</h2><div><figure><img src="baseline/${view}.png"><figcaption>Baseline</figcaption></figure><figure><img src="candidate/${view}.png"><figcaption>Candidate</figcaption></figure></div>`).join('');
  await fs.writeFile(path.join(out, 'compare.html'), `<!doctype html><meta charset="utf-8"><title>Optimization comparison</title><style>body{background:#222;color:white;font-family:sans-serif}div{display:flex}figure{margin:8px;width:48%}img{width:100%}</style><h1>${job.id}</h1><p>Visual approval pending. Reference: ${job.config.source_kind}.</p>${rows}`);
  console.log(`PASS: ${job.id}: actual-app decoding, regions, color independence, logo projection and canvas compatibility.`);
} finally {
  if (browser) await browser.close();
  if (server) await server.close();
}
