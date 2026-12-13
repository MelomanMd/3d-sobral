import { ModelStorage } from './modelStorage.js';

export function resolveAssetUrl(url) {
  if (!url || typeof url !== 'string' || url.startsWith('data:') || url.startsWith('blob:') || url.startsWith('http://') || url.startsWith('https://')) {
    return url;
  }
  const base = (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.BASE_URL) ? import.meta.env.BASE_URL : './';
  const cleanPath = url.startsWith('/') ? url.slice(1) : url;
  return base.endsWith('/') ? `${base}${cleanPath}` : `${base}/${cleanPath}`;
}

// Sanitaer cap: the smooth lower edge of the cap around the head (local
// coords), fitted to the cap scan's lower rim (front 0.874, temples 0.81,
// back 0.797); the scan's own edge is ragged.
const SANITAER_CAP_LINE = { center: [-0.001, -0.004], a: 0.82275, b: 0.0385, c: 0.01275 };
// the cap scan's ragged edge is cut along the earlier, lower line: cutting at the
// raised one opened gaps between the cap and the head beside the brim
const SANITAER_CAP_CUT_LINE = { center: [-0.001, -0.004], a: 0.81875, b: 0.0305, c: 0.00875 };

export const DEFAULT_PRODUCTS = [
  {
    id: 'sobral_workwear_tshirt',
    name: 'SOBRAL Workwear T-Shirt',
    category: 'tops',
    categoryName: 'T-Shirts & Trikots',
    price: '39.00 CHF',
    sku: 'SOB-TS-101',
    silhouette: 'tshirt',
    modelUrl: resolveAssetUrl('/shirt_baked.glb'),
    patternId: 'raglan_shoulder',
    baseColor: '#121316',
    accentColor: '#ff4400',
    colors: {
      primary: '#121316',
      accent: '#ff4400',
      collar: '#121316',
      secondary: '#ffffff'
    },
    frontPreview: resolveAssetUrl('/images/blaklader_front.jpg'),
    backPreview: resolveAssetUrl('/images/blaklader_back.jpg'),
    leftPreview: resolveAssetUrl('/images/blaklader_left.jpg'),
    rightPreview: resolveAssetUrl('/images/blaklader_right.jpg'),
    textureUrl: null,
    zones: {
      chest_center: { name: 'Brustmitte', u: 0.26, v: 0.23, defaultScale: 1.0, isFront: true },
      chest_left: { name: 'Linke Brust (Logo)', u: 0.33, v: 0.19, defaultScale: 0.5, isFront: true },
      chest_right: { name: 'Rechte Brust', u: 0.18, v: 0.19, defaultScale: 0.5, isFront: true },
      back_top: { name: 'Rücken: Name / Firma', u: 0.75, v: 0.14, defaultScale: 0.8, isFront: false },
      back_center: { name: 'Rücken: Großes Logo', u: 0.75, v: 0.22, defaultScale: 1.0, isFront: false },
      sleeve_left: { name: 'Linker Ärmel', u: 0.57, v: 0.75, defaultScale: 0.6, isFront: false },
      sleeve_right: { name: 'Rechter Ärmel', u: 0.14, v: 0.75, defaultScale: 0.6, isFront: true }
    }
  },
  {
    id: 'sobral_3300',
    smoothDecalNormals: true,
    articleNumber: '3300',
    name: 'SOBRAL T-Shirt (3300)',
    category: 'tops',
    categoryName: 'T-Shirts & Trikots',
    price: '34.00 CHF',
    sku: 'SOB-3300',
    silhouette: 'tshirt',
    modelUrl: resolveAssetUrl('/models/sobral-3300-v2.glb'),
    isMultiMesh: true,
    baseColor: '#243249',
    accentColor: '#ff4400',
    colors: {
      primary: '#243249',
      accent: '#ff4400',
      collar: '#243249',
      secondary: '#ffffff'
    },
    frontPreview: resolveAssetUrl('/previews/3300-front.png'),
    backPreview: resolveAssetUrl('/previews/3300-back.png'),
    leftPreview: resolveAssetUrl('/previews/3300-side.png'),
    rightPreview: resolveAssetUrl('/previews/3300-side.png'),
    materialRoles: ['fabric_primary', 'thread_primary', 'rib_trim'],
    zones: {
      chest_left: { name: 'Linke Brust (Logo)', isFront: true, defaultScale: 0.7, rayOrigin: [0.09, 0.18, 0.4], rayDir: [0, 0, -1] },
      chest_center: { name: 'Brustmitte', isFront: true, defaultScale: 1.0, rayOrigin: [0.0, 0.14, 0.4], rayDir: [0, 0, -1] },
      back_top: { name: 'Rücken oben', isFront: false, defaultScale: 0.8, rayOrigin: [0.0, 0.22, -0.4], rayDir: [0, 0, 1] },
      back_center: { name: 'Rückenmitte', isFront: false, defaultScale: 1.0, rayOrigin: [0.0, 0.10, -0.4], rayDir: [0, 0, 1] },
      sleeve_left: { name: 'Linker Ärmel', isFront: true, defaultScale: 0.6, rayOrigin: [0.35, 0.21, 0.0], rayDir: [-1, 0, 0] },
      sleeve_right: { name: 'Rechter Ärmel', isFront: true, defaultScale: 0.6, rayOrigin: [-0.35, 0.21, 0.0], rayDir: [1, 0, 0] }
    }
  },
  {
    id: 'sobral_3340',
    articleNumber: '3340',
    name: 'SOBRAL Sweatshirt Pro (3340)',
    category: 'tops',
    categoryName: 'Sweatshirts & Pullover',
    price: '48.00 CHF',
    sku: 'SOB-3340',
    silhouette: 'sweatshirt',
    modelUrl: resolveAssetUrl('/models/sobral-3340-klein.glb'),
    isMultiMesh: true,
    baseColor: '#c4c7c9',
    accentColor: '#ff4400',
    colors: {
      primary: '#c4c7c9',
      accent: '#ff4400',
      collar: '#adafb1',
      secondary: '#121316'
    },
    frontPreview: resolveAssetUrl('/previews/3340-front.png'),
    backPreview: resolveAssetUrl('/previews/3340-back.png'),
    leftPreview: resolveAssetUrl('/previews/3340-side.png'),
    rightPreview: resolveAssetUrl('/previews/3340-side.png'),
    materialRoles: ['fabric_primary', 'rib_trim', 'thread_primary'],
    zones: {
      chest_left: { name: 'Linke Brust (Logo)', isFront: true, defaultScale: 0.7, rayOrigin: [0.09, 0.18, 0.4], rayDir: [0, 0, -1] },
      chest_center: { name: 'Brustmitte', isFront: true, defaultScale: 1.0, rayOrigin: [0.0, 0.14, 0.4], rayDir: [0, 0, -1] },
      back_top: { name: 'Rücken oben', isFront: false, defaultScale: 0.8, rayOrigin: [0.0, 0.22, -0.4], rayDir: [0, 0, 1] },
      back_center: { name: 'Rückenmitte', isFront: false, defaultScale: 1.0, rayOrigin: [0.0, 0.10, -0.4], rayDir: [0, 0, 1] },
      sleeve_left: { name: 'Linker Ärmel', isFront: true, defaultScale: 0.6, rayOrigin: [0.35, 0.21, 0.0], rayDir: [-1, 0, 0] },
      sleeve_right: { name: 'Rechter Ärmel', isFront: true, defaultScale: 0.6, rayOrigin: [-0.35, 0.21, 0.0], rayDir: [1, 0, 0] }
    }
  },
  {
    id: 'sobral_3362',
    articleNumber: '3362',
    name: 'SOBRAL Sweatjacke Reissverschluss (3362)',
    category: 'outerwear',
    categoryName: 'Jacken & Westen',
    price: '64.00 CHF',
    sku: 'SOB-3362',
    silhouette: 'jacket',
    modelUrl: resolveAssetUrl('/models/sobral-3362-klein.glb'),
    isMultiMesh: true,
    baseColor: '#1c2430',
    accentColor: '#ff4400',
    colors: {
      primary: '#1c2430',
      accent: '#ff4400',
      collar: '#1c2430',
      secondary: '#ffffff'
    },
    frontPreview: resolveAssetUrl('/previews/3362-front.png'),
    backPreview: resolveAssetUrl('/previews/3362-back.png'),
    leftPreview: resolveAssetUrl('/previews/3362-side.png'),
    rightPreview: resolveAssetUrl('/previews/3362-side.png'),
    materialRoles: ['fabric_primary', 'fabric_secondary', 'rib_trim', 'zipper'],
    zones: {
      chest_left: { name: 'Linke Brust (Logo)', isFront: true, defaultScale: 0.7, rayOrigin: [0.09, 0.16, 0.4], rayDir: [0, 0, -1] },
      chest_right: { name: 'Rechte Brust', isFront: true, defaultScale: 0.7, rayOrigin: [-0.09, 0.16, 0.4], rayDir: [0, 0, -1] },
      back_top: { name: 'Rücken oben', isFront: false, defaultScale: 0.8, rayOrigin: [0.0, 0.22, -0.4], rayDir: [0, 0, 1] },
      back_center: { name: 'Rückenmitte', isFront: false, defaultScale: 1.0, rayOrigin: [0.0, 0.10, -0.4], rayDir: [0, 0, 1] },
      sleeve_left: { name: 'Linker Ärmel', isFront: true, defaultScale: 0.6, rayOrigin: [0.35, 0.20, 0.0], rayDir: [-1, 0, 0] }
    }
  },
  {
    id: 'sobral_3366',
    smoothDecalNormals: true,
    articleNumber: '3366',
    name: 'SOBRAL Sweatjacke Kapuze (3366)',
    category: 'outerwear',
    categoryName: 'Sweatshirts & Hoodies',
    price: '72.00 CHF',
    sku: 'SOB-3366',
    silhouette: 'hoodie',
    modelUrl: resolveAssetUrl('/models/sobral-3366-v2.glb'),
    isMultiMesh: true,
    baseColor: '#181e28',
    accentColor: '#ff4400',
    colors: {
      primary: '#181e28',
      accent: '#ff4400',
      collar: '#181e28',
      secondary: '#ffffff'
    },
    frontPreview: resolveAssetUrl('/previews/3366-front.png'),
    backPreview: resolveAssetUrl('/previews/3366-back.png'),
    leftPreview: resolveAssetUrl('/previews/3366-side.png'),
    rightPreview: resolveAssetUrl('/previews/3366-side.png'),
    materialRoles: ['fabric_primary', 'fabric_secondary', 'hood_lining', 'rib_trim', 'zipper'],
    zones: {
      chest_left: { name: 'Linke Brust (Logo)', isFront: true, defaultScale: 0.7, rayOrigin: [0.09, 0.15, 0.4], rayDir: [0, 0, -1] },
      chest_right: { name: 'Rechte Brust', isFront: true, defaultScale: 0.7, rayOrigin: [-0.09, 0.15, 0.4], rayDir: [0, 0, -1] },
      back_center: { name: 'Rückenmitte', isFront: false, defaultScale: 1.0, rayOrigin: [0.0, 0.08, -0.4], rayDir: [0, 0, 1] },
      hood: { name: 'Kapuze', isFront: false, defaultScale: 0.8, rayOrigin: [0.0, 0.32, -0.4], rayDir: [0, 0, 1] }
    }
  },
  {
    id: 'sobral_4890',
    articleNumber: '4890',
    name: 'SOBRAL Funktionsjacke (4890)',
    category: 'outerwear',
    categoryName: 'Arbeitsjacken',
    price: '119.00 CHF',
    sku: 'SOB-4890',
    silhouette: 'jacket',
    modelUrl: resolveAssetUrl('/models/sobral-4890-klein.glb'),
    isMultiMesh: true,
    baseColor: '#15171a',
    accentColor: '#ff4400',
    colors: {
      primary: '#15171a',
      accent: '#ff4400',
      collar: '#15171a',
      secondary: '#ffffff'
    },
    frontPreview: resolveAssetUrl('/previews/4890-front.png'),
    backPreview: resolveAssetUrl('/previews/4890-back.png'),
    leftPreview: resolveAssetUrl('/previews/4890-side.png'),
    rightPreview: resolveAssetUrl('/previews/4890-side.png'),
    materialRoles: ['fabric_primary', 'fabric_secondary', 'hood_lining', 'zipper'],
    zones: {
      chest_left: { name: 'Linke Brust (Logo)', isFront: true, defaultScale: 0.7, rayOrigin: [0.09, 0.16, 0.4], rayDir: [0, 0, -1] },
      chest_right: { name: 'Rechte Brust', isFront: true, defaultScale: 0.7, rayOrigin: [-0.09, 0.16, 0.4], rayDir: [0, 0, -1] },
      back_center: { name: 'Rückenmitte', isFront: false, defaultScale: 1.0, rayOrigin: [0.0, 0.10, -0.4], rayDir: [0, 0, 1] },
      sleeve_left: { name: 'Linker Ärmel', isFront: true, defaultScale: 0.6, rayOrigin: [0.35, 0.20, 0.0], rayDir: [-1, 0, 0] }
    }
  },
  {
    id: 'sobral_1750',
    articleNumber: '1750',
    name: 'SOBRAL Handwerker-Arbeitshose (1750)',
    category: 'bottoms',
    categoryName: 'Arbeitshosen',
    price: '89.00 CHF',
    sku: 'SOB-1750',
    silhouette: 'trousers',
    modelUrl: resolveAssetUrl('/models/sobral-1750-klein.glb'),
    isMultiMesh: true,
    baseColor: '#1a2232',
    accentColor: '#ff4400',
    colors: {
      primary: '#1a2232',
      accent: '#ff4400',
      collar: '#121418',
      secondary: '#ffffff'
    },
    frontPreview: resolveAssetUrl('/previews/1750-front.png'),
    backPreview: resolveAssetUrl('/previews/1750-back.png'),
    leftPreview: resolveAssetUrl('/previews/1750-side.png'),
    rightPreview: resolveAssetUrl('/previews/1750-side.png'),
    materialRoles: ['fabric_primary', 'stretch_panels', 'reinforcement'],
    zones: {
      leg_left: { name: 'Linke Schenkeltasche', isFront: true, defaultScale: 0.7, rayOrigin: [0.09, 0.14, 0.4], rayDir: [0, 0, -1] },
      leg_right: { name: 'Rechte Schenkeltasche', isFront: true, defaultScale: 0.7, rayOrigin: [-0.09, 0.14, 0.4], rayDir: [0, 0, -1] },
      back_pocket: { name: 'Gesässtasche', isFront: false, defaultScale: 0.45, rayOrigin: [0.075, 0.27, -0.4], rayDir: [0, 0, 1] }
    }
  },
  {
    id: 'sobral_2003',
    articleNumber: '2003',
    name: 'SOBRAL Wintermütze (2003)',
    category: 'headwear',
    categoryName: 'Mützen & Caps',
    price: '24.00 CHF',
    sku: 'SOB-2003',
    silhouette: 'beanie',
    modelUrl: resolveAssetUrl('/models/sobral-2003.glb'),
    isMultiMesh: true,
    baseColor: '#121624',
    accentColor: '#ff4400',
    colors: {
      primary: '#121624',
      accent: '#ff4400',
      collar: '#121624',
      secondary: '#ffffff'
    },
    frontPreview: resolveAssetUrl('/previews/2003-front.png'),
    backPreview: resolveAssetUrl('/previews/2003-back.png'),
    leftPreview: resolveAssetUrl('/previews/2003-side.png'),
    rightPreview: resolveAssetUrl('/previews/2003-side.png'),
    materialRoles: ['fabric_primary', 'lining'],
    zones: {
      front: { name: 'Stirn (Logo)', isFront: true, defaultScale: 0.8, rayOrigin: [0.0, 0.05, 0.5], rayDir: [0, 0, -1], targetMesh: 'knit_shell' },
      side: { name: 'Seite', isFront: true, defaultScale: 0.6, rayOrigin: [0.45, 0.05, 0.0], rayDir: [-1, 0, 0], targetMesh: 'knit_shell' }
    }
  },
  {
    id: 'sobral_whe00113',
    articleNumber: 'WHE00113',
    name: 'SOBRAL KASK PRIMERO AIR (WHE00113)',
    category: 'headwear',
    categoryName: 'Kopf- & Gehörschutz',
    price: '145.00 CHF',
    sku: 'SOB-WHE00113',
    silhouette: 'helmet',
    modelUrl: resolveAssetUrl('/models/sobral-whe00113.glb'),
    isMultiMesh: true,
    baseColor: '#e2e5e8',
    accentColor: '#ff4400',
    colors: {
      primary: '#e2e5e8',
      accent: '#ff4400',
      collar: '#1e2024',
      secondary: '#121316'
    },
    frontPreview: resolveAssetUrl('/previews/WHE00113-front.png'),
    backPreview: resolveAssetUrl('/previews/WHE00113-back.png'),
    leftPreview: resolveAssetUrl('/previews/WHE00113-angle.png'),
    rightPreview: resolveAssetUrl('/previews/WHE00113-angle.png'),
    comparisonPhoto: resolveAssetUrl('/previews/WHE00113-fotovergleich.png'),
    materialRoles: ['shell_primary', 'emboss_white', 'hardware_black', 'hardware_orange', 'strap_webbing', 'liner_eps', 'clips_nylon'],
    zones: {
      crown: { name: 'Front Stirnplatte', isFront: true, defaultScale: 0.65, rayOrigin: [0.0, 0.24, 0.4], rayDir: [0, 0, -1], targetMesh: 'OuterShell' },
      side_left: { name: 'Linke Seite', isFront: true, defaultScale: 0.55, rayOrigin: [0.35, 0.25, 0.0], rayDir: [-1, 0, 0], targetMesh: 'OuterShell' },
      side_right: { name: 'Rechte Seite', isFront: true, defaultScale: 0.55, rayOrigin: [-0.35, 0.25, 0.0], rayDir: [1, 0, 0], targetMesh: 'OuterShell' },
      back: { name: 'Hinterkopf', isFront: false, defaultScale: 0.45, rayOrigin: [0.0, 0.24, -0.4], rayDir: [0, 0, 1], targetMesh: 'OuterShell' }
    }
  },
  {
    id: 'sobral_worker',
    articleNumber: 'WORKER-PRO',
    name: 'SOBRAL Workwear Mannequin (Komplett-Look)',
    category: 'outfits',
    categoryName: 'Komplett-Outfits & Workwear',
    price: 'Komplett-Look',
    sku: 'SOB-WORKER-PRO',
    silhouette: 'worker',
    modelUrl: resolveAssetUrl('/models/sobral-worker-desktop-crease-baked-02p5pct-hidden-faces-removed-normal1024-draco-jpeg90-webp90.glb'),
    mobileModelUrl: resolveAssetUrl('/models/sobral-worker-mobile-simplified-draco-webp-q90.glb'),
    isMultiMesh: true,
    baseColor: '#243249',
    accentColor: '#ff4400',
    colors: {
      helmet: '#ffcf24',
      primary: '#242935',
      trousers: '#242935',
      boots: '#1d1d1b',
      accent: '#ff4400',
      collar: '#243249',
      secondary: '#ffffff'
    },
    frontPreview: resolveAssetUrl('/previews/worker-front.png'),
    backPreview: resolveAssetUrl('/previews/worker-back.png'),
    leftPreview: resolveAssetUrl('/previews/worker-side.png'),
    rightPreview: resolveAssetUrl('/previews/worker-side.png'),
    materialRoles: ['helmet', 'fabric_primary', 'trousers', 'boots', 'neutral'],
    smoothDecalNormals: true,
    zones: {
      crown: { name: 'Schutzhelm Front (KASK)', isFront: true, defaultScale: 0.22, rayOrigin: [0.0, 0.375, 0.35], rayDir: [0, 0, -1], targetMesh: 'worker_helmet' },
      helmet_back: { name: 'Schutzhelm Hinten', isFront: false, defaultScale: 0.25, rayOrigin: [0.0, 0.370, -0.35], rayDir: [0, 0, 1], targetMesh: 'worker_helmet' },
      helmet_left: { name: 'Schutzhelm Links', isFront: true, defaultScale: 0.22, rayOrigin: [0.35, 0.375, 0.005], rayDir: [-1, 0, 0], targetMesh: 'worker_helmet' },
      helmet_right: { name: 'Schutzhelm Rechts', isFront: true, defaultScale: 0.22, rayOrigin: [-0.35, 0.375, 0.005], rayDir: [1, 0, 0], targetMesh: 'worker_helmet' },
      chest_center: { name: 'Brustmitte (Jacke)', isFront: true, defaultScale: 0.78, rayOrigin: [0.0, 0.175, 0.5], rayDir: [0, 0, -1], targetMesh: 'worker_fabric_primary' },
      chest_left: { name: 'Linke Brust (Logo)', isFront: true, defaultScale: 0.60, rayOrigin: [0.030, 0.218, 0.5], rayDir: [0, 0, -1], targetMesh: 'worker_fabric_primary' },
      chest_right: { name: 'Rechte Brust', isFront: true, defaultScale: 0.55, rayOrigin: [-0.06, 0.14, 0.5], rayDir: [0.05, 0, -1], targetMesh: 'worker_fabric_primary' },
      back_center: { name: 'Rückenprint (Jacke)', isFront: false, defaultScale: 0.82, rayOrigin: [0.0, 0.165, -0.5], rayDir: [0, 0, 1], targetMesh: 'worker_fabric_primary' },
      sleeve_left: { name: 'Linker Ärmel (Jacke)', isFront: true, defaultScale: 0.50, rayOrigin: [0.18, 0.15, 0.0], rayDir: [-1, 0, 0], targetMesh: 'worker_fabric_primary' },
      sleeve_right: { name: 'Rechter Ärmel (Jacke)', isFront: true, defaultScale: 0.50, rayOrigin: [-0.18, 0.15, 0.0], rayDir: [1, 0, 0], targetMesh: 'worker_fabric_primary' },
      thigh_left: { name: 'Linkes Hosenbein (Front)', isFront: true, defaultScale: 0.60, rayOrigin: [0.05, -0.08, 0.4], rayDir: [0, 0, -1], targetMesh: 'worker_trousers' },
      thigh_right: { name: 'Rechtes Hosenbein (Front)', isFront: true, defaultScale: 0.60, rayOrigin: [-0.05, -0.08, 0.4], rayDir: [0, 0, -1], targetMesh: 'worker_trousers' },
      leg_left_side: { name: 'Linke Hosentasche (Seite)', isFront: true, defaultScale: 0.55, rayOrigin: [0.18, -0.10, 0.0], rayDir: [-1, 0, 0], targetMesh: 'worker_trousers' },
      leg_right_side: { name: 'Rechte Hosentasche (Seite)', isFront: true, defaultScale: 0.55, rayOrigin: [-0.18, -0.10, 0.0], rayDir: [1, 0, 0], targetMesh: 'worker_trousers' },
      trousers_back: { name: 'Gesässtasche (Hose)', isFront: false, defaultScale: 0.60, rayOrigin: [0.05, -0.06, -0.4], rayDir: [0, 0, 1], targetMesh: 'worker_trousers' }
    }
  }
];

// Scans have one editable body material; labels keep their original textures.
for (const product of DEFAULT_PRODUCTS) {
  if (product.modelUrl.includes('-klein.glb')) {
    product.colorMaterials = { primary: [product.silhouette === 'helmet' ? 'helm' : 'Material_0'] };
    if (product.silhouette !== 'helmet') {
      product.smoothDecalNormals = true;
    }
  }
}

const importedProduct = (templateId, overrides) => ({
  ...DEFAULT_PRODUCTS.find(product => product.id === templateId),
  frontPreview: null,
  backPreview: null,
  leftPreview: null,
  rightPreview: null,
  materialRoles: [],
  colorMaterials: { primary: ['Material_0'] },
  ...overrides
});

DEFAULT_PRODUCTS.push(
  importedProduct('sobral_1750', {
    id: 'sobral_1751',
    articleNumber: '1751',
    name: 'SOBRAL Arbeitshose Schwarz (1751)',
    sku: 'SOB-1751',
    price: 'Auf Anfrage',
    frontPreview: resolveAssetUrl('/previews/1751-front.png'),
    modelUrl: resolveAssetUrl('/models/sobral-1751-klein.glb')
  }),
  importedProduct('sobral_3340', {
    id: 'sobral_hakro_polo',
    articleNumber: null,
    name: 'HAKRO Polo Blau',
    categoryName: 'Poloshirts',
    sku: 'HAKRO-POLO',
    price: 'Auf Anfrage',
    silhouette: 'polo',
    baseColor: '#284282',
    colors: {
      primary: '#284282',
      accent: '#ff4400',
      collar: '#284282',
      secondary: '#ffffff'
    },
    frontPreview: resolveAssetUrl('/previews/hakro-polo-front.png'),
    modelUrl: resolveAssetUrl('/models/sobral-hakro-polo-klein.glb')
  })
);

// Figure scans split into the worker mannequin's mesh roles by
// scripts/build_scan_figure.py, so they use the same colouring and decal logic.
const scanZones = ({ helmet = false, helmetScale = 1, helmetLift = 0, chestCenter = true } = {}) => ({
  ...(helmet ? {
    helmet_front: { name: 'Vorne (Stirn)', isFront: true, defaultScale: 0.7 * helmetScale, rayOrigin: [0.0, 0.385 + helmetLift, 0.5], rayDir: [0, 0, -1], targetMesh: 'worker_helmet' },
    helmet_back: { name: 'Hinten (Nacken)', isFront: false, defaultScale: 0.7 * helmetScale, rayOrigin: [0.0, 0.38 + helmetLift, -0.5], rayDir: [0, 0, 1], targetMesh: 'worker_helmet' },
    helmet_left: { name: 'Links', isFront: true, defaultScale: 0.6 * helmetScale, rayOrigin: [0.5, 0.38 + helmetLift, 0.0], rayDir: [-1, 0, 0], targetMesh: 'worker_helmet' },
    helmet_right: { name: 'Rechts', isFront: true, defaultScale: 0.6 * helmetScale, rayOrigin: [-0.5, 0.38 + helmetLift, 0.0], rayDir: [1, 0, 0], targetMesh: 'worker_helmet' }
  } : {}),
  chest_left: { name: 'Linke Brust (Logo)', isFront: true, defaultScale: 0.65, rayOrigin: [0.052, 0.222, 0.5], rayDir: [0, 0, -1], targetMesh: 'worker_fabric_primary' },
  chest_right: { name: 'Rechte Brust', isFront: true, defaultScale: 0.55, rayOrigin: [-0.052, 0.222, 0.5], rayDir: [0, 0, -1], targetMesh: 'worker_fabric_primary' },
  ...(chestCenter ? {
    chest_center: { name: 'Brustmitte', isFront: true, defaultScale: 0.85, rayOrigin: [0.0, 0.18, 0.5], rayDir: [0, 0, -1], targetMesh: 'worker_fabric_primary' }
  } : {}),
  back_top: { name: 'Rücken oben', isFront: false, defaultScale: 0.75, rayOrigin: [0.0, 0.22, -0.5], rayDir: [0, 0, 1], targetMesh: 'worker_fabric_primary' },
  back_center: { name: 'Rücken groß', isFront: false, defaultScale: 0.80, rayOrigin: [0.0, 0.165, -0.5], rayDir: [0, 0, 1], targetMesh: 'worker_fabric_primary' },
  sleeve_left: { name: 'Ärmel links', isFront: true, defaultScale: 0.5, rayOrigin: [0.5, 0.16, 0.0], rayDir: [-1, 0, 0], targetMesh: 'worker_fabric_primary' },
  sleeve_right: { name: 'Ärmel rechts', isFront: true, defaultScale: 0.5, rayOrigin: [-0.5, 0.16, 0.0], rayDir: [1, 0, 0], targetMesh: 'worker_fabric_primary' },
  trousers_thigh_left: { name: 'Oberschenkel links', isFront: true, defaultScale: 0.6, rayOrigin: [0.045, -0.07, 0.5], rayDir: [0, 0, -1], targetMesh: 'worker_trousers' },
  trousers_thigh_right: { name: 'Oberschenkel rechts', isFront: true, defaultScale: 0.6, rayOrigin: [-0.045, -0.07, 0.5], rayDir: [0, 0, -1], targetMesh: 'worker_trousers' },
  trousers_pocket_back: { name: 'Gesäßtasche', isFront: false, defaultScale: 0.6, rayOrigin: [0.045, -0.01, -0.5], rayDir: [0, 0, 1], targetMesh: 'worker_trousers' }
});

const scanFigure = (template, overrides) => ({
  ...template,
  smoothDecalNormals: true,
  frontPreview: null,
  backPreview: null,
  leftPreview: null,
  rightPreview: null,
  ...overrides
});

const workerTemplate = DEFAULT_PRODUCTS.find(product => product.id === 'sobral_worker');
DEFAULT_PRODUCTS.push(
  scanFigure(workerTemplate, {
    id: 'sobral_scan_gaertner',
    articleNumber: null,
    name: 'Komplett-Look Garten- & Landschaftsbau',
    sku: 'SOB-SCAN-GAERTNER',
    frontPreview: resolveAssetUrl('/previews/scan-gaertner-front.png'),
    modelUrl: resolveAssetUrl('/models/sobral-scan-gaertner-v3-clean-cuffs-chest.glb?v=9'),
    mobileModelUrl: resolveAssetUrl('/models/sobral-scan-gaertner-v3-mobile.glb?v=2'),
    preserveTextureRoles: ['boots'],
    // Garment pipeline v3 (scripts/garments/v3/looks/gaertner): clean shells with
    // panel UVs (PaintUV = SobralUV) and 4K zone maps of the HH Oxford colour
    // blocking: R = primary, G = black rib knit (hem band, cuffs), B = secondary.
    fabricMask: {
      format: 'zones',
      url: resolveAssetUrl('/models/masks/gaertner-v3-zones.png?v=2'),
      detailUrl: resolveAssetUrl('/models/masks/gaertner-v3-detail-fixed.png?v=2'),
      shadeUrl: resolveAssetUrl('/models/masks/gaertner-v3-shade.png?v=2'),
      pbrUrl: resolveAssetUrl('/models/masks/gaertner-v3-pbr.png?v=2'),
      uvChannel: 1,
      roles: ['fabric_primary', 'trousers'],
      tapeColor: '#1E1F1D',
      shadeScale: 1.08
    },
    // The beanie is split into the helmet role, so it recolours like a helmet.
    // The black T-shirt in the open jacket is part of the scan's Worker_neutral
    // (with head and hands); the viewer splits it off by region + photo colour.
    // stray skin/hair pieces of the scanned cap keep the photo (no cap colour on the face)
    // open scan holes in the hands (seen through to the inside)
    fillHoles: [
      { mesh: 'Worker_neutral', minAbsX: 0.2 },
      // the jacket is open on the chest next to both sleeves (you see inside it):
      // fabric patches that take the jacket colour
      { mesh: 'Worker_fabric_primary', textured: true, minY: 0.2 }
    ],
    dropBoxes: [
      // Detached sliver of Worker_neutral poking out behind the hood rim above the HH logo (real neck is at z ~ -0.068).
      { mesh: 'Worker_neutral', min: [-0.08, 0.715, -0.14], max: [0.06, 0.742, -0.095] }
    ],
    foreignCleanup: [{ mesh: 'Worker_helmet', maxDistance: 0.75, warmDistance: 0.20, looseDistance: 0.75 }],
    materialRoles: ['helmet', 'fabric_primary', 'torso', 'trousers', 'boots', 'neutral'],
    torsoParts: [
      { mesh: 'Worker_neutral', y: [-0.02, 0.63], xAbsMax: 0.16 },
      // Plug the bottom-back notch of the beanie with the matching back-head strip, tinted as helmet.
      { mesh: 'Worker_neutral', role: 'helmet', y: [0.744, 0.78], xAbsMax: 0.048, zMax: -0.055, skinCheck: false }
    ],
    articles: ['primary', 'helmet', 'trousers'],
    outfitNames: { helmet: 'Mütze', torso: 'T-Shirt' },
    outfitBrands: {
      helmet: 'Helly Hansen · Classic Wool Beanie',
      primary: 'Helly Hansen · Oxford Winter-Softshelljacke',
      torso: 'Helly Hansen · Classic 2.0 T-Shirt',
      trousers: 'Helly Hansen · OXFORD 4X Arbeitshose',
      boots: 'Helly Hansen · Kensington MXR Mid BOA S7S'
    },
    colors: { ...workerTemplate.colors, helmet: '#1D1D1B', primary: '#3E4B3C', torso: '#141316', trousers: '#3E4B3C', boots: '#1D1D1B' },
    palettes: {
      helmet: [
        { name: 'Schwarz', hex: '#1D1D1B' },
        { name: 'Marineblau', hex: '#1C1F24' },
        { name: 'Dunkelgrau', hex: '#49494D' }
      ],
      // HH Classic 2.0 T-Shirt 79397 (sobral.ch 079-2398-5438-0), sampled from the shop photos
      torso: [
        { name: 'Black (990)', hex: '#141316' },
        { name: 'Navy', hex: '#222A39' },
        { name: 'Dark Grey', hex: '#49484D' },
        { name: 'Grey Melange', hex: '#C2C2BF' },
        { name: 'Grey Fog', hex: '#CDCED2' },
        { name: 'White', hex: '#DEDFDC' },
        { name: 'Darkest Spruce', hex: '#284038' },
        { name: 'Stone Blue', hex: '#5671B4' },
        { name: 'Alert Red', hex: '#D2141D' }
      ],
      // secondary = contrast panels (yoke, upper sleeves, hood / knee and lower-back
      // panels), sampled from the sobral.ch photos of each colour variant
      primary: [
        { name: 'Spruce (474)', hex: '#3E4B3C', secondary: '#24302F' },
        { name: 'Marineblau / Steinblau', hex: '#242939', secondary: '#587CB8' },
        { name: 'Marineblau', hex: '#1F2A3C', secondary: '#1A2130' },
        { name: 'Schwarz / Bony', hex: '#323232', secondary: '#1D1D1B' },
        { name: 'Schwarz', hex: '#1D1D1B', secondary: '#161616' }
      ],
      trousers: [
        { name: 'Spruce (474)', hex: '#3E4B3C', secondary: '#232D27' },
        { name: 'Marineblau', hex: '#2D2F36', secondary: '#333436' },
        { name: 'Saddle (Braun)', hex: '#4E3C26', secondary: '#2D2A2B' },
        { name: 'Ebony (Anthrazit)', hex: '#3B3D40', secondary: '#252525' },
        { name: 'Schwarz / Bony', hex: '#2D2D2D', secondary: '#3A3A3A' },
        { name: 'Schwarz', hex: '#1D1D1B', secondary: '#252525' }
      ],
      boots: [
        { name: 'Schwarz', hex: '#1D1D1B' }
      ]
    },
    zones: scanZones({ helmet: true, chestCenter: false })
  }),
  scanFigure(workerTemplate, {
    id: 'sobral_scan_strassenbau',
    articleNumber: null,
    name: 'Komplett-Look Strassenbau (Warnschutz)',
    sku: 'SOB-SCAN-STRASSENBAU',
    frontPreview: resolveAssetUrl('/previews/scan-strassenbau-front.png'),
    // Approved region-repaired scan, with floating hand fragments removed.
    // Use the same approved geometry on desktop/mobile; no new mobile reduction.
    modelUrl: resolveAssetUrl('/models/sobral-scan-strassenbau-regions-v3-clean-hands.glb?v=1'),
    mobileModelUrl: resolveAssetUrl('/models/sobral-scan-strassenbau-regions-v3-clean-hands.glb?v=1'),
    fabricMask: null, // The rebuilt v3 zone maps do not match this scan's UVs.
    preserveTextureRoles: [],
    // stray skin/hair pieces of the scanned cap keep the photo (no cap colour on the face)
    // The boot shafts reach 2.5 cm into the trouser legs (hem at y -0.853);
    // their ragged scanned top poked through the hem as black spikes.
    trimAbove: [{ mesh: 'Worker_boots', y: -0.846 }, { mesh: 'Worker_boots_edge', y: -0.846 }],
    fillHoles: [{ mesh: 'Worker_neutral_hands', minAbsX: 0.15 }],
    // the orange shell shades unevenly: compare colour distance only
    foreignCleanup: [{ mesh: 'Worker_helmet', warmDistance: 1 }],
    materialRoles: ['helmet', 'fabric_primary', 'torso', 'trousers', 'boots', 'neutral'],
    outfitNames: { torso: 'Sweatshirt' },
    articles: ['primary', 'helmet', 'trousers'],
    outfitBrands: {
      helmet: 'KASK · PRIMERO AIR HI VIZ',
      primary: 'Sioen · Jacke QRUX (High-Vis)',
      torso: 'Sioen · Sweatshirt WELLIT (High-Vis)',
      trousers: 'Sioen · Hose BEAQON (High-Vis)',
      boots: 'Lowa / Elten · RENEGADE Work'
    },
    colors: { ...workerTemplate.colors, helmet: '#FF6B00', primary: '#E4F21C', torso: '#F6F301', trousers: '#E4F21C', boots: '#1D1D1B' },
    palettes: {
      // Sioen WELLIT 402WA2MT2 (sobral.ch 160-0043-3115-0), sampled from the shop photos
      torso: [
        { name: 'Leuchtgelb / Marineblau', hex: '#F6F301' },
        { name: 'Leuchtgelb / Schwarz', hex: '#F7F201' },
        { name: 'Leuchtorange / Marineblau', hex: '#FE3400' },
        { name: 'Leuchtrot / Schwarz', hex: '#FE0222' }
      ],
      helmet: [
        { name: 'Orange Fluo', hex: '#FF6B00' },
        { name: 'Yellow Fluo', hex: '#E4F21C' },
        { name: 'Weiss', hex: '#F5F6F7' }
      ],
      primary: [
        { name: 'Leuchtgelb / Marineblau', hex: '#E4F21C', secondary: '#1E2740' },
        { name: 'Leuchtgelb / Schwarz', hex: '#EDF801', secondary: '#1D1D1B' },
        { name: 'Leuchtorange / Marineblau', hex: '#FE5500', secondary: '#1E2740' },
        { name: 'Leuchtrot / Schwarz', hex: '#FD062B', secondary: '#1D1D1B' }
      ],
      // same entries as the jacket: one look, one colour per name
      trousers: [
        { name: 'Leuchtgelb / Marineblau', hex: '#E4F21C', secondary: '#1E2740' },
        { name: 'Leuchtgelb / Schwarz', hex: '#EDF801', secondary: '#1D1D1B' },
        { name: 'Leuchtorange / Marineblau', hex: '#FE5500', secondary: '#1E2740' },
        { name: 'Leuchtrot / Schwarz', hex: '#FD062B', secondary: '#1D1D1B' }
      ],
      boots: [
        { name: 'Schwarz', hex: '#1D1D1B' }
      ]
    },
    zones: scanZones({ helmet: true })
  }),
  scanFigure(workerTemplate, {
    id: 'sobral_scan_sanitaer',
    articleNumber: null,
    name: 'Komplett-Look Sanitär & Heizung',
    sku: 'SOB-SCAN-SANITAER',
    frontPreview: resolveAssetUrl('/previews/scan-sanitaer-front.png'),
    modelUrl: resolveAssetUrl('/models/sobral-scan-sanitaer-v3-source-hands.glb?v=1'),
    mobileModelUrl: resolveAssetUrl('/models/sobral-scan-sanitaer-v3-mobile-source-hands.glb?v=1'),
    preserveTextureRoles: ['boots'],
    // Garment pipeline v3 (scripts/garments/v3/looks/sanitaer): clean shells with
    // PaintUV (SobralUV), Blåkläder 4890 side panels / zips / reflective piping and
    // 1751 knee + back stretch panels as zones; secondary = the second colour name.
    // The cap has its own SobralUV islands too (helmet palette = tint, the
    // Carhartt patch stays as fixed detail).
    fabricMask: {
      format: 'zones',
      url: resolveAssetUrl('/models/masks/sanitaer-v3-zones.png?v=10'),
      detailUrl: resolveAssetUrl('/models/masks/sanitaer-v3-detail.png?v=10'),
      shadeUrl: resolveAssetUrl('/models/masks/sanitaer-v3-shade.png?v=10'),
      pbrUrl: resolveAssetUrl('/models/masks/sanitaer-v3-pbr.png?v=10'),
      uvChannel: 1,
      roles: ['fabric_primary', 'trousers', 'helmet'],
      // the cap's rim and sweatband are photo-kept in the zone map but are cap fabric
      keepTintRoles: ['helmet'],
      tapeColor: '#B9BCC0',
      shadeScale: 1.05
    },
    // The cap is split into the helmet role. The grey hoodie (hood + front in
    // the open jacket) is part of Worker_neutral; the viewer splits it off by
    // region and its unsaturated grey (beard and face stay neutral).
    // stray skin/hair pieces of the scanned cap keep the photo (no cap colour on the face)
    foreignCleanup: [{ mesh: 'Worker_helmet', maxDistance: 0.45, greyMinLum: 0.3 }],
    // the hands carry the scan's own photo again (the v3 retouch replaced it):
    // model-optimization/sanitaer/restore_source_hands.py
    // the source hands are open (palms): holes get skin patches, and the
    // inside of the shell shows skin instead of the body behind
    fillHoles: [{ mesh: 'Worker_neutral_hands', minAbsX: 0.15 }],
    // a flat cap (edges of half a metre) spans the figure from cuff to cuff
    dropBoxes: [
      { mesh: 'Worker_fabric_primary', maxEdge: 0.15 },
      // a dark bit of the neck/hair scan lies on the hood rim (left, behind):
      // only what rests on the jacket goes; the hoodie behind it stays (a whole
      // box opened a hole through the hoodie to the front of the neck)
      { mesh: 'Worker_neutral', min: [0.1, 0.655, -0.09], max: [0.132, 0.69, -0.058], onMesh: 'Worker_fabric_primary', onDist: 0.0015, onLateral: 0.003 },
      // the cap's ragged lower edge hangs in zigzags over the forehead and
      // temples: drop its upright triangles below a smooth cap line (not the
      // brim: flat, and further out than the head)
      { mesh: 'Worker_helmet', min: [-0.12, 0.78, -0.12], max: [0.12, 0.9, 0.12], belowCapLine: SANITAER_CAP_CUT_LINE, maxRadius: 0.13, maxAbsNy: 0.5 },
      // ... the cap's scraps lying on the ears
      { mesh: 'Worker_helmet', mirrorX: true, min: [0.06, 0.795, -0.07], max: [0.11, 0.823, 0.015], minRadius: 0.084, onMesh: 'Worker_neutral', onDist: 0.003, onLateral: 0.003 }
    ],
    // the hood's drawcord eyelet (left, behind) is a deep pit that reads as a hole
    // (its tunnel still shows the hoodie: a disc of jacket fabric covers it)
    flattenDents: [{ mesh: 'Worker_fabric_primary', center: [0.117, 0.676, -0.069], radius: 0.016, inwardOnly: true, cover: 0.009, coverAt: [0.117, 0.6735, -0.0725] }],
    materialRoles: ['helmet', 'fabric_primary', 'torso', 'trousers', 'boots', 'neutral'],
    torsoParts: [{
      mesh: 'Worker_neutral',
      y: [-0.1, 0.74],
      maxSat: 0.08,
      darkBelowY: 0.6,
      darkMaxLum: 0.2,
      // front of the neck: the collar is light grey (lum > 0.45), beard hair below 0.2
      exclude: [{ yMin: 0.645, xAbsMax: 0.075, zMin: 0, keepLumAbove: 0.4 }]
    }, {
      // cap triangles that kept the photo (foreignCleanup) under the brim carry
      // forehead skin from the scan: cap colour there
      mesh: 'Worker_neutral_Worker_helmet_photo', role: 'helmet', y: [0.7, 1.0], nyMax: -0.5, skinCheck: false, island: 0
    }, {
      // ... and in front above the cap line (an orange label photo on the rim)
      mesh: 'Worker_neutral_Worker_helmet_photo', role: 'helmet', y: [0.7, 1.0], zMin: 0.03, aboveCapLine: SANITAER_CAP_LINE, skinCheck: false, island: 0
    }, {
      // the head scan above a smooth cap line is under the cap (its photo edge
      // is jagged): cap colour, whatever the texel
      mesh: 'Worker_neutral', role: 'helmet', y: [0.75, 1.0], aboveCapLine: SANITAER_CAP_LINE, maxRadius: 0.082, skinCheck: false, island: 0
    }, {
      // head scan wrapped around the brim's underside (faces down): cap colour
      mesh: 'Worker_neutral', role: 'helmet', y: [0.85, 1.0], nyMax: -0.3, skinCheck: false, island: 0
    }, {
      // The scan baked the grey cap underside onto the forehead and temples
      // under the brim: split off here, its grey texels become skin (greySkin)
      mesh: 'Worker_neutral', role: 'capband', y: [0.835, 0.885], skinCheck: false, island: 0
    }, {
      // behind the head, under the cap's back edge, the baked grey sits on the
      // hair: hair colour (as skin it showed as orange teeth under the rim)
      mesh: 'Worker_neutral', role: 'capback', y: [0.79, 0.835], zMax: -0.02, xAbsMax: 0.072, skinCheck: false, island: 0
    }, {
      // the ears carry baked grey of the cap's edge too: skin (greySkin)
      mesh: 'Worker_neutral', role: 'capband', y: [0.78, 0.835], xAbsMin: 0.072, zMax: 0.03, skinCheck: false, island: 0
    }],
    greySkin: [{ mesh: 'Worker_neutral_capband', color: '#9C7462' }, { mesh: 'Worker_neutral_capback', color: '#2B221D' }],
    articles: ['primary', 'helmet', 'trousers'],
    outfitNames: { helmet: 'Kappe', torso: 'Kapuzensweatshirt' },
    outfitBrands: {
      helmet: 'Carhartt · Twill Mesh-Back Cap',
      primary: 'Blåkläder · Funktionsjacke 4890',
      torso: 'Blåkläder · Kapuzensweatshirt 3396',
      trousers: 'Blåkläder · Arbeitshose 1751',
      boots: 'Elten · ANTONIO ESD S3S'
    },
    colors: { ...workerTemplate.colors, helmet: '#6E747C', primary: '#1A2232', torso: '#9A9A9C', trousers: '#1A2232', boots: '#1D1D1B' },
    palettes: {
      helmet: [
        { name: 'APH Asphalt', hex: '#6E747C' },
        { name: 'N04 Black', hex: '#1D1D1B' }
      ],
      // Blåkläder 3396 (sobral.ch 115-0333-9600-0), sampled from the shop photos
      torso: [
        { name: 'Grau Melange (9000)', hex: '#9A9A9C' },
        { name: 'Grau (9400)', hex: '#5B5C65' },
        { name: 'Marineblau (8800)', hex: '#1D202C' },
        { name: 'Schwarz (9900)', hex: '#252528' }
      ],
      primary: [
        // 4890 on sobral.ch: the second colour is the side panels + zip tapes.
        // "Schwarz / X" variants are black jackets with X accents (unique
        // near-black hexes: the viewer finds the secondary by hex).
        { name: 'Dunkel Marineblau / Schwarz', hex: '#1A2232', secondary: '#1D1D1B' },
        { name: 'Schwarz (9900)', hex: '#1D1D1B', secondary: '#1D1D1B' },
        { name: 'Dunkelgrau / Schwarz (9899)', hex: '#3F454E', secondary: '#1D1D1B' },
        { name: 'Grau / Schwarz (9699)', hex: '#747785', secondary: '#1D1D1B' },
        { name: 'Schwarz / Grau (9994)', hex: '#28272C', secondary: '#5E6168' },
        { name: 'Weiss / Dunkelgrau (1098)', hex: '#DDDCE1', secondary: '#4A4D55' },
        { name: 'Olivegrün / Schwarz', hex: '#4B5343', secondary: '#1D1D1B' },
        { name: 'Schwarz / Kornblumenblau', hex: '#1F1F21', secondary: '#284282' },
        { name: 'Schwarz / Rot (9956)', hex: '#201F21', secondary: '#B82934' },
        { name: 'Schwarz / High-Vis Rot', hex: '#1E1E20', secondary: '#DC2626' },
        { name: 'Schwarz / Gelb (9933)', hex: '#1C1C1E', secondary: '#F5CE32' },
        { name: 'Dunkel Marineblau / High-Vis Gelb', hex: '#243B55', secondary: '#E6EF1F' }
      ],
      // 1751: knee pads and back stretch panels are black on every colour
      trousers: [
        { name: 'Marineblau (8600)', hex: '#1A2232', secondary: '#1D1D1B' },
        { name: 'Marineblau / Schwarz (8999)', hex: '#2E3035', secondary: '#1D1D1B' },
        { name: 'Schwarz (9900)', hex: '#1D1D1B', secondary: '#1D1D1B' },
        { name: 'Grau (9600)', hex: '#5A6069', secondary: '#1D1D1B' },
        { name: 'Waldgrün / Schwarz', hex: '#2D4436', secondary: '#1D1D1B' },
        { name: 'Kornblau / Schwarz', hex: '#314678', secondary: '#1D1D1B' },
        { name: 'Nougat / Schwarz', hex: '#7D6246', secondary: '#1D1D1B' }
      ],
      boots: [
        { name: 'Schwarz', hex: '#1D1D1B' }
      ]
    },
    // The cap is smaller than a helmet and its crown sits above the brim.
    zones: scanZones({ helmet: true, helmetScale: 0.4, helmetLift: 0.012, chestCenter: false })
  }),
  scanFigure(workerTemplate, {
    id: 'sobral_scan_schreiner',
    articleNumber: null,
    name: 'Komplett-Look Schreiner & Holzbau',
    sku: 'SOB-SCAN-SCHREINER',
    frontPreview: resolveAssetUrl('/previews/scan-schreiner-front.png'),
    // Intact original scan with simple surface-partitioned JUSTUS side inserts.
    // Only fabric_primary (the inserts) is tinted; the body is black except
    // for the product's white/anthracite colorway.
    // Keep v3 geometry/maps archived: they do not match this model.
    modelUrl: resolveAssetUrl('/models/sobral-scan-schreiner-tapered-panels.glb?v=1'),
    mobileModelUrl: resolveAssetUrl('/models/sobral-scan-schreiner-tapered-panels-mobile.glb?v=1'),
    fabricMask: null,
    // JUSTUS 79110: nine black-body variants; white inserts use anthracite.
    materialColorOverrides: {
      vest_body_fixed: {
        control: 'primary', default: '#131313',
        variants: { '#e8eaed': '#3B4048' }
      }
    },
    // Worker_neutral_upper is the BENNET hoodie (sleeves + hood) under the vest.
    // stray skin/hair pieces of the scanned cap keep the photo (no cap colour on the face)
    // open scan holes in the hands (seen through to the inside)
    fillHoles: [
      { mesh: 'Worker_neutral', minAbsX: 0.2 },
      // a scan hole in the hood's left side, the black vest showed through it
      { mesh: 'Worker_neutral_upper', center: [-0.0766, 0.717, -0.0458], radius: 0.004, textured: true }
    ],
    foreignCleanup: [{ mesh: 'Worker_helmet' }, { mesh: 'Worker_neutral_helmet_trim' }],
    materialRoles: ['helmet', 'fabric_primary', 'torso', 'trousers', 'boots', 'neutral'],
    torsoParts: [{ mesh: 'Worker_neutral_upper' }],
    articles: ['primary', 'helmet', 'trousers'],
    outfitNames: { helmet: 'Kappe', torso: 'Hoodie' },
    outfitBrands: {
      helmet: 'Yupoong · Flexfit 6506',
      primary: 'FHB · JUSTUS Softshellweste',
      torso: 'FHB · BENNET Hoodie unisex',
      trousers: 'FHB · MAXI Zunfthose elastisch',
      boots: 'Elten · Terence S3'
    },
    // default = the scanned SKU, JUSTUS 1320 beige-schwarz
    colors: { ...workerTemplate.colors, helmet: '#1D1D1B', primary: '#B89B72', torso: '#BAAA90', trousers: '#1D1D1B', boots: '#1D1D1B' },
    palettes: {
      // FHB BENNET 820110 (sobral.ch 384-0155-2421-0), sampled from the shop photos
      torso: [
        { name: 'Beige', hex: '#BAAA90' },
        { name: 'Schwarz', hex: '#28272A' },
        { name: 'Anthrazit', hex: '#403D3E' },
        { name: 'Grau', hex: '#79797B' },
        { name: 'Weiss', hex: '#EAE8E9' },
        { name: 'Marine', hex: '#292D3E' },
        { name: 'Royalblau', hex: '#2D4178' },
        { name: 'Grün', hex: '#334E3E' },
        { name: 'Oliv', hex: '#424331' },
        { name: 'Rot', hex: '#891F2D' }
      ],
      helmet: [
        { name: 'Schwarz', hex: '#1D1D1B' },
        { name: 'Schwarz / Weiss', hex: '#2C292C' },
        { name: 'Charcoal', hex: '#5A6069' },
        { name: 'Charcoal / Weiss', hex: '#7A7E85' },
        { name: 'Weiss', hex: '#F5F6F7' },
        { name: 'Khaki', hex: '#9C9076' },
        { name: 'Braun / Khaki', hex: '#76635C' },
        { name: 'Braun / Graubraun', hex: '#4B4F3C' },
        { name: 'Navy', hex: '#2A3A54' },
        { name: 'Dark Navy / Navy', hex: '#1E2430' },
        { name: 'Navy / Weiss', hex: '#475167' },
        { name: 'Kobaltblau', hex: '#28609A' },
        { name: 'Rot', hex: '#D92B3A' },
        { name: 'Rot / Weiss', hex: '#DE4554' },
        { name: 'Neon Orange', hex: '#FF6B1A' },
        { name: 'Neon Gelb', hex: '#D9E546' }
      ],
      primary: [
        { name: 'Schwarz / Schwarz', hex: '#1D1D1B', secondary: '#1D1D1B' },
        { name: 'Beige / Schwarz', hex: '#B89B72', secondary: '#1D1D1B' },
        { name: 'Anthrazit / Schwarz', hex: '#3B4048', secondary: '#1D1D1B' },
        { name: 'Grau / Schwarz', hex: '#5C6D74', secondary: '#1D1D1B' },
        { name: 'Weiss / Anthrazit', hex: '#E8EAED', secondary: '#3B4048' },
        { name: 'Marine / Schwarz', hex: '#1A2232', secondary: '#1D1D1B' },
        { name: 'Royalblau / Schwarz', hex: '#24489A', secondary: '#1D1D1B' },
        { name: 'Grün / Schwarz', hex: '#225937', secondary: '#1D1D1B' },
        { name: 'Oliv / Schwarz', hex: '#3E4B3C', secondary: '#1D1D1B' },
        { name: 'Rot / Schwarz', hex: '#B82934', secondary: '#1D1D1B' }
      ],
      trousers: [
        { name: 'Schwarz', hex: '#1D1D1B' }
      ],
      boots: [
        { name: 'Schwarz', hex: '#1D1D1B' }
      ]
    },
    zones: scanZones({ helmet: true, helmetScale: 0.4, helmetLift: 0.012 })
  }),
  scanFigure(workerTemplate, {
    id: 'sobral_scan_elektriker',
    articleNumber: null,
    name: 'Komplett-Look Elektriker & Handwerk',
    sku: 'SOB-SCAN-ELEKTRIKER',
    frontPreview: resolveAssetUrl('/previews/scan-elektriker-front.png'),
    modelUrl: resolveAssetUrl('/models/sobral-scan-elektriker-v3.glb?v=7'),
    mobileModelUrl: resolveAssetUrl('/models/sobral-scan-elektriker-v3-mobile.glb?v=7'),
    preserveTextureRoles: ['boots'],
    // Garment pipeline v3 (scripts/garments/v3/looks/elektriker): clean shells
    // with PaintUV, CAD KASK PRIMERO AIR (no HI-VIZ decals), ADRIAN yoke /
    // storm flap / sleeve bands and LEO panels as 4K zone maps.
    fabricMask: {
      format: 'zones',
      url: resolveAssetUrl('/models/masks/elektriker-v3-zones.png?v=7'),
      detailUrl: resolveAssetUrl('/models/masks/elektriker-v3-detail.png?v=7'),
      shadeUrl: resolveAssetUrl('/models/masks/elektriker-v3-shade.png?v=7'),
      pbrUrl: resolveAssetUrl('/models/masks/elektriker-v3-pbr.png?v=7'),
      uvChannel: 1,
      roles: ['fabric_primary', 'trousers'],
      tapeColor: '#8E9491',
      shadeScale: 1.05
    },
    // Worker_neutral_upper is the HAJO hoodie jacket visible in the jacket opening.
    materialRoles: ['helmet', 'fabric_primary', 'torso', 'trousers', 'boots', 'neutral'],
    // The strip in the jacket opening ends at the collar; fragments above it sit on the jaw and neck
    // The scan baked a piece of the helmet's chin strap (dark red-brown) onto
    // the right jaw; it is painted out of the face photo at load.
    // Loose crumbs of that strap float around the jaw and neck.
    // open scan holes in the hands (seen through to the inside)
    fillHoles: [{ mesh: 'Worker_neutral', minAbsX: 0.2 }],
    textureRepairs: [{ mesh: 'Worker_neutral', center: [0.05, 0.695, 0.08], radius: 0.035, redRatio: 0.33 }],
    dropFragments: [
      { mesh: 'Worker_neutral_upper', center: [0.054, 0.7, 0.07], radius: 0.045 },
      { mesh: 'Worker_neutral', center: [0.054, 0.7, 0.07], radius: 0.045, maxSize: 20 }
    ],
    torsoParts: [{ mesh: 'Worker_neutral_upper', yMax: 0.675 }],
    articles: ['primary', 'helmet', 'trousers'],
    outfitNames: { torso: 'Hoodie-Jacke' },
    outfitBrands: {
      helmet: 'KASK · PRIMERO AIR EN 397',
      primary: 'FHB · ADRIAN Winterjacke',
      torso: 'FHB · HAJO Hoodie-Jacke mit Webpelz',
      trousers: 'FHB · LEO Arbeitshose elastisch',
      boots: 'Lowa / Elten · RENEGADE Work'
    },
    colors: { ...workerTemplate.colors, helmet: '#FF6B00', primary: '#5C6D74', torso: '#191816', trousers: '#63656A', boots: '#1D1D1B' },
    palettes: {
      // FHB HAJO 820140 (sobral.ch 384-0155-2391-0), sampled from the shop photos
      torso: [
        { name: 'Schwarz', hex: '#191816' },
        { name: 'Anthrazit', hex: '#474142' },
        { name: 'Marine', hex: '#22273D' },
        { name: 'Oliv', hex: '#4D4B37' }
      ],
      helmet: [
        { name: 'Orange', hex: '#FF6B00' },
        { name: 'Weiss', hex: '#EBEBEB' },
        { name: 'Gelb', hex: '#F0C300' },
        { name: 'Blau', hex: '#1B5B9E' },
        { name: 'Royal', hex: '#21409A' },
        { name: 'Rot', hex: '#C22328' },
        { name: 'Grün', hex: '#1E5E1E' },
        { name: 'Britisch-Grün', hex: '#1D3B2A' },
        { name: 'Anthrazit', hex: '#3B4048' },
        { name: 'Light-Grey', hex: '#B8BDC4' }
      ],
      // two-tone FHB colours: hex = main fabric, secondary = contrast panels
      // (ADRIAN yoke / upper sleeves, LEO side and knee panels)
      primary: [
        { name: 'Grau / Schwarz', hex: '#5C6D74', secondary: '#1D1D1B' },
        { name: 'Marine / Schwarz', hex: '#1A2232', secondary: '#1D1D1B' },
        { name: 'Schwarz', hex: '#1D1D1B', secondary: '#1D1D1B' },
        { name: 'Anthrazit / Schwarz', hex: '#2F353D', secondary: '#1D1D1B' },
        { name: 'Weiss / Anthrazit', hex: '#E8EAED', secondary: '#2F353D' },
        { name: 'Beige / Schwarz', hex: '#B89B72', secondary: '#1D1D1B' },
        { name: 'Royalblau / Schwarz', hex: '#24489A', secondary: '#1D1D1B' },
        { name: 'Grün / Schwarz', hex: '#225937', secondary: '#1D1D1B' },
        { name: 'Oliv / Schwarz', hex: '#3E4B3C', secondary: '#1D1D1B' },
        { name: 'Rot / Schwarz', hex: '#B82934', secondary: '#1D1D1B' }
      ],
      // LEO grey from the sobral.ch photo (#6A6B6F, same studio offset as ADRIAN)
      trousers: [
        { name: 'Grau / Schwarz', hex: '#63656A', secondary: '#1D1D1B' },
        { name: 'Marine / Schwarz', hex: '#1A2232', secondary: '#1D1D1B' },
        { name: 'Schwarz', hex: '#1D1D1B', secondary: '#1D1D1B' },
        { name: 'Anthrazit / Schwarz', hex: '#2F353D', secondary: '#1D1D1B' },
        { name: 'Weiss / Anthrazit', hex: '#E8EAED', secondary: '#2F353D' },
        { name: 'Beige / Schwarz', hex: '#B89B72', secondary: '#1D1D1B' },
        { name: 'Royalblau / Schwarz', hex: '#24489A', secondary: '#1D1D1B' },
        { name: 'Grün / Schwarz', hex: '#225937', secondary: '#1D1D1B' },
        { name: 'Oliv / Schwarz', hex: '#3E4B3C', secondary: '#1D1D1B' },
        { name: 'Rot / Schwarz', hex: '#B82934', secondary: '#1D1D1B' }
      ],
      boots: [
        { name: 'Schwarz', hex: '#1D1D1B' }
      ]
    },
    zones: scanZones({ helmet: true })
  })
);

// Independent reference-textured Qrux outfit. Its texture colorways and asset
// URLs remain separate from the approved cleaned Strassenbau scan.
const strassenbauTemplate = DEFAULT_PRODUCTS.find(product => product.id === 'sobral_scan_strassenbau');
const qruxTexture = name => ({
  desktop: resolveAssetUrl(`/textures/qrux/qrux-${name}.jpg`),
  mobile: resolveAssetUrl(`/textures/qrux/qrux-${name}-mobile.jpg`)
});
DEFAULT_PRODUCTS.push(scanFigure(strassenbauTemplate, {
  id: 'sobral_scan_qrux',
  name: 'Komplett-Look SYNQ Qrux (Originaldesign)',
  sku: 'SOB-SCAN-QRUX',
  sourceProductUrl: 'https://sobral.ch/de/160-0019-9554-0.html',
  jacketArticleNumber: '708WA2L2N',
  hideDefaultBackLogo: true,
  fabricMask: null,
  preserveTextureRoles: [],
  plainSkin: ['Worker_neutral_hands'],
  plainSkinSoft: true,
  fillHoles: [],
  textureRepairs: [
    // Unpainted dark navy patches inside the left and right hood/collar folds next to the neck.
    { mesh: 'Worker_fabric_primary', center: [-0.09, 0.656, 0.005], radius: 0.038, darkMaxLum: 0.28, redShare: 0.2, blend: 0.014 },
    { mesh: 'Worker_fabric_primary', center: [0.088, 0.656, 0.005], radius: 0.038, darkMaxLum: 0.28, redShare: 0.2, blend: 0.014 },
    // Dark navy strip hugging the front/side rim of the collar just above the inner shirt.
    { mesh: 'Worker_fabric_primary', center: [-0.056, 0.658, 0.040], radius: 0.036, darkMaxLum: 0.28, redShare: 0.2, blend: 0.014 },
    { mesh: 'Worker_fabric_primary', center: [0.056, 0.658, 0.040], radius: 0.036, darkMaxLum: 0.28, redShare: 0.2, blend: 0.014 },
    // Yellow-green hi-vis bleed and dark collar seam baked onto the lower sides of the neck (below the chinstrap).
    { mesh: 'Worker_neutral', center: [-0.052, 0.652, 0.028], radius: 0.024, greenBleed: true, redShare: 0.12, blend: 0.016 },
    { mesh: 'Worker_neutral', center: [0.052, 0.652, 0.028], radius: 0.024, greenBleed: true, redShare: 0.12, blend: 0.016 },
    { mesh: 'Worker_neutral', center: [-0.048, 0.648, 0.038], radius: 0.020, darkMaxLum: 0.20, redShare: 0.15, blend: 0.016 },
    { mesh: 'Worker_neutral', center: [0.048, 0.648, 0.038], radius: 0.020, darkMaxLum: 0.20, redShare: 0.15, blend: 0.016 }
  ],
  materialRoles: ['helmet', 'fabric_primary', 'torso', 'trousers', 'boots', 'neutral'],
  outfitNames: { ...strassenbauTemplate.outfitNames },
  modelUrl: resolveAssetUrl('/models/sobral-scan-qrux-clean-hands-helmet-trim.glb?v=1'),
  mobileModelUrl: resolveAssetUrl('/models/sobral-scan-qrux-mobile-clean-hands.glb?v=1'),
  frontPreview: resolveAssetUrl('/previews/scan-qrux-front.png'),
  outfitBrands: { ...strassenbauTemplate.outfitBrands, primary: 'SYNQ · Qrux Warnschutz-Winterjacke' },
  colors: { ...strassenbauTemplate.colors, primary: '#E4F21C' },
  palettes: {
    ...strassenbauTemplate.palettes,
    primary: [
      { name: 'Leuchtgelb / Marineblau', hex: '#E4F21C' },
      { name: 'Leuchtgelb / Schwarz', hex: '#EDF801' },
      { name: 'Leuchtrot / Schwarz', hex: '#FD062B' },
      { name: 'Leuchtorange / Marineblau', hex: '#FE5500' }
    ]
  },
  materialColorways: {
    primary: {
      '#e4f21c': { desktop: null, mobile: null }, // Default texture is embedded in the GLB.
      '#edf801': qruxTexture('yellow-black'),
      '#fd062b': qruxTexture('red-black'),
      '#fe5500': qruxTexture('orange-navy')
    },
    // Beaqon panels follow the product photos, not dark scan/crease artifacts.
    trousers: {
      '#e4f21c': {
        desktop: resolveAssetUrl('/textures/qrux/qrux-beaqon-trousers-clean.webp?v=1'),
        mobile: resolveAssetUrl('/textures/qrux/qrux-beaqon-trousers-clean-mobile.webp?v=1')
      },
      '#edf801': {
        desktop: resolveAssetUrl('/textures/qrux/qrux-beaqon-trousers-yellow-black.webp?v=1'),
        mobile: resolveAssetUrl('/textures/qrux/qrux-beaqon-trousers-yellow-black-mobile.webp?v=1')
      },
      '#fd062b': {
        desktop: resolveAssetUrl('/textures/qrux/qrux-beaqon-trousers-red-black.webp?v=1'),
        mobile: resolveAssetUrl('/textures/qrux/qrux-beaqon-trousers-red-black-mobile.webp?v=1')
      },
      '#fe5500': {
        desktop: resolveAssetUrl('/textures/qrux/qrux-beaqon-trousers-orange-navy.webp?v=1'),
        mobile: resolveAssetUrl('/textures/qrux/qrux-beaqon-trousers-orange-navy-mobile.webp?v=1')
      }
    }
  }
}));

// The plain Strassenbau look stays only as the template of QRUX (same scan,
// same outfit): one hi-vis figure in the catalog, the one with the real stripes.
DEFAULT_PRODUCTS.splice(DEFAULT_PRODUCTS.indexOf(strassenbauTemplate), 1);

// Local-only comparison links for the worker bake trials. Keep this after scan
// templates are copied so the query cannot alter another product's model.
if (import.meta.env?.DEV && typeof window !== 'undefined') {
  const workerTrials = { '20': '20', '10': '10', '5': '05', '2.5': '02p5', '1': '01', '0.5': '00p5' };
  const trial = new URLSearchParams(window.location.search).get('workerTrial');
  if (Object.hasOwn(workerTrials, trial)) {
    const worker = DEFAULT_PRODUCTS.find(product => product.id === 'sobral_worker');
    worker.modelUrl = resolveAssetUrl(`/models/sobral-worker-desktop-crease-baked-${workerTrials[trial]}pct-normal1024-draco-jpeg90-webp90.glb`);
  }
}

export class ProductCatalog {
  constructor() {
    this.storageKey = 'sobral_custom_products';
    this.activeProductIdKey = 'sobral_active_product_id';
    this.products = this.loadProducts();
    const storedActiveId = localStorage.getItem(this.activeProductIdKey);
    this.activeProductId = this.products.some(product => product.id === storedActiveId) ? storedActiveId : this.products[0].id;
    this.listeners = [];
  }

  loadProducts() {
    try {
      const saved = localStorage.getItem(this.storageKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          // Merge defaults with custom products, excluding any obsolete person mannequin
          const customOnly = parsed.filter(p => !['sobral_person_01', 'sobral_worker_comparison', 'sobral_scan_strassenbau'].includes(p.id) && !DEFAULT_PRODUCTS.some(d => d.id === p.id));
          return [...DEFAULT_PRODUCTS, ...customOnly];
        }
      }
    } catch (e) {
      console.warn('Failed to load products from localStorage:', e);
    }
    return [...DEFAULT_PRODUCTS];
  }

  saveProducts() {
    try {
      localStorage.setItem(this.storageKey, JSON.stringify(this.products));
    } catch (e) {
      console.warn('Failed to save products:', e);
    }
  }

  async hydrateOfflineModels() {
    for (const p of this.products) {
      try {
        const savedBlobUrl = await ModelStorage.getModelBlobUrl(p.id);
        if (savedBlobUrl) {
          p.modelUrl = savedBlobUrl;
        }
        const savedFront = await ModelStorage.getImage(`${p.id}_front`);
        if (savedFront) {
          p.frontPreview = savedFront;
        }
        const savedBack = await ModelStorage.getImage(`${p.id}_back`);
        if (savedBack) {
          p.backPreview = savedBack;
        }
      } catch (e) {
        console.warn('Hydration error for product:', p.id, e);
      }
    }
  }

  getProducts() {
    return this.products;
  }

  getProductById(id) {
    if (!id) return null;
    return this.products.find(p => p.id === id || p.articleNumber === id) || null;
  }

  getActiveProduct() {
    return this.products.find(p => p.id === this.activeProductId) || this.products[0];
  }

  setActiveProduct(id) {
    const found = this.products.find(p => p.id === id);
    if (found) {
      this.activeProductId = id;
      localStorage.setItem(this.activeProductIdKey, id);
      this.notifyListeners();
    }
  }

  addProduct(newProductData) {
    const id = 'custom_prod_' + Date.now();
    const product = {
      id,
      name: newProductData.name || 'Neues Produkt',
      category: newProductData.category || 'tops',
      categoryName: newProductData.categoryName || 'T-Shirts & Trikots',
      price: newProductData.price || '49.00 €',
      sku: newProductData.sku || `SOB-CUST-${Math.floor(100 + Math.random() * 900)}`,
      silhouette: newProductData.silhouette || 'tshirt',
      baseColor: newProductData.baseColor || '#242935',
      modelUrl: newProductData.modelUrl || '/shirt_baked.glb',
      frontPreview: newProductData.frontPreview || null,
      backPreview: newProductData.backPreview || null,
      textureUrl: newProductData.textureUrl || null,
      zones: newProductData.zones || DEFAULT_PRODUCTS[0].zones,
      createdAt: new Date().toISOString()
    };

    this.products.push(product);
    this.saveProducts();
    this.setActiveProduct(id);
    return product;
  }

  deleteProduct(id) {
    // Only allow deleting custom products
    if (DEFAULT_PRODUCTS.some(d => d.id === id)) return false;
    this.products = this.products.filter(p => p.id !== id);
    this.saveProducts();
    if (this.activeProductId === id) {
      this.setActiveProduct(this.products[0].id);
    } else {
      this.notifyListeners();
    }
    return true;
  }

  onProductChange(callback) {
    this.listeners.push(callback);
  }

  notifyListeners() {
    const active = this.getActiveProduct();
    this.listeners.forEach(cb => cb(active));
  }
}
