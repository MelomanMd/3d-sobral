import { SRGBColorSpace, TextureLoader } from 'three';

// State belongs to each cloned runtime material, never a catalog/shared material.
const states = new WeakMap();
const loader = new TextureLoader();

export function applyMaterialColorway(material, url, requestRender, onApply) {
  let state = states.get(material);
  if (!state) {
    state = { base: material.map, current: null, url: undefined, generation: 0, disposed: false };
    states.set(material, state);
  }
  if (state.url === url) return;
  state.url = url;
  const generation = ++state.generation;
  if (!url) {
    material.map = state.base;
    state.current?.dispose();
    state.current = null;
    material.needsUpdate = true;
    requestRender();
    return;
  }
  loader.load(url, texture => {
    // A color/product switch may finish before an earlier texture request.
    if (state.disposed || generation !== state.generation) {
      texture.dispose();
      return;
    }
    const base = state.base;
    texture.colorSpace = SRGBColorSpace;
    if (base) {
      texture.flipY = base.flipY;
      texture.wrapS = base.wrapS;
      texture.wrapT = base.wrapT;
      texture.anisotropy = base.anisotropy;
      texture.channel = base.channel;
      texture.offset.copy(base.offset);
      texture.repeat.copy(base.repeat);
      texture.center.copy(base.center);
      texture.rotation = base.rotation;
    }
    texture.name = url;
    const previous = state.current;
    state.current = texture;
    material.map = texture;
    onApply?.(material);
    material.needsUpdate = true;
    previous?.dispose();
    requestRender();
  }, undefined, error => {
    if (state.disposed || generation !== state.generation) return;
    // Keep the last valid map visible; allow a later selection to retry.
    state.url = undefined;
    console.warn(`Unable to load material colorway: ${url}`, error);
  });
}

export function disposeMaterialColorway(material) {
  const state = states.get(material);
  if (!state) return;
  state.disposed = true;
  state.generation++;
  state.current?.dispose();
  states.delete(material);
}
