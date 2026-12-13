// Visual audit of the figure ("doll") products in the running local app.
//
// For each product it renders textured views and a part map (cap, head, jacket,
// inner top, hands, trousers, boots in flat label colours, no anti-aliasing) and
// measures, per view:
//   specks  - small islands of one part inside another (torn edges, stray
//             fragments, parts poking through where they should not),
//   holes   - small background islands inside the silhouette (missing faces),
//   flicker - pixels whose part changes with depth precision (coplanar overlap /
//             z-fighting between parts).
// A contact sheet per product puts the views next to the shop photos of the
// worn items (model-optimization/doll-audit.json), so nothing of the real
// garments is lost unnoticed.
//
//   node model-optimization/doll_audit.mjs [--models a,b] [--mobile] [--tint '#ff00ff' --tint-role helmet] [--views 'head*'] [--probe head90:200,250] [--hide '^Worker_boots_edge$'] [--bg '#00ff00'] [--views face,neck --size 540x810] [--swatches primary:#FE5500,torso:#FE3400] [--out dir]
// Needs Vite running (BASE_URL, default http://localhost:5173/). Writes only
// into model-sources/optimization-runs/ (ignored).
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');
const config = JSON.parse(await fs.readFile(path.join(here, 'doll-audit.json'), 'utf8'));
const arg = name => { const i = process.argv.indexOf(`--${name}`); return i > 0 ? process.argv[i + 1] : null; };
const mobile = process.argv.includes('--mobile');
const models = (arg('models') || Object.keys(config.models).join(',')).split(',');
const stamp = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '');
const out = path.resolve(arg('out') || path.join(root, 'model-sources/optimization-runs', `doll-audit-${stamp}${mobile ? '-mobile' : ''}`));
await fs.mkdir(out, { recursive: true });
const base = process.env.BASE_URL || 'http://localhost:5173/';

// Main shop photo of each worn item
async function itemPhotos(items) {
  const result = [];
  for (const [kind, sku] of Object.entries(items)) {
    const url = `https://sobral.ch/de/${sku}.html`;
    try {
      const html = await (await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0 (model audit)' } })).text();
      const image = html.match(/<meta[^>]+property="og:image"[^>]+content="([^"]+)"/)?.[1];
      const title = html.match(/<title>([^<]*)<\/title>/)?.[1]?.trim();
      result.push({ kind, url, image, title });
    } catch (e) {
      result.push({ kind, url, error: e.message });
    }
  }
  return result;
}

// Runs in the page
async function auditInPage({ W, H, tint, tintRole, only, bg, probe, hide }) {
  const v = window.appViewer;
  if (hide) v.productMeshes.forEach(m => { if (new RegExp(hide).test(m.name)) m.visible = false; });
  const threeUrl = performance.getEntriesByType('resource').map(e => e.name).find(n => /\/deps\/three\.js/.test(n));
  const THREE = await import(threeUrl);
  if (!(v.camera instanceof THREE.PerspectiveCamera)) throw new Error('three module instance mismatch');

  const LABELS = ['bg', 'cap', 'head', 'jacket', 'top', 'hands', 'trousers', 'boots', 'print', 'other'];
  const DISPLAY = { bg: [0, 0, 0], cap: [230, 25, 75], head: [255, 225, 25], jacket: [67, 99, 216], top: [60, 180, 75],
    hands: [245, 130, 49], trousers: [145, 30, 180], boots: [66, 212, 244], print: [150, 150, 150], other: [240, 50, 230] };
  const STEP = 20;
  const id = name => LABELS.indexOf(name);

  const meshes = v.productMeshes.filter(m => m.visible !== false);
  const figure = new THREE.Box3();
  meshes.forEach(m => figure.expandByObject(m));
  const fig = { min: figure.min.clone(), max: figure.max.clone(), size: figure.getSize(new THREE.Vector3()), center: figure.getCenter(new THREE.Vector3()) };
  const headY = fig.min.y + fig.size.y * 0.8;

  const labelOf = (mesh, mat) => {
    const n = mesh.name || '';
    const role = (mat?.userData?.sobralRole || mat?.name || '').toLowerCase();
    if (role === 'torso') return 'top';
    if (/helmet|^kask/i.test(n)) return 'cap';
    if (/boots/i.test(n)) return 'boots';
    if (/trousers/i.test(n)) return 'trousers';
    if (/logo/i.test(n)) return 'print';
    if (/hands/i.test(n) || /neutral.*_(patch|palm)$/i.test(n)) return 'hands';
    if (/fabric_primary|vest/i.test(n) || mesh.parent?.userData?.sobralDecalSurface) return 'jacket';
    if (/neutral/i.test(n)) return 'neutral';
    return 'other';
  };
  const segMaterial = (label, orig) => new THREE.MeshBasicMaterial({
    color: new THREE.Color().setRGB(id(label) * STEP / 255, 0, 0, THREE.LinearSRGBColorSpace),
    side: orig?.side ?? THREE.FrontSide,
    toneMapped: false,
    polygonOffset: !!orig?.polygonOffset,
    polygonOffsetFactor: orig?.polygonOffsetFactor || 0,
    polygonOffsetUnits: orig?.polygonOffsetUnits || 0
  });

  // Label meshes: copies of the product meshes; neutral ones split into head / hands by height
  const segGroup = new THREE.Group();
  const parts = {};
  for (const m of meshes) {
    m.updateWorldMatrix(true, false);
    const mats = Array.isArray(m.material) ? m.material : [m.material];
    const label = labelOf(m, mats[0]);
    const add = (geometry, lab) => {
      const material = Array.isArray(m.material) ? mats.map(x => segMaterial(lab, x)) : segMaterial(lab, mats[0]);
      const copy = new THREE.Mesh(geometry, material);
      copy.matrixAutoUpdate = false;
      copy.matrix.copy(m.matrixWorld);
      copy.renderOrder = m.renderOrder;
      segGroup.add(copy);
      const tris = (geometry.index ? geometry.index.count : geometry.attributes.position.count) / 3;
      parts[`${m.name} -> ${lab}`] = (parts[`${m.name} -> ${lab}`] || 0) + tris;
    };
    if (label !== 'neutral') { add(m.geometry, label); continue; }
    const g = m.geometry, pos = g.attributes.position, idx = g.index;
    if (!idx) { add(g, 'head'); continue; }
    const head = [], hands = [];
    const p = new THREE.Vector3();
    for (let i = 0; i < idx.count; i += 3) {
      let y = 0;
      for (let k = 0; k < 3; k++) { p.fromBufferAttribute(pos, idx.getX(i + k)).applyMatrix4(m.matrixWorld); y += p.y / 3; }
      (y > headY ? head : hands).push(idx.getX(i), idx.getX(i + 1), idx.getX(i + 2));
    }
    for (const [list, lab] of [[head, 'head'], [hands, 'hands']]) {
      if (!list.length) continue;
      const sub = g.clone();
      sub.setIndex(list);
      add(sub, lab);
    }
  }

  const fullH = fig.size.y * 1.08;
  const VIEWS = [
    { name: 'front', yaw: 0, pitch: 4, h: fullH, cy: fig.center.y },
    { name: 'back', yaw: 180, pitch: 4, h: fullH, cy: fig.center.y },
    { name: 'left', yaw: 90, pitch: 4, h: fullH, cy: fig.center.y },
    { name: 'right', yaw: -90, pitch: 4, h: fullH, cy: fig.center.y },
    { name: 'q3', yaw: 35, pitch: 14, h: fullH, cy: fig.center.y },
    { name: 'neck', yaw: 25, pitch: 8, h: fig.size.y * 0.36, cy: fig.max.y - fig.size.y * 0.19 },
    { name: 'face', yaw: 0, pitch: 4, h: fig.size.y * 0.2, cy: fig.max.y - fig.size.y * 0.12 },
    { name: 'neckBack', yaw: 205, pitch: 12, h: fig.size.y * 0.36, cy: fig.max.y - fig.size.y * 0.19 },
    { name: 'waist', yaw: 15, pitch: 6, h: fig.size.y * 0.34, cy: fig.min.y + fig.size.y * 0.5 },
    { name: 'waistBack', yaw: 195, pitch: 6, h: fig.size.y * 0.34, cy: fig.min.y + fig.size.y * 0.5 },
    { name: 'feet', yaw: 25, pitch: 10, h: fig.size.y * 0.26, cy: fig.min.y + fig.size.y * 0.11 }
  ];
  // Hands/cuffs close up (both sides, from front, outside and back) and the hood
  for (const [side, sx] of [['R', -1], ['L', 1]]) {
    for (const yaw of [0, sx * 90, 180, sx * 45]) VIEWS.push({ name: `hand${side}${yaw}`, yaw, pitch: 8, h: fig.size.y * 0.16, cy: fig.min.y + fig.size.y * 0.5, cx: sx * fig.size.y * 0.15 });
  }
  // Palm close-ups centred on each hand (the hands mesh, split at x = 0):
  // a ring every 45 degrees plus from below, for see-through and torn palms
  const handsMesh = v.productMeshes.find(m => m.name === 'Worker_neutral_hands');
  if (handsMesh) {
    const pos = handsMesh.geometry.attributes.position, p = new THREE.Vector3();
    for (const [side, sign] of [['R', -1], ['L', 1]]) {
      const box = new THREE.Box3();
      for (let i = 0; i < pos.count; i++) {
        p.fromBufferAttribute(pos, i).applyMatrix4(handsMesh.matrixWorld);
        if (Math.sign(p.x - fig.center.x) === sign) box.expandByPoint(p);
      }
      if (box.isEmpty()) continue;
      const c = box.getCenter(new THREE.Vector3()), hh = box.getSize(new THREE.Vector3()).y * 1.25;
      for (let yaw = 0; yaw < 360; yaw += 45) VIEWS.push({ name: `palm${side}${yaw}`, yaw, pitch: 5, h: hh, cy: c.y, cx: c.x - fig.center.x, cz: c.z - fig.center.z });
      VIEWS.push({ name: `palm${side}Low`, yaw: 180, pitch: -55, h: hh, cy: c.y, cx: c.x - fig.center.x, cz: c.z - fig.center.z });
    }
  }
  for (const yaw of [45, 90, 135, 180, 225, 270, 315]) VIEWS.push({ name: `hood${yaw}`, yaw, pitch: 25, h: fig.size.y * 0.22, cy: fig.max.y - fig.size.y * 0.2 });
  // Head ring: every 45 degrees plus two from below the brim
  const headH = fig.size.y * 0.26, ringY = fig.max.y - fig.size.y * 0.12;
  for (let yaw = 0; yaw < 360; yaw += 45) VIEWS.push({ name: `head${yaw}`, yaw, pitch: 6, h: headH, cy: ringY });
  for (const yaw of [0, 90, 180, 270]) VIEWS.push({ name: `headLow${yaw}`, yaw, pitch: -28, h: headH, cy: ringY });
  // Body ring for see-through holes
  for (let yaw = 0; yaw < 360; yaw += 45) VIEWS.push({ name: `body${yaw}`, yaw, pitch: 4, h: fullH, cy: fig.center.y });
  for (const yaw of [0, 90, 180, 270]) VIEWS.push({ name: `bodyLow${yaw}`, yaw, pitch: -22, h: fullH, cy: fig.center.y });
  for (const yaw of [45, 225]) VIEWS.push({ name: `bodyHigh${yaw}`, yaw, pitch: 35, h: fullH, cy: fig.center.y });
  if (only) VIEWS.splice(0, VIEWS.length, ...VIEWS.filter(view => only.some(o => view.name === o || (o.endsWith('*') && view.name.startsWith(o.slice(0, -1))))));
  const camFor = (view, nearFactor) => {
    const cam = v.camera.clone();
    cam.aspect = W / H;
    const dist = (view.h / 2) / Math.tan(THREE.MathUtils.degToRad(cam.fov / 2));
    const yaw = THREE.MathUtils.degToRad(view.yaw), pitch = THREE.MathUtils.degToRad(view.pitch);
    const target = new THREE.Vector3(fig.center.x + (view.cx || 0), view.cy, fig.center.z + (view.cz || 0));
    cam.position.set(target.x + dist * Math.sin(yaw) * Math.cos(pitch), target.y + dist * Math.sin(pitch), target.z + dist * Math.cos(yaw) * Math.cos(pitch));
    cam.near = dist * nearFactor;
    cam.far = dist * 3;
    cam.lookAt(target);
    cam.updateProjectionMatrix();
    return cam;
  };

  // --probe view:x,y lists what the pixel shows, nearest first
  if (probe) {
    const [name, xy] = probe.split(':');
    const [px, py] = xy.split(',').map(Number);
    const cam = camFor(VIEWS.find(view => view.name === name), 0.05);
    cam.updateMatrixWorld(true);
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(px / W * 2 - 1, 1 - py / H * 2), cam);
    return { probe: ray.intersectObjects(v.productMeshes, false).slice(0, 5).map(h => ({ mesh: h.object.name, material: h.object.material.name, role: h.object.material.userData?.sobralRole, face: h.faceIndex, point: h.point.toArray().map(x => +x.toFixed(3)), local: h.object.worldToLocal(h.point.clone()).toArray().map(x => +x.toFixed(3)) })) };
  }
  const r = v.renderer;
  const oldSize = r.getSize(new THREE.Vector2());
  const oldRatio = r.getPixelRatio();
  r.setPixelRatio(1);
  r.setSize(W, H, false);

  // Optional: paint the recolourable top in a signal colour, so stray top fragments stand out
  const tinted = tint ? [...(v.materialGroups.get(tintRole) || [])].map(m => [m, m.color.clone()]) : [];
  tinted.forEach(([m]) => m.color.set(tint).multiplyScalar(m.userData.sobralShadeGain || 1));
  const oldBackground = v.scene.background;
  if (bg) v.scene.background = new THREE.Color(bg);
  const textured = VIEWS.map(view => {
    r.render(v.scene, camFor(view, 0.05));
    return r.domElement.toDataURL('image/jpeg', 0.88);
  });
  tinted.forEach(([m, c]) => m.color.copy(c));
  v.scene.background = oldBackground;

  // Part map scene: only the label meshes, no anti-aliasing
  const segScene = new THREE.Scene();
  segScene.add(segGroup);
  const target = new THREE.WebGLRenderTarget(W, H, { samples: 0 });
  const oldClear = r.getClearColor(new THREE.Color()), oldAlpha = r.getClearAlpha();
  r.setClearColor(0x000000, 1);
  const renderLabels = cam => {
    r.setRenderTarget(target);
    r.clear();
    r.render(segScene, cam);
    const buf = new Uint8Array(W * H * 4);
    r.readRenderTargetPixels(target, 0, 0, W, H, buf);
    r.setRenderTarget(null);
    const labels = new Uint8Array(W * H);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      labels[(H - 1 - y) * W + x] = Math.min(LABELS.length - 1, Math.round(buf[(y * W + x) * 4] / STEP));
    }
    return labels;
  };

  const components = (labels, test) => {
    const seen = new Uint8Array(W * H), list = [];
    const stack = new Int32Array(W * H);
    for (let s = 0; s < W * H; s++) {
      if (seen[s] || !test(labels[s])) continue;
      const lab = labels[s];
      let top = 0, area = 0, x0 = W, y0 = H, x1 = 0, y1 = 0, border = false;
      const around = new Map();
      stack[top++] = s; seen[s] = 1;
      while (top) {
        const q = stack[--top], x = q % W, y = (q / W) | 0;
        area++; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        if (x === 0 || y === 0 || x === W - 1 || y === H - 1) border = true;
        for (const n of [x > 0 ? q - 1 : -1, x < W - 1 ? q + 1 : -1, y > 0 ? q - W : -1, y < H - 1 ? q + W : -1]) {
          if (n < 0) continue;
          if (labels[n] === lab) { if (!seen[n]) { seen[n] = 1; stack[top++] = n; } } else around.set(labels[n], (around.get(labels[n]) || 0) + 1);
        }
      }
      const inside = [...around.entries()].sort((a, b) => b[1] - a[1])[0]?.[0];
      list.push({ label: LABELS[lab], area, box: [x0, y0, x1, y1], border, inside: inside === undefined ? null : LABELS[inside] });
    }
    return list;
  };

  const views = VIEWS.map((view, i) => {
    const labels = renderLabels(camFor(view, 0.05));
    const labels2 = renderLabels(camFor(view, 0.6));
    let figurePx = 0;
    const counts = {};
    for (const l of labels) if (l) { figurePx++; counts[LABELS[l]] = (counts[LABELS[l]] || 0) + 1; }
    const minArea = Math.max(25, figurePx * 0.0004);
    const parts = components(labels, l => l !== 0);
    const specks = parts.filter(c => c.area < minArea && c.inside && c.inside !== 'bg' && c.area >= 3);
    const holes = components(labels, l => l === 0).filter(c => !c.border && c.area < figurePx * 0.002);
    const flicker = {};
    const flickerPx = [];
    for (let p = 0; p < W * H; p++) {
      if (labels[p] !== labels2[p] && labels[p] && labels2[p]) {
        const key = [LABELS[labels[p]], LABELS[labels2[p]]].sort().join('/');
        flicker[key] = (flicker[key] || 0) + 1;
        flickerPx.push(p);
      }
    }
    // Display image: part colours, flicker white, boxes around specks (yellow) and holes (red)
    const canvas = document.createElement('canvas');
    canvas.width = W; canvas.height = H;
    const ctx = canvas.getContext('2d');
    const img = ctx.createImageData(W, H);
    for (let p = 0; p < W * H; p++) {
      const c = DISPLAY[LABELS[labels[p]]];
      img.data.set([c[0], c[1], c[2], 255], p * 4);
    }
    for (const p of flickerPx) img.data.set([255, 255, 255, 255], p * 4);
    ctx.putImageData(img, 0, 0);
    ctx.lineWidth = 2;
    for (const [list, color] of [[specks, '#ffff00'], [holes, '#ff0000']]) {
      ctx.strokeStyle = color;
      for (const c of list) ctx.strokeRect(c.box[0] - 3, c.box[1] - 3, c.box[2] - c.box[0] + 7, c.box[3] - c.box[1] + 7);
    }
    return {
      name: view.name,
      textured: textured[i],
      seg: canvas.toDataURL('image/png'),
      figurePx,
      counts,
      specks: specks.map(({ label, area, inside, box }) => ({ label, area, inside, box })),
      holes: holes.map(({ area, box }) => ({ area, box })),
      flicker
    };
  });

  target.dispose();
  r.setClearColor(oldClear, oldAlpha);
  r.setPixelRatio(oldRatio);
  r.setSize(oldSize.x, oldSize.y, false);
  return { model: v.loadedModelUrl, parts, views, display: DISPLAY };
}

function sheetHtml(id, result, photos, width = 292) {
  const legend = Object.entries(result.display).filter(([k]) => k !== 'bg')
    .map(([k, c]) => `<span style="background:rgb(${c});color:#000;padding:2px 6px;margin-right:4px">${k}</span>`).join('');
  const cell = (src, label) => `<figure><img src="${src}"><figcaption>${label}</figcaption></figure>`;
  const stats = view => `${view.name}: specks ${view.specks.length}, holes ${view.holes.length}, flicker ${Object.values(view.flicker).reduce((a, b) => a + b, 0)}px`;
  return `<!doctype html><html><head><style>
    body{margin:0;background:#222;color:#eee;font:13px system-ui;padding:10px}
    .row{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:6px;width:1500px} figure{margin:0} figcaption{font-size:11px;color:#bbb}
    .row img{width:${width}px;height:${Math.round(width * 1.5)}px;object-fit:contain;background:#111;display:block}
    .photos img{width:200px;height:240px;object-fit:contain;background:#fff}
  </style></head><body>
    <div><b>${id}</b> · ${result.model} · ${legend} · white = flicker, yellow box = speck, red box = hole</div>
    <div class="row">${result.views.map(v => cell(v.textured, v.name)).join('')}</div>
    <div class="row">${result.views.map(v => cell(v.seg, stats(v))).join('')}</div>
    <div class="row photos">${photos.map(p => cell(p.image || '', `${p.kind}: ${p.title || p.error || ''}`)).join('')}</div>
  </body></html>`;
}

const browser = await puppeteer.launch({ headless: true, ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}) });
const report = {};
try {
  for (const id of models) {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.setViewport(mobile ? { width: 390, height: 844, isMobile: true, hasTouch: true } : { width: 1440, height: 1000 });
    await page.goto(new URL(`?product=${id}`, base).href, { waitUntil: 'networkidle0', timeout: 120000 });
    await page.waitForFunction(pid => {
      const v = window.appViewer, s = v?.getState?.();
      return s?.activeProduct?.id === pid && v.loadedModelUrl === s.activeProduct.modelUrl && !v.isModelLoading;
    }, { timeout: 120000 }, id);
    for (const pick of (arg('swatches') || '').split(',').filter(Boolean)) {
      const [zone, hex] = pick.split(':');
      await page.$eval(`.figma-square-swatch[data-zone="${zone}"][data-hex="${hex}"]`, el => el.click());
    }
    await new Promise(r => setTimeout(r, 2500));
    const [W, H] = (arg('size') || '360x540').split('x').map(Number);
    const result = await page.evaluate(auditInPage, { W, H, probe: arg('probe'), hide: arg('hide'), tint: arg('tint'), tintRole: arg('tint-role') || 'torso', bg: arg('bg'), only: arg('views')?.split(',') || null });
    await page.close();
    if (result.probe) { console.log(id, JSON.stringify(result.probe)); continue; }

    for (const view of result.views) {
      await fs.writeFile(path.join(out, `${id}-${view.name}.jpg`), Buffer.from(view.textured.split(',')[1], 'base64'));
      await fs.writeFile(path.join(out, `${id}-${view.name}-parts.png`), Buffer.from(view.seg.split(',')[1], 'base64'));
    }
    const photos = arg('views') ? [] : await itemPhotos(config.models[id] || {});
    const sheet = await browser.newPage();
    await sheet.setViewport({ width: 1530, height: 1300 });
    await sheet.setContent(sheetHtml(id, result, photos, arg('views') ? 480 : 292), { waitUntil: 'networkidle0', timeout: 60000 });
    await sheet.screenshot({ path: path.join(out, `${id}.png`), fullPage: true });
    await sheet.close();

    report[id] = {
      model: result.model,
      errors,
      parts: result.parts,
      views: result.views.map(({ textured, seg, ...rest }) => rest),
      photos
    };
    const line = result.views.map(v => `${v.name}:s${v.specks.length}/h${v.holes.length}/f${Object.values(v.flicker).reduce((a, b) => a + b, 0)}`).join(' ');
    console.log(`${id}  ${line}${errors.length ? `  ERRORS: ${errors.join('; ')}` : ''}`);
  }
} finally {
  await browser.close();
  await fs.writeFile(path.join(out, 'report.json'), JSON.stringify(report, null, 1));
  console.log(`\n${out}`);
}
