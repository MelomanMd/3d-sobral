#!/usr/bin/env node
// Pack the already-approved runtime trouser albedo into a COPY, without geometry edits.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
const [input, output, trousers] = process.argv.slice(2);
if (!input || !output || !trousers || path.resolve(input) === path.resolve(output) || fs.existsSync(output)) {
  throw Error('Usage: embed_current_trousers.mjs INPUT NEW_OUTPUT CURRENT_TROUSER_WEBP');
}
const cli = fs.realpathSync(execFileSync('which', ['gltf-transform'], { encoding: 'utf8' }).trim());
const requireCli = createRequire(cli);
const { NodeIO } = requireCli('@gltf-transform/core');
const { ALL_EXTENSIONS, EXTTextureWebP } = requireCli('@gltf-transform/extensions');
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const doc = await io.read(input); // Input must already be losslessly decompressed by `copy`.
const material = doc.getRoot().listMaterials().find(m => m.getName() === 'trousers');
if (!material?.getBaseColorTexture()) throw Error('Expected QRUX trousers with an existing UV-mapped base texture');
const before = doc.getRoot().listMeshes().map(m => m.listPrimitives().map(p => [p.getAttribute('POSITION').getCount(), p.getIndices().getCount()]));
const texture = doc.createTexture('qrux-beaqon-trousers-clean')
  .setImage(new Uint8Array(fs.readFileSync(trousers))).setMimeType('image/webp');
doc.createExtension(EXTTextureWebP).setRequired(true);
material.setBaseColorTexture(texture); // Existing TextureInfo/sampler and UV channel are retained.
await io.write(output, doc);
const roundtrip = await io.read(output);
const after = roundtrip.getRoot().listMeshes().map(m => m.listPrimitives().map(p => [p.getAttribute('POSITION').getCount(), p.getIndices().getCount()]));
if (JSON.stringify(before) !== JSON.stringify(after)) throw Error('Unexpected geometry count change while packing albedo');
console.log('Packed current trouser WebP bytes unchanged; no geometry operations.');
