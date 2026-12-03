/**
 * Sobral Workwear Product Color Palettes
 *
 * Central place to adjust available colors per model (no extra UI configurator needed).
 * Per-product lists below are sourced from existing products on sobral-stage.break-prime.cc
 * (excluding any colors not carried by Sobral).
 *
 * How to adjust colors later in code:
 * - Edit the product's entry in `PRODUCT_PALETTES` keyed by product `id` (see `src/core/products.js`).
 * - Add/remove `{ name, hex }` items in the zone array (`primary`, `accent`, `collar`,
 *   or `helmet` / `trousers` / `boots` for the Komplett-Outfit).
 */

export const BASE_PALETTES = {
  helmet: [
    { name: 'Gelb', hex: '#FFCF24' },
    { name: 'Blau', hex: '#1E63B8' },
    { name: 'Weiss', hex: '#F5F6F7' },
    { name: 'Orange', hex: '#FF6B00' },
    { name: 'Rot', hex: '#B82934' },
    { name: 'Grün', hex: '#1E5E1E' },
    { name: 'Schwarz', hex: '#1D1D1B' }
  ],
  beanie: [
    { name: 'Marineblau', hex: '#121624' },
    { name: 'Grau', hex: '#5A6069' },
    { name: 'Schwarz', hex: '#1D1D1B' }
  ],
  tops: [
    { name: 'Marineblau', hex: '#242935' },
    { name: 'Schwarz', hex: '#1D1D1B' },
    { name: 'Dunkelgrau', hex: '#4A5058' },
    { name: 'Kornblumenblau', hex: '#284282' },
    { name: 'Rot', hex: '#B82934' },
    { name: 'Weiss', hex: '#F5F6F7' },
    { name: 'Grau', hex: '#6E747C' }
  ],
  jacket: [
    { name: 'Schwarz', hex: '#15171A' },
    { name: 'Dunkel Marineblau', hex: '#1F2A3C' },
    { name: 'Dunkelgrau', hex: '#3F454E' },
    { name: 'Grau', hex: '#5C626B' },
    { name: 'Olivegrün', hex: '#3E4B3C' }
  ],
  trousers: [
    { name: 'Marineblau', hex: '#1A2232' },
    { name: 'Schwarz', hex: '#1D1D1B' },
    { name: 'Grau', hex: '#5A6069' },
    { name: 'Waldgrün', hex: '#2D4436' },
    { name: 'Kornblumenblau', hex: '#284282' },
    { name: 'Nougat', hex: '#7D6246' }
  ],
  boots: [
    { name: 'Schwarz', hex: '#1D1D1B' },
    { name: 'Grau', hex: '#5A6069' },
    { name: 'Dunkelbraun', hex: '#5C3D24' }
  ],
  accent: [
    { name: 'Sobral Orange', hex: '#FF4400' },
    { name: 'Warn-Gelb', hex: '#FFCF24' },
    { name: 'Rot', hex: '#B82934' },
    { name: 'Weiss', hex: '#F5F6F7' },
    { name: 'Schwarz', hex: '#1D1D1B' },
    { name: 'Grau', hex: '#5C626B' }
  ],
  collar: [
    { name: 'Marineblau', hex: '#242935' },
    { name: 'Schwarz', hex: '#1D1D1B' },
    { name: 'Grau', hex: '#5A6069' },
    { name: 'Weiss', hex: '#F5F6F7' }
  ]
};

/**
 * Per-product colorways collected from sobral-stage.break-prime.cc catalog data.
 */
export const PRODUCT_PALETTES = {
  // Komplett-Look: KASK Helm + Blåkläder 3379 Oberteil + Blåkläder 1750 Hose + Boots
  sobral_worker: {
    helmet: [
      { name: 'Gelb', hex: '#FFCF24' },
      { name: 'Blau', hex: '#1E63B8' },
      { name: 'Royal', hex: '#21409A' },
      { name: 'Weiss', hex: '#F5F6F7' },
      { name: 'Orange', hex: '#FF6B00' },
      { name: 'Rot', hex: '#B82934' },
      { name: 'Grün', hex: '#1E5E1E' },
      { name: 'Anthrazit', hex: '#3B4048' },
      { name: 'Schwarz', hex: '#1D1D1B' }
    ],
    primary: [
      { name: 'Marineblau / Grau', hex: '#242935' },
      { name: 'Dunkel Marineblau / Schwarz', hex: '#1B2034' },
      { name: 'Kornblumenblau / Schwarz', hex: '#284282' },
      { name: 'Rot / Schwarz', hex: '#B82934' },
      { name: 'Dunkelgrau / Schwarz', hex: '#4B515A' },
      { name: 'Schwarz / Dunkelgrau', hex: '#1D1D1B' },
      { name: 'Weiss / Dunkelgrau', hex: '#F5F6F7' }
    ],
    trousers: BASE_PALETTES.trousers,
    boots: BASE_PALETTES.boots
  },

  // Blåkläder 3379 (3379-203379)
  sobral_workwear_tshirt: {
    primary: [
      { name: 'Schwarz / Dunkelgrau', hex: '#121316' },
      { name: 'Marineblau / Grau', hex: '#242935' },
      { name: 'Dunkel Marineblau / Schwarz', hex: '#1B2034' },
      { name: 'Kornblumenblau / Schwarz', hex: '#284282' },
      { name: 'Rot / Schwarz', hex: '#B82934' },
      { name: 'Dunkelgrau / Schwarz', hex: '#4B515A' },
      { name: 'Weiss / Dunkelgrau', hex: '#F5F6F7' }
    ],
    accent: BASE_PALETTES.accent,
    collar: BASE_PALETTES.collar,
    secondary: BASE_PALETTES.accent
  },

  // Blåkläder 3300 - T-Shirt (3300-203300 / 115.0333.0000_0)
  sobral_3300: {
    primary: [
      { name: 'Marineblau (8800)', hex: '#243249' },
      { name: 'Marineblau (8600)', hex: '#1B2436' },
      { name: 'Schwarz (9900)', hex: '#1D1D1B' },
      { name: 'Schwarz Melange', hex: '#2C2D30' },
      { name: 'Dunkelgrau (9800)', hex: '#4A5058' },
      { name: 'Grau (9400)', hex: '#6E747C' },
      { name: 'Grau (9000)', hex: '#888C94' },
      { name: 'Mittelgrau', hex: '#9CA3AF' },
      { name: 'Kornblumenblau (8500)', hex: '#284282' },
      { name: 'Rot (5600)', hex: '#B82934' },
      { name: 'Weiss (1000)', hex: '#F5F6F7' }
    ],
    collar: BASE_PALETTES.collar
  },

  // Blåkläder 3340 - Sweatshirt Pro (3340-203340 / 115.0333.4000_0)
  sobral_3340: {
    primary: [
      { name: 'Mittelgrau', hex: '#C4C7C9' },
      { name: 'Marineblau (8600)', hex: '#242935' },
      { name: 'Marineblau (8900)', hex: '#1F2A3E' },
      { name: 'Dunkel Marineblau', hex: '#181F30' },
      { name: 'Schwarz (9900)', hex: '#1D1D1B' },
      { name: 'Dunkelgrau (9800)', hex: '#525760' },
      { name: 'Grau (9400)', hex: '#6E747C' },
      { name: 'Kornblumenblau (8500)', hex: '#284282' },
      { name: 'Rot (5600)', hex: '#B82934' },
      { name: 'Waldgrün', hex: '#2D4436' },
      { name: 'Hellgrün', hex: '#6BA353' },
      { name: 'Helles Nougat', hex: '#B39B7D' },
      { name: 'Naturweiss', hex: '#EDEAE2' },
      { name: 'Weiss (1000)', hex: '#F5F6F7' }
    ],
    collar: [
      { name: 'Grau', hex: '#ADAFB1' },
      ...BASE_PALETTES.collar.filter(c => c.name !== 'Grau')
    ]
  },

  // Blåkläder 3362 - Sweatjacke mit Reissverschluss (3362-203362 / 115.0333.6200_0)
  sobral_3362: {
    primary: [
      { name: 'Dunkel Marineblau / Schwarz', hex: '#1C2430' },
      { name: 'Schwarz / Dunkelgrau (9998)', hex: '#1D1D1B' },
      { name: 'Grau / Schwarz (9699)', hex: '#5C626B' },
      { name: 'Olivegrün / Schwarz', hex: '#3E4B3C' },
      { name: 'Schwarz / Rot (9956)', hex: '#B82934' },
      { name: 'Schwarz / Gelb (9933)', hex: '#F5CE32' },
      { name: 'Dunkel Marineblau / Gelb', hex: '#283B5E' },
      { name: 'Dunkel Marineblau / High-Vis Gelb', hex: '#243B55' },
      { name: 'Weiss / Dunkelgrau (1098)', hex: '#F5F6F7' }
    ],
    collar: BASE_PALETTES.collar
  },

  // Blåkläder 3366 - Sweatshirt mit Kapuze (3366-203366 / 115.0333.6600_0)
  sobral_3366: {
    primary: [
      { name: 'Dunkel Marineblau', hex: '#181E28' },
      { name: 'Marineblau (8800)', hex: '#243249' },
      { name: 'Schwarz (9900)', hex: '#1D1D1B' },
      { name: 'Grau (9400)', hex: '#5C626B' },
      { name: 'Mittelgrau', hex: '#9CA3AF' }
    ],
    accent: BASE_PALETTES.accent,
    collar: BASE_PALETTES.collar
  },

  // Blåkläder 4890 - Leichte gefütterte Funktionsjacke (4890-204890 / 115.0348.9000_0)
  sobral_4890: {
    primary: [
      { name: 'Schwarz (9900)', hex: '#15171A' },
      { name: 'Dunkel Marineblau / Schwarz', hex: '#1F2A3C' },
      { name: 'Dunkelgrau / Schwarz (9899)', hex: '#3F454E' },
      { name: 'Grau / Schwarz (9699)', hex: '#747785' },
      { name: 'Schwarz / Grau (9994)', hex: '#28272C' },
      { name: 'Olivegrün / Schwarz', hex: '#4B5343' },
      { name: 'Schwarz / Kornblumenblau', hex: '#284282' },
      { name: 'Schwarz / Rot (9956)', hex: '#B82934' },
      { name: 'Schwarz / High-Vis Rot', hex: '#DC2626' },
      { name: 'Schwarz / Gelb (9933)', hex: '#F5CE32' },
      { name: 'Dunkel Marineblau / High-Vis Gelb', hex: '#243B55' },
      { name: 'Weiss / Dunkelgrau (1098)', hex: '#DDDCE1' }
    ],
    accent: BASE_PALETTES.accent
  },

  // Blåkläder 1750 - Handwerker Arbeitshose (1750-201750 / 115.0317.5000_0)
  sobral_1750: {
    primary: [
      { name: 'Marineblau (8600)', hex: '#1A2232' },
      { name: 'Marineblau / Schwarz (8999)', hex: '#2E3035' },
      { name: 'Schwarz (9900)', hex: '#1D1D1B' },
      { name: 'Grau (9600)', hex: '#5A6069' },
      { name: 'Waldgrün / Schwarz', hex: '#2D4436' },
      { name: 'Kornblau / Schwarz', hex: '#314678' },
      { name: 'Nougat / Schwarz', hex: '#7D6246' }
    ]
  },

  // Blåkläder 1751 - Handwerker Arbeitshose (1751-201751 / 115.0317.5100_0)
  sobral_1751: {
    primary: [
      { name: 'Schwarz (9900)', hex: '#1D1D1B' },
      { name: 'Marineblau (8600)', hex: '#1A2232' },
      { name: 'Marineblau / Schwarz (8999)', hex: '#2E3035' },
      { name: 'Grau (9600)', hex: '#5A6069' },
      { name: 'Waldgrün / Schwarz', hex: '#2D4436' },
      { name: 'Kornblau / Schwarz', hex: '#314678' },
      { name: 'Nougat / Schwarz', hex: '#7D6246' }
    ]
  },

  // Blåkläder 2003 - Wintermütze (2003-202003 / 115.0320.0300_0)
  sobral_2003: {
    primary: BASE_PALETTES.beanie,
    accent: BASE_PALETTES.accent,
    collar: BASE_PALETTES.beanie
  },

  // KASK Schutzhelm PRIMERO AIR EN 397 (Sobral Prod variants)
  sobral_whe00113: {
    primary: [
      { name: 'Weiss', hex: '#E2E5E8' },
      { name: 'Gelb', hex: '#FFCF24' },
      { name: 'Blau', hex: '#1E63B8' },
      { name: 'Royal', hex: '#21409A' },
      { name: 'Orange', hex: '#FF6B00' },
      { name: 'Rot', hex: '#B82934' },
      { name: 'Grün', hex: '#1E5E1E' },
      { name: 'Britisch-Grün', hex: '#1D3B2A' },
      { name: 'Anthrazit', hex: '#3B4048' },
      { name: 'Light-Grey', hex: '#B8BDC4' }
    ],
    accent: BASE_PALETTES.accent,
    collar: [
      { name: 'Schwarz', hex: '#1E2024' },
      { name: 'Grau', hex: '#5A6069' },
      { name: 'Weiss', hex: '#F5F6F7' }
    ]
  },

  // HAKRO Poloshirt Classic (124.1375.1959_0)
  sobral_hakro_polo: {
    primary: [
      { name: 'Royalblau', hex: '#284282' },
      { name: 'Marine', hex: '#1D2942' },
      { name: 'Schwarz', hex: '#1D1D1B' },
      { name: 'Anthrazit', hex: '#4B515A' },
      { name: 'Titan', hex: '#636870' },
      { name: 'Graphit', hex: '#3A3E44' },
      { name: 'Karbongrau', hex: '#52565E' },
      { name: 'Grau Meliert', hex: '#9CA3AF' },
      { name: 'Ash Meliert', hex: '#C8CCD2' },
      { name: 'Weiss', hex: '#F5F6F7' },
      { name: 'Rot', hex: '#B82934' },
      { name: 'Weinrot', hex: '#6D1D2E' },
      { name: 'Orange', hex: '#FF5E14' },
      { name: 'Sonne', hex: '#F5B700' },
      { name: 'Tanne', hex: '#1E4231' },
      { name: 'Kellygrün', hex: '#267A3E' },
      { name: 'Tinte', hex: '#182438' },
      { name: 'Eisblau', hex: '#9EC5E6' },
      { name: 'Malibublau', hex: '#3D82C4' }
    ],
    collar: BASE_PALETTES.collar
  }
};

/**
 * Resolves the color palette for a product and zone, checking in order:
 * 1. Explicit `product.palettes[zoneId]` override
 * 2. `PRODUCT_PALETTES[product.id][zoneId]`
 * 3. Category / silhouette / zone fallback in `BASE_PALETTES`
 */
export function getProductZonePalette(product, zoneId = 'primary') {
  if (product?.palettes?.[zoneId]?.length) {
    return product.palettes[zoneId];
  }

  const perProduct = product?.id ? PRODUCT_PALETTES[product.id] : null;
  if (perProduct?.[zoneId]?.length) {
    return perProduct[zoneId];
  }

  if (zoneId === 'helmet') return BASE_PALETTES.helmet;
  if (zoneId === 'trousers') return BASE_PALETTES.trousers;
  if (zoneId === 'boots') return BASE_PALETTES.boots;
  if (zoneId === 'accent') return BASE_PALETTES.accent;
  if (zoneId === 'collar') return BASE_PALETTES.collar;

  if (product?.silhouette === 'beanie') return BASE_PALETTES.beanie;
  if (product?.silhouette === 'helmet' || product?.category === 'headwear') return BASE_PALETTES.helmet;
  if (product?.silhouette === 'trousers' || product?.category === 'bottoms') return BASE_PALETTES.trousers;
  if (product?.silhouette === 'shoes' || product?.category === 'shoes') return BASE_PALETTES.boots;
  if (product?.silhouette === 'jacket') return BASE_PALETTES.jacket;

  return BASE_PALETTES.tops;
}

/**
 * Looks up a readable German color name for a HEX color within a product/zone palette.
 */
export function findColorName(hex, product = null, zoneId = 'primary') {
  if (!hex) return '';
  const target = hex.toLowerCase();
  const palette = getProductZonePalette(product, zoneId);
  const directMatch = palette.find(item => item.hex.toLowerCase() === target);
  if (directMatch) return directMatch.name;

  for (const list of Object.values(BASE_PALETTES)) {
    const fallbackMatch = list.find(item => item.hex.toLowerCase() === target);
    if (fallbackMatch) return fallbackMatch.name;
  }

  return 'Individueller Farbton';
}
