import { getZoneName } from '../core/textureEngine.js';
import { DEFAULT_LOGOS, getLogoDataUrl } from '../core/defaultLogos.js';

export const FIGMA_FONTS = [
  { name: 'Neue DIN', value: "'Neue DIN', 'Space Grotesk', sans-serif" },
  { name: 'Impact', value: "'Impact', 'Arial Black', sans-serif" },
  { name: 'Arial Standard', value: "'Arial', sans-serif" },
  { name: 'Stencil Pro', value: "'Stencil', sans-serif" }
];

export const TEXT_PALETTES = [
  { name: 'Schwarz', hex: '#000000' },
  { name: 'Weiss', hex: '#FFFFFF' },
  { name: 'Sobral Orange', hex: '#FF4400' },
  { name: 'Signalgelb', hex: '#FFCF24' },
  { name: 'Rot', hex: '#DC2626' },
  { name: 'Blau', hex: '#283B79' },
  { name: 'Silber', hex: '#E5E7EB' }
];

export const ARTICLE_TARGETS = [
  { id: 'primary', name: 'Oberteil' },
  { id: 'helmet', name: 'Kopfschutz' },
  { id: 'trousers', name: 'Arbeitshose' }
];

export const ARTICLE_ZONES = {
  primary: [
    { key: 'chest_left', name: 'Brust links' },
    { key: 'chest_right', name: 'Brust rechts' },
    { key: 'chest_center', name: 'Brustmitte' },
    { key: 'back_top', name: 'Rücken oben' },
    { key: 'back_center', name: 'Rücken groß' },
    { key: 'sleeve_left', name: 'Ärmel links' },
    { key: 'sleeve_right', name: 'Ärmel rechts' }
  ],
  helmet: [
    { key: 'helmet_front', name: 'Vorne (Stirn)' },
    { key: 'helmet_back', name: 'Hinten (Nacken)' },
    { key: 'helmet_left', name: 'Links' },
    { key: 'helmet_right', name: 'Rechts' }
  ],
  trousers: [
    { key: 'trousers_thigh_left', name: 'Oberschenkel links' },
    { key: 'trousers_thigh_right', name: 'Oberschenkel rechts' },
    { key: 'trousers_pocket_back', name: 'Gesäßtasche' }
  ]
};

export const SOBRAL_PRESET_LOGOS = DEFAULT_LOGOS.map((logo, idx) => ({
  id: logo.id || `logo_preset_${idx}`,
  name: logo.name,
  src: getLogoDataUrl(logo)
}));

const ICON_TEXT = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 7 4 4 20 4 20 7"/><line x1="9" y1="20" x2="15" y2="20"/><line x1="12" y1="4" x2="12" y2="20"/></svg>';
const ICON_EYE = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
const ICON_EYE_OFF = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';
const ICON_COPY = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>';
const ICON_TRASH = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>';

const escapeHtml = (value) => String(value ?? '')
  .replace(/&/g, '&amp;')
  .replace(/</g, '&lt;')
  .replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;');

/**
 * One "Elemente" tab for texts and logos, shown as a layer list.
 * Clicking a layer selects it (same selection as in the 3D view); the selected
 * element's settings are shown below the list.
 */
export class ElementsPanel {
  constructor(containerElement, state, onUpdate, onSelect, { findPlacement } = {}) {
    this.container = containerElement;
    this.state = state;
    this.onUpdate = onUpdate;
    this.onSelect = onSelect;
    // (type, item) => { zone, offsetX, offsetY } | null: a free spot on the model (viewer)
    this.findPlacement = findPlacement;
    // null | 'add' | 'replace'
    this.logoPickerMode = null;

    this.render();
  }

  getElements() {
    const texts = (this.state.texts || []).map(item => ({ type: 'text', item }));
    const logos = (this.state.logos || []).map(item => ({ type: 'logo', item }));
    return [...logos, ...texts];
  }

  getSelected() {
    const id = this.state.selectedItemId;
    if (!id) return null;
    const text = (this.state.texts || []).find(t => t.id === id);
    if (text) return { type: 'text', item: text };
    const logo = (this.state.logos || []).find(l => l.id === id);
    if (logo) return { type: 'logo', item: logo };
    return null;
  }

  getTargetArticles() {
    const activeProduct = this.state.activeProduct || { silhouette: 'worker' };
    if (Array.isArray(activeProduct.articles)) {
      return ARTICLE_TARGETS.filter(article => activeProduct.articles.includes(article.id));
    }
    if (activeProduct.silhouette === 'worker' || activeProduct.category === 'outfits') {
      return ARTICLE_TARGETS;
    }
    if (activeProduct.silhouette === 'helmet' || activeProduct.category === 'headwear') {
      return [ARTICLE_TARGETS[1]];
    }
    if (activeProduct.silhouette === 'trousers' || activeProduct.category === 'bottoms') {
      return [ARTICLE_TARGETS[2]];
    }
    return [ARTICLE_TARGETS[0]];
  }

  // Article a zone belongs to, from the product's zone definition (target mesh) or the zone key
  articleOfZone(zoneKey) {
    const targets = this.getTargetArticles();
    if (targets.length === 1) return targets[0].id;
    const def = this.state.activeProduct?.zones?.[zoneKey];
    const hint = `${zoneKey || ''} ${def?.targetMesh || ''}`.toLowerCase();
    let article = 'primary';
    if (/helmet|crown/.test(hint)) article = 'helmet';
    else if (/trousers|thigh|leg_/.test(hint)) article = 'trousers';
    return targets.some(t => t.id === article) ? article : targets[0].id;
  }

  // Placement options of an article: the active product's own zones, else the generic list
  getZones(article) {
    const productZones = this.state.activeProduct?.zones;
    if (productZones && Object.keys(productZones).length) {
      const generic = Object.values(ARTICLE_ZONES).flat();
      const zones = Object.entries(productZones)
        .filter(([key]) => this.articleOfZone(key) === article)
        .map(([key, def]) => ({ key, name: generic.find(z => z.key === key)?.name || def.name || getZoneName(key) }));
      if (zones.length) return zones;
    }
    return ARTICLE_ZONES[article] || ARTICLE_ZONES.primary;
  }

  // Keep targetArticle in line with the zone (zones change when elements are dragged on the model)
  syncArticle(item) {
    if (item.zone) item.targetArticle = this.articleOfZone(item.zone);
    return item.targetArticle || this.getTargetArticles()[0].id;
  }

  // First zone of the article that no other element uses yet, so new elements do not overlap.
  findFreeZone(article, preferred = []) {
    const valid = this.getZones(article).map(z => z.key);
    const candidates = [...preferred.filter(z => valid.includes(z)), ...valid];
    const used = new Set(this.getElements().map(e => e.item.zone));
    return candidates.find(z => !used.has(z)) || candidates[0];
  }

  resolveZoneName(item) {
    return this.getZones(this.syncArticle(item)).find(z => z.key === item.zone)?.name || getZoneName(item.zone);
  }

  resolveArticleName(item) {
    return ARTICLE_TARGETS.find(a => a.id === this.syncArticle(item))?.name || 'Oberteil';
  }

  select(id) {
    if (this.onSelect) this.onSelect(id);
    this.render();
  }

  render() {
    const elements = this.getElements();
    const selected = this.getSelected();

    this.container.innerHTML = `
      <div class="figma-subpanel-wrapper elements-panel">
        <div class="figma-panel-header">
          <h3 class="figma-panel-title">DEINE ELEMENTE</h3>
          <p class="figma-panel-subtitle">Texte und Bilder hinzufügen. Element anklicken, um es zu bearbeiten.</p>
        </div>

        <div class="figma-logo-actions-row">
          <button type="button" class="btn-figma-black-action" id="btn-add-text">+ Text</button>
          <button type="button" class="btn-figma-black-action" id="btn-add-logo">+ Bild</button>
        </div>

        <input type="file" id="element-logo-file" accept="image/png,image/svg+xml,image/jpeg,image/webp" style="display:none">
        ${this.logoPickerMode ? this.renderLogoPicker() : ''}

        <div class="el-layer-list">
          ${elements.length === 0 ? `
            <div class="el-empty">
              <strong>Noch keine Elemente</strong>
              <span>Füge oben einen Text oder ein Bild hinzu.</span>
            </div>
          ` : elements.map(({ type, item }) => this.renderLayerRow(type, item, selected?.item.id === item.id)).join('')}
        </div>

        ${selected ? this.renderSettings(selected) : ''}
      </div>
    `;

    this.bindEvents();
  }

  renderLayerRow(type, item, isActive) {
    const isText = type === 'text';
    const name = isText ? (item.text || 'Leerer Text') : (item.name || 'Bild');
    const visible = item.visible !== false;
    return `
      <div class="el-layer-row ${isActive ? 'active' : ''} ${visible ? '' : 'is-hidden'}" data-id="${item.id}" role="button" tabindex="0">
        <span class="el-layer-thumb ${isText ? 'is-text' : ''}">
          ${isText ? ICON_TEXT : `<img src="${escapeHtml(item.src)}" alt="">`}
        </span>
        <span class="el-layer-text">
          <span class="el-layer-name">${escapeHtml(name)}</span>
          <span class="el-layer-meta">${isText ? 'Text' : 'Bild'} · ${this.resolveArticleName(item)} · ${this.resolveZoneName(item)}</span>
        </span>
        <button type="button" class="btn-figma-icon el-btn-visibility" data-id="${item.id}" title="${visible ? 'Ausblenden' : 'Einblenden'}" aria-label="${visible ? 'Ausblenden' : 'Einblenden'}">
          ${visible ? ICON_EYE : ICON_EYE_OFF}
        </button>
        <button type="button" class="btn-figma-icon el-btn-duplicate" data-id="${item.id}" title="Duplizieren" aria-label="Duplizieren">
          ${ICON_COPY}
        </button>
        <button type="button" class="btn-figma-icon el-btn-delete" data-id="${item.id}" title="Löschen" aria-label="Löschen">
          ${ICON_TRASH}
        </button>
      </div>
    `;
  }

  renderLogoPicker() {
    const ownLogos = [];
    const seen = new Set(SOBRAL_PRESET_LOGOS.map(p => p.src));
    for (const logo of this.state.logos || []) {
      if (logo.src && !seen.has(logo.src)) {
        seen.add(logo.src);
        ownLogos.push({ id: logo.id, name: logo.name || 'Bild', src: logo.src });
      }
    }
    const library = [...ownLogos, ...SOBRAL_PRESET_LOGOS];
    return `
      <div class="el-logo-picker">
        <div class="el-logo-picker-head">
          <span class="figma-label">${this.logoPickerMode === 'replace' ? 'BILD ERSETZEN' : 'BILD HINZUFÜGEN'}</span>
          <button type="button" class="btn-figma-icon" id="btn-close-logo-picker" aria-label="Schließen">✕</button>
        </div>
        <button type="button" class="btn-figma-white-action el-upload-btn" id="btn-upload-logo">Eigenes Bild hochladen (PNG, SVG, JPG, WebP)</button>
        <div class="el-logo-library">
          ${library.map(logo => `
            <button type="button" class="el-logo-option" data-src-id="${escapeHtml(logo.id)}" title="${escapeHtml(logo.name)}">
              <img src="${escapeHtml(logo.src)}" alt="${escapeHtml(logo.name)}">
            </button>
          `).join('')}
        </div>
      </div>
    `;
  }

  renderStepper(label, value, action) {
    return `
      <div class="figma-stepper-box">
        <label class="figma-stepper-label">${label}</label>
        <div class="figma-stepper-controls">
          <span class="step-val">${value}</span>
          <div class="figma-stepper-btns">
            <button type="button" class="btn-step" data-action="dec-${action}">−</button>
            <span class="step-sep">/</span>
            <button type="button" class="btn-step" data-action="inc-${action}">+</button>
          </div>
        </div>
      </div>
    `;
  }

  renderSettings({ type, item }) {
    const isText = type === 'text';
    const targets = this.getTargetArticles();
    const article = this.syncArticle(item);
    const zones = this.getZones(article);
    const strokeOn = !!item.strokeWidth;
    const sameColor = (a, b) => (a || '').toLowerCase() === (b || '').toLowerCase();
    const swatches = (group, current, withNone = false) => `
      <div class="figma-swatches-row el-swatches" data-group="${group}">
        ${withNone ? `<button type="button" class="figma-square-swatch el-swatch-none ${current === 'none' ? 'active' : ''}" data-color="none" title="Keine" aria-label="Keine"></button>` : ''}
        ${TEXT_PALETTES.map(p => `<button type="button" class="figma-square-swatch ${sameColor(current, p.hex) ? 'active' : ''}" data-color="${p.hex}" style="background:${p.hex}" title="${p.name}" aria-label="${p.name}"></button>`).join('')}
      </div>
    `;

    return `
      <div class="figma-form-body el-settings">
        <div class="el-settings-title">EINSTELLUNGEN · ${isText ? 'TEXT' : 'BILD'}</div>

        ${isText ? `
          <div class="figma-field-group">
            <label class="figma-label">TEXT / NAME / NUMMER</label>
            <input type="text" class="figma-input" id="input-text-val" value="${escapeHtml(item.text)}">
          </div>
          <div class="figma-field-group">
            <label class="figma-label">SCHRIFTART</label>
            <select class="figma-select" id="select-text-font">
              ${FIGMA_FONTS.map(f => `<option value="${escapeHtml(f.value)}" ${item.fontFamily === f.value ? 'selected' : ''}>${f.name}</option>`).join('')}
            </select>
          </div>
          <div class="figma-field-group">
            <label class="figma-label">TEXTFARBE · ${TEXT_PALETTES.find(p => sameColor(p.hex, item.color))?.name || item.color || ''}</label>
            ${swatches('color', item.color)}
          </div>
          <div class="figma-field-group">
            <label class="figma-label">KONTUR · ${strokeOn ? (TEXT_PALETTES.find(p => sameColor(p.hex, item.strokeColor))?.name || item.strokeColor) : 'Keine'}</label>
            ${swatches('stroke', strokeOn ? (item.strokeColor || '#000000') : 'none', true)}
          </div>
        ` : `
          <div class="el-logo-current">
            <span class="el-logo-current-preview"><img src="${escapeHtml(item.src)}" alt=""></span>
            <button type="button" class="btn-figma-white-action" id="btn-replace-logo">Bild ersetzen</button>
          </div>
        `}

        <div class="figma-grid-2col">
          <div class="figma-field-group">
            <label class="figma-label">ARTIKEL</label>
            <select class="figma-select" id="select-target-article">
              ${targets.map(a => `<option value="${a.id}" ${article === a.id ? 'selected' : ''}>${a.name}</option>`).join('')}
            </select>
          </div>
          <div class="figma-field-group">
            <label class="figma-label">PLATZIERUNG</label>
            <select class="figma-select" id="select-zone">
              ${zones.map(z => `<option value="${z.key}" ${item.zone === z.key ? 'selected' : ''}>${z.name}</option>`).join('')}
            </select>
          </div>
        </div>

        <div class="figma-steppers-grid">
          ${isText
            ? this.renderStepper('SCHRIFTGRÖSSE', `${item.fontSize || 56} px`, 'size')
            : this.renderStepper('GRÖSSE', `${Math.round((item.scale || 1) * 100)} %`, 'size')}
          ${this.renderStepper('DREHWINKEL', `${item.rotation || 0}°`, 'rot')}
          ${isText && strokeOn ? this.renderStepper('KONTURSTÄRKE', `${item.strokeWidth || 0} px`, 'stroke') : ''}
        </div>
      </div>
    `;
  }

  addText() {
    const article = this.getTargetArticles()[0].id;
    const item = {
      id: 'text_' + Date.now(),
      text: 'DEIN TEXT',
      targetArticle: article,
      zone: this.findFreeZone(article, ['back_top', 'chest_right', 'chest_center']),
      fontFamily: FIGMA_FONTS[0].value,
      fontWeight: '700',
      color: '#FFFFFF',
      fontSize: 56,
      strokeWidth: 0,
      strokeColor: '#000000',
      rotation: 0,
      offsetX: 0,
      offsetY: 0,
      visible: true
    };
    this.state.texts.push(item);
    this.logoPickerMode = null;
    if (this.onUpdate) this.onUpdate('decals');
    this.select(item.id);
    const input = this.container.querySelector('#input-text-val');
    if (input) {
      input.focus();
      input.select();
    }
  }

  applyLogo(src, name) {
    const selected = this.getSelected();
    if (this.logoPickerMode === 'replace' && selected?.type === 'logo') {
      selected.item.src = src;
      selected.item.name = name;
      this.logoPickerMode = null;
      if (this.onUpdate) this.onUpdate('decals');
      this.render();
      return;
    }
    const article = this.getTargetArticles()[0].id;
    const item = {
      id: 'logo_' + Date.now(),
      name,
      src,
      targetArticle: article,
      zone: this.findFreeZone(article, ['chest_left', 'back_center', 'chest_right']),
      scale: 0.5,
      rotation: 0,
      opacity: 1.0,
      tint: 'original',
      offsetX: 0,
      offsetY: 0,
      visible: true
    };
    this.state.logos.push(item);
    this.logoPickerMode = null;
    if (this.onUpdate) this.onUpdate('decals');
    this.select(item.id);
  }

  handleFileUpload(file) {
    if (!file || !/^image\//.test(file.type)) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      this.applyLogo(e.target.result, file.name.replace(/\.[^/.]+$/, '') || 'Eigenes Bild');
    };
    reader.readAsDataURL(file);
  }

  // Full copy of a text or logo, placed on the model where it does not overlap other prints
  duplicateElement(id) {
    const text = (this.state.texts || []).find(t => t.id === id);
    const logo = text ? null : (this.state.logos || []).find(l => l.id === id);
    const source = text || logo;
    if (!source) return;
    const type = text ? 'text' : 'logo';
    const copy = { ...JSON.parse(JSON.stringify(source)), id: `${type}_${Date.now()}`, visible: true };

    const spot = this.findPlacement ? this.findPlacement(type, source) : null;
    if (spot) {
      copy.zone = spot.zone;
      copy.offsetX = spot.offsetX;
      copy.offsetY = spot.offsetY;
    } else {
      // No 3D placement available: an unused zone of the same garment, else just below the original
      const article = this.syncArticle({ ...source });
      const zone = this.findFreeZone(article, [source.zone]);
      if (zone && zone !== source.zone) {
        copy.zone = zone;
        copy.offsetX = 0;
        copy.offsetY = 0;
      } else {
        copy.offsetY = Math.max(-180, Math.min(180, (source.offsetY || 0) + 60));
      }
    }
    this.syncArticle(copy);

    const list = text ? this.state.texts : this.state.logos;
    list.splice(list.indexOf(source) + 1, 0, copy);
    this.logoPickerMode = null;
    if (this.onUpdate) this.onUpdate('decals');
    this.select(copy.id);
  }

  removeElement(id) {
    this.state.texts = (this.state.texts || []).filter(t => t.id !== id);
    this.state.logos = (this.state.logos || []).filter(l => l.id !== id);
    if (this.state.selectedItemId === id) {
      if (this.onSelect) this.onSelect(null);
    }
    if (this.onUpdate) this.onUpdate('decals');
    this.render();
  }

  bindEvents() {
    const root = this.container;

    root.querySelector('#btn-add-text')?.addEventListener('click', () => this.addText());
    root.querySelector('#btn-add-logo')?.addEventListener('click', () => {
      this.logoPickerMode = this.logoPickerMode === 'add' ? null : 'add';
      this.render();
    });
    root.querySelector('#btn-replace-logo')?.addEventListener('click', () => {
      this.logoPickerMode = 'replace';
      this.render();
    });
    root.querySelector('#btn-close-logo-picker')?.addEventListener('click', () => {
      this.logoPickerMode = null;
      this.render();
    });

    const fileInput = root.querySelector('#element-logo-file');
    root.querySelector('#btn-upload-logo')?.addEventListener('click', () => fileInput?.click());
    fileInput?.addEventListener('change', (e) => this.handleFileUpload(e.target.files[0]));

    root.querySelectorAll('.el-logo-option').forEach(btn => {
      btn.addEventListener('click', () => {
        const id = btn.dataset.srcId;
        const source = SOBRAL_PRESET_LOGOS.find(p => p.id === id) || (this.state.logos || []).find(l => l.id === id);
        if (source) this.applyLogo(source.src, source.name);
      });
    });

    // Drop an image file anywhere on the panel to add it as a logo
    const wrapper = root.querySelector('.elements-panel');
    if (wrapper) {
      ['dragenter', 'dragover'].forEach(name => wrapper.addEventListener(name, (e) => {
        if (e.dataTransfer?.types?.includes('Files')) {
          e.preventDefault();
          wrapper.classList.add('is-dragover');
        }
      }));
      wrapper.addEventListener('dragleave', () => wrapper.classList.remove('is-dragover'));
      wrapper.addEventListener('drop', (e) => {
        wrapper.classList.remove('is-dragover');
        const file = e.dataTransfer?.files?.[0];
        if (file && /^image\//.test(file.type)) {
          e.preventDefault();
          e.stopPropagation();
          this.logoPickerMode = null;
          this.handleFileUpload(file);
        }
      });
    }

    root.querySelectorAll('.el-layer-row').forEach(row => {
      const selectRow = (e) => {
        if (e.target.closest('.btn-figma-icon')) return;
        const id = row.dataset.id;
        this.select(this.state.selectedItemId === id ? null : id);
      };
      row.addEventListener('click', selectRow);
      row.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          selectRow(e);
        }
      });
    });

    root.querySelectorAll('.el-btn-visibility').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const id = btn.dataset.id;
        const item = (this.state.texts || []).find(t => t.id === id) || (this.state.logos || []).find(l => l.id === id);
        if (!item) return;
        item.visible = item.visible === false;
        if (this.onUpdate) this.onUpdate('decals');
        this.render();
      });
    });

    root.querySelectorAll('.el-btn-duplicate').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        this.duplicateElement(btn.dataset.id);
      });
    });

    root.querySelectorAll('.el-btn-delete').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        this.removeElement(btn.dataset.id);
      });
    });

    const selected = this.getSelected();
    if (!selected) return;
    const { type, item } = selected;

    const inputVal = root.querySelector('#input-text-val');
    if (inputVal) {
      let timer = null;
      inputVal.addEventListener('input', (e) => {
        item.text = e.target.value;
        const name = root.querySelector(`.el-layer-row[data-id="${item.id}"] .el-layer-name`);
        if (name) name.textContent = item.text || 'Leerer Text';
        clearTimeout(timer);
        timer = setTimeout(() => this.onUpdate && this.onUpdate('decals'), 120);
      });
    }

    root.querySelector('#select-text-font')?.addEventListener('change', (e) => {
      item.fontFamily = e.target.value;
      if (this.onUpdate) this.onUpdate('decals');
    });
    root.querySelectorAll('.el-swatches .figma-square-swatch').forEach(btn => {
      btn.addEventListener('click', () => {
        const group = btn.closest('.el-swatches').dataset.group;
        const color = btn.dataset.color;
        if (group === 'color') {
          item.color = color;
        } else if (color === 'none') {
          item.strokeWidth = 0;
        } else {
          item.strokeColor = color;
          if (!item.strokeWidth) item.strokeWidth = 2;
        }
        if (this.onUpdate) this.onUpdate('decals');
        this.render();
      });
    });

    root.querySelector('#select-target-article')?.addEventListener('change', (e) => {
      item.targetArticle = e.target.value;
      item.zone = this.findFreeZone(item.targetArticle) || this.getZones(item.targetArticle)[0].key;
      item.offsetX = 0;
      item.offsetY = 0;
      if (this.onUpdate) this.onUpdate('decals');
      this.render();
    });
    root.querySelector('#select-zone')?.addEventListener('change', (e) => {
      item.zone = e.target.value;
      item.offsetX = 0;
      item.offsetY = 0;
      if (this.onUpdate) this.onUpdate('decals');
      this.render();
    });

    const clampOffset = (v) => Math.max(-180, Math.min(180, v));
    root.querySelectorAll('.btn-step').forEach(btn => {
      btn.addEventListener('click', () => {
        const [dir, key] = btn.dataset.action.split('-');
        const sign = dir === 'inc' ? 1 : -1;
        if (key === 'size') {
          if (type === 'text') {
            item.fontSize = Math.max(16, Math.min(140, (item.fontSize || 56) + sign * 4));
          } else {
            item.scale = Math.max(0.2, Math.min(2.4, +((item.scale || 1) + sign * 0.1).toFixed(2)));
          }
        } else if (key === 'rot') {
          item.rotation = ((item.rotation || 0) + sign * 5) % 360;
        } else if (key === 'ox') {
          item.offsetX = clampOffset((item.offsetX || 0) + sign * 5);
        } else if (key === 'oy') {
          item.offsetY = clampOffset((item.offsetY || 0) + sign * 5);
        } else if (key === 'stroke') {
          item.strokeWidth = Math.max(0, Math.min(20, (item.strokeWidth || 0) + sign));
        }
        if (this.onUpdate) this.onUpdate('decals');
        this.render();
      });
    });
  }
}
