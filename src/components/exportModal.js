import { downloadDraftPdf } from '../core/pdfExport.js';
import { compositeBrandedExport } from '../core/exportCompositor.js';
import { AiGenerateModal } from './aiGenerateModal.js';

const EXPORT_OPTIONS = {
  image: {
    title: 'Bild',
    desc: 'PNG in hoher Auflösung mit Sobral-Hintergrund.',
    action: 'BILD HERUNTERLADEN'
  },
  pdf: {
    title: 'PDF',
    desc: 'Design-Entwurf mit 4 Ansichten zur Abstimmung.',
    action: 'PDF HERUNTERLADEN'
  },
  ai: {
    title: 'Bild mit KI generieren',
    desc: 'Realistisches Foto deines Outfits an einem Model.',
    action: 'WEITER ZUR KI-GENERIERUNG'
  }
};

/**
 * Export: download an image (PNG) or a PDF, or continue to the AI image generation.
 */
export class ExportModal {
  constructor(viewer, state) {
    this.viewer = viewer;
    this.state = state;
    this.modalEl = null;
    this.activeFormat = 'image'; // 'image' | 'pdf' | 'ai'
  }

  open() {
    this.close();

    const backdrop = document.createElement('div');
    backdrop.className = 'figma-draft-backdrop';
    backdrop.id = 'export-modal-root';

    backdrop.innerHTML = `
      <div class="figma-draft-card" id="figma-draft-card-body">
        <button class="figma-draft-close" id="btn-draft-x" title="Schließen">✕</button>
        <h2 class="figma-draft-title">EXPORT</h2>
        <p class="figma-draft-subtitle">Was möchtest du exportieren?</p>

        <div class="export-option-list">
          ${Object.entries(EXPORT_OPTIONS).map(([key, opt]) => `
            <button type="button" class="export-option ${key === this.activeFormat ? 'active' : ''}" data-format="${key}">
              <span class="export-option-title">${opt.title}</span>
              <span class="export-option-desc">${opt.desc}</span>
            </button>
          `).join('')}
        </div>

        <button class="figma-btn-primary-orange" id="btn-draft-action">${EXPORT_OPTIONS[this.activeFormat].action}</button>
        <button class="figma-btn-outline-white" id="btn-draft-cancel">ABBRECHEN</button>
      </div>
    `;

    document.body.appendChild(backdrop);
    this.modalEl = backdrop;

    this.bindEvents(backdrop);
  }

  updateFormat(format) {
    if (!EXPORT_OPTIONS[format]) return;
    this.activeFormat = format;
    const card = this.modalEl?.querySelector('#figma-draft-card-body');
    if (!card) return;
    card.querySelectorAll('.export-option').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.format === format);
    });
    const actionBtn = card.querySelector('#btn-draft-action');
    if (actionBtn) actionBtn.textContent = EXPORT_OPTIONS[format].action;
  }

  async executeExport() {
    if (this.activeFormat === 'ai') {
      this.close();
      new AiGenerateModal(this.viewer, this.state).open();
      return;
    }

    const actionBtn = this.modalEl?.querySelector('#btn-draft-action');
    if (actionBtn) {
      actionBtn.disabled = true;
      actionBtn.textContent = 'WIRD VORBEREITET...';
    }

    try {
      if (this.activeFormat === 'pdf') {
        await downloadDraftPdf(this.viewer, this.state);
      } else if (this.viewer) {
        const url = await this.viewer.captureAngle('front', 1920, 1920, true);
        await this.triggerFileDownload(url, `sobral-design-${Date.now()}.png`, 'image/png');
      }
      this.renderSuccessState();
    } catch (err) {
      console.error('Export failed:', err);
      if (actionBtn) {
        actionBtn.disabled = false;
        actionBtn.textContent = EXPORT_OPTIONS[this.activeFormat].action;
      }
    }
  }

  async triggerFileDownload(dataUrl, filename, mimeType) {
    const { blob } = await compositeBrandedExport(dataUrl, { mimeType, quality: 1.0 });
    if (!blob) return;
    const blobUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.style.display = 'none';
    a.href = blobUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      if (a.parentNode) a.parentNode.removeChild(a);
      URL.revokeObjectURL(blobUrl);
    }, 1500);
  }

  renderSuccessState() {
    const card = this.modalEl?.querySelector('#figma-draft-card-body');
    if (!card) return;

    card.innerHTML = `
      <button class="figma-draft-close" id="btn-draft-x" title="Schließen">✕</button>
      <h2 class="figma-draft-title">EXPORT ABGESCHLOSSEN</h2>
      <p class="figma-draft-subtitle" style="margin-bottom: 32px;">Deine Datei wurde heruntergeladen.</p>
      <button class="figma-btn-primary-orange" id="btn-draft-ok">OK</button>
    `;

    card.querySelector('#btn-draft-x')?.addEventListener('click', () => this.close());
    card.querySelector('#btn-draft-ok')?.addEventListener('click', () => this.close());
  }

  bindEvents(backdrop) {
    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) this.close();
    });
    backdrop.querySelector('#btn-draft-x')?.addEventListener('click', () => this.close());
    backdrop.querySelector('#btn-draft-cancel')?.addEventListener('click', () => this.close());
    backdrop.querySelectorAll('.export-option').forEach(btn => {
      btn.addEventListener('click', () => this.updateFormat(btn.dataset.format));
      btn.addEventListener('dblclick', () => this.executeExport());
    });
    backdrop.querySelector('#btn-draft-action')?.addEventListener('click', () => this.executeExport());
  }

  close() {
    if (this.modalEl) {
      this.modalEl.remove();
      this.modalEl = null;
    }
  }
}

/**
 * Figma Redesign 2026: Discard Changes Modal (Frame 1876:9611)
 * Triggered when clicking close ✕ on the configurator window.
 */
export class DiscardModal {
  constructor(onSave, onClose) {
    this.onSave = onSave;
    this.onClose = onClose;
    this.modalEl = null;
  }

  open() {
    this.close();

    const backdrop = document.createElement('div');
    backdrop.className = 'figma-draft-backdrop';
    backdrop.id = 'discard-modal-root';

    backdrop.innerHTML = `
      <div class="figma-draft-card">
        <button class="figma-draft-close" id="btn-discard-x" title="Schließen">✕</button>
        <h2 class="figma-draft-title">ENTWURF VERWERFEN?</h2>
        <p class="figma-draft-subtitle" style="margin-bottom: 32px;">Ohne Speichern gehen deine Änderungen beim Schliessen verloren.</p>

        <button class="figma-btn-primary-orange" id="btn-discard-return">Weiter bearbeiten</button>
        <button class="figma-btn-outline-white" id="btn-discard-save">Zuerst speichern</button>
        <button class="figma-btn-outline-white" id="btn-discard-exit">Ohne Speichern schliessen</button>
      </div>
    `;

    document.body.appendChild(backdrop);
    this.modalEl = backdrop;

    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) this.close();
    });

    backdrop.querySelector('#btn-discard-x')?.addEventListener('click', () => this.close());
    backdrop.querySelector('#btn-discard-return')?.addEventListener('click', () => this.close());

    backdrop.querySelector('#btn-discard-save')?.addEventListener('click', () => {
      this.close();
      if (this.onSave) this.onSave();
    });

    backdrop.querySelector('#btn-discard-exit')?.addEventListener('click', () => {
      this.close();
      if (this.onClose) this.onClose();
      else window.location.href = '/';
    });
  }

  close() {
    if (this.modalEl) {
      this.modalEl.remove();
      this.modalEl = null;
    }
  }
}
