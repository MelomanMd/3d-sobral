#!/usr/bin/env node
/** Resize and JPEG90 in one encode; use existing glTF Transform CLI dependencies. */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const [mode, input, output, sizeArg, cliArg, webpOutput] = process.argv.slice(2);
if (!['glb', 'colorway'].includes(mode) || !input || !output || !sizeArg || !cliArg) {
  throw Error('Usage: texture_prepare.mjs glb INPUT OUTPUT SIZE GLTF_CLI\n       texture_prepare.mjs colorway INPUT JPEG_OUTPUT SIZE GLTF_CLI WEBP_OUTPUT');
}
const size = Number(sizeArg);
if (!Number.isInteger(size) || size < 16 || size > 8192) throw Error('Invalid texture size');
if (path.resolve(input) === path.resolve(output)) throw Error('Refusing to overwrite texture input');
function executable(bin) {
  const candidates = bin.includes(path.sep) ? [path.resolve(bin)] : (process.env.PATH || '').split(path.delimiter).map(dir => path.join(dir, bin));
  const file = candidates.find(p => { try { fs.accessSync(p, fs.constants.X_OK); return true; } catch { return false; } });
  if (!file) throw Error(`Cannot locate glTF Transform CLI: ${bin}`);
  return fs.realpathSync(file);
}
const requireCli = createRequire(executable(cliArg));
const sharp = requireCli('sharp');
const resize = bytes => sharp(bytes).resize({ width: size, height: size, fit: 'inside', withoutEnlargement: true, kernel: 'lanczos3' });
if (mode === 'colorway') {
  if (!webpOutput || path.resolve(webpOutput) === path.resolve(input)) throw Error('A separate WebP output is required');
  const jpeg = await resize(fs.readFileSync(input)).jpeg({ quality: 90 }).toBuffer();
  fs.writeFileSync(output, jpeg);
  fs.writeFileSync(webpOutput, await sharp(jpeg).webp({ quality: 90, effort: 6 }).toBuffer());
  console.log(JSON.stringify({ input, jpeg: output, webp: webpOutput, maxSize: size, sequence: 'resize + JPEG90, then WebP90 effort6 (maximum sharp effort)' }));
} else {
  const { NodeIO } = requireCli('@gltf-transform/core');
  const { ALL_EXTENSIONS } = requireCli('@gltf-transform/extensions');
  const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
  const doc = await io.read(input);
  const report = [];
  for (const texture of doc.getRoot().listTextures()) {
    const bytes = texture.getImage(), mime = texture.getMimeType();
    if (!bytes) continue;
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(mime)) throw Error(`Unsupported texture resizing format: ${mime}`);
    const before = await sharp(bytes).metadata();
    let converted;
    if (mime === 'image/jpeg') {
      // Existing JPEG -> resize/JPEG90 is one encode, not resize/JPEG80 -> JPEG90.
      converted = await resize(bytes).jpeg({ quality: 90 }).toBuffer();
    } else if (before.width > size || before.height > size) {
      // Do not add a lossy step to PNG normals or existing WebP inputs before WebP90.
      converted = await resize(bytes).png().toBuffer();
      texture.setMimeType('image/png');
    } else {
      converted = bytes;
    }
    texture.setImage(new Uint8Array(converted));
    report.push({ name: texture.getName(), before: [before.width, before.height], after: texture.getSize(), mime: texture.getMimeType() });
  }
  await io.write(output, doc);
  console.log(JSON.stringify({ maxSize: size, textures: report }, null, 2));
}
