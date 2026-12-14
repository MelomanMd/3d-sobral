import confetti from 'canvas-confetti';
import { downloadDraftPdf } from '../core/pdfExport.js';
import { findColorName } from '../core/productPalettes.js';
import { PATTERNS } from '../core/patterns.js';

const escapeHtml = (value) => String(value ?? '')
  .replace(/&/g, '&amp;')
  .replace(/</g, '&lt;')
  .replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;');

export class QuoteModal {
  constructor(viewer, state) {
    this.viewer = viewer;
    this.state = state;
    this.modalEl = null;
  }

  getSummaryData() {
    const product = this.state?.activeProduct || {};
    const title = product.name || 'SOBRAL Workwear';
    const sku = product.articleNumber || product.sku || '';
    const usesMaterials = !!this.viewer?.isMultiMesh;
    const fallbackNames = { primary: 'Grundfarbe', accent: 'Akzentfarbe', collar: 'Details', secondary: 'Zusatzfarbe' };
    const controls = usesMaterials
      ? (this.viewer.getColorControls?.() || [])
      : (PATTERNS.find(p => p.id === this.state?.patternId) || PATTERNS[0]).colorZones.map(id => ({
          id,
          name: fallbackNames[id] || id
        }));

    const colorItems = controls.map(ctrl => {
      const hex = this.state?.colors?.[ctrl.id] || '#1D1D1B';
      const label = findColorName(hex, product, ctrl.id) || hex;
      return { zone: ctrl.name, hex, label };
    });

    const logoCount = (this.state?.logos || []).filter(l => l.visible !== false).length;
    const textCount = (this.state?.texts || []).filter(t => t.visible !== false && t.text?.trim()).length;

    return { title, sku, colorItems, logoCount, textCount };
  }

  async open() {
    this.close();

    const customer = window.SOBRAL_CUSTOMER || {};
    const summary = this.getSummaryData();

    const backdrop = document.createElement('div');
    backdrop.className = 'figma-draft-backdrop';
    backdrop.id = 'quote-modal-root';
    backdrop.innerHTML = `
      <div class="figma-draft-card figma-quote-card quote-modal-card" role="dialog" aria-modal="true" aria-labelledby="quote-modal-title">
        <button type="button" class="figma-draft-close" id="btn-quote-close" title="Schließen" aria-label="Schließen">✕</button>
        <h2 class="figma-draft-title" id="quote-modal-title">ANGEBOT ANFORDERN</h2>
        <p class="figma-draft-subtitle" style="margin-bottom: 18px;">Unverbindliche Offerte für deine aktuelle 3D-Konfiguration.</p>

        <div class="quote-summary-box">
          <div class="quote-summary-head">
            <span class="quote-summary-product">${escapeHtml(summary.title)}</span>
            ${summary.sku ? `<span class="quote-summary-sku">${escapeHtml(summary.sku)}</span>` : ''}
          </div>
          ${summary.colorItems.length ? `
            <div class="quote-summary-colors">
              ${summary.colorItems.map(c => `
                <span class="quote-color-chip">
                  <span class="quote-color-dot" style="background:${escapeHtml(c.hex)}"></span>
                  <span>${escapeHtml(c.zone)}: ${escapeHtml(c.label)}</span>
                </span>
              `).join('')}
            </div>
          ` : ''}
          <div class="quote-summary-meta">
            Personalisierung: ${summary.logoCount} ${summary.logoCount === 1 ? 'Bild' : 'Bilder'}, ${summary.textCount} ${summary.textCount === 1 ? 'Text' : 'Texte'}
          </div>
        </div>

        <form id="quote-request-form" class="quote-form">
          <div class="quote-fields-grid">
            <div class="figma-field-group">
              <label class="figma-label" for="quote-company">FIRMENNAME *</label>
              <input type="text" id="quote-company" name="company" value="${escapeHtml(customer.company || '')}" placeholder="z.B. Musterbau AG" required maxlength="255" autocomplete="organization" class="figma-input">
            </div>
            <div class="figma-field-group">
              <label class="figma-label" for="quote-zip">PLZ *</label>
              <input type="text" id="quote-zip" name="zip" value="${escapeHtml(customer.zip || customer.postcode || '')}" placeholder="z.B. 8000" required inputmode="numeric" pattern="[0-9]{4,5}" maxlength="5" title="Bitte eine gültige PLZ eingeben (4–5 Ziffern)." autocomplete="postal-code" class="figma-input">
            </div>
          </div>

          <div class="figma-field-group">
            <label class="figma-label" for="quote-name">ANSPRECHPARTNER *</label>
            <input type="text" id="quote-name" name="name" value="${escapeHtml(customer.name || '')}" placeholder="Vor- und Nachname" required maxlength="255" autocomplete="name" class="figma-input">
          </div>

          <div class="quote-fields-grid">
            <div class="figma-field-group">
              <label class="figma-label" for="quote-email">E-MAIL *</label>
              <input type="email" id="quote-email" name="email" value="${escapeHtml(customer.email || '')}" placeholder="name@firma.ch" required maxlength="255" autocomplete="email" class="figma-input">
            </div>
            <div class="figma-field-group">
              <label class="figma-label" for="quote-phone">TELEFONNUMMER *</label>
              <input type="tel" id="quote-phone" name="phone" value="${escapeHtml(customer.phone || '')}" placeholder="+41 44 000 00 00" required maxlength="64" minlength="6" autocomplete="tel" class="figma-input">
            </div>
          </div>

          <div class="quote-fields-grid">
            <div class="figma-field-group">
              <label class="figma-label" for="quote-employees">ANZAHL MITARBEITER *</label>
              <input type="number" id="quote-employees" name="employeeCount" placeholder="z.B. 25" required min="1" max="100000" step="1" inputmode="numeric" class="figma-input">
            </div>
            <div class="figma-field-group">
              <label class="figma-label" for="quote-budget">BUDGET PRO MITARBEITER *</label>
              <div class="quote-input-affix">
                <input type="number" id="quote-budget" name="budgetPerEmployee" placeholder="z.B. 150" required min="0" max="100000" step="any" inputmode="decimal" class="figma-input">
                <span class="quote-input-suffix" aria-hidden="true">CHF</span>
              </div>
            </div>
          </div>

          <div class="figma-field-group">
            <label class="figma-label" for="quote-notes">BEMERKUNGEN (OPTIONAL)</label>
            <textarea id="quote-notes" name="notes" rows="2" placeholder="z.B. Stick oder Transferdruck, Wunschtermin, sonstige Fragen..." class="figma-input quote-textarea"></textarea>
          </div>

          <div class="quote-actions">
            <button type="submit" class="figma-btn-primary-orange" id="btn-quote-submit">
              ANGEBOT JETZT ANFORDERN
            </button>
            <button type="button" class="figma-btn-outline-white" id="btn-quote-back">
              ZURÜCK ZUM ENTWURF
            </button>
          </div>
        </form>
      </div>
    `;

    document.body.appendChild(backdrop);
    this.modalEl = backdrop;

    backdrop.querySelector('#btn-quote-close')?.addEventListener('click', () => this.close());
    backdrop.querySelector('#btn-quote-back')?.addEventListener('click', () => this.close());
    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) this.close();
    });

    const form = backdrop.querySelector('#quote-request-form');
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!form.reportValidity()) return;
      const submitBtn = form.querySelector('#btn-quote-submit');
      submitBtn.disabled = true;
      submitBtn.textContent = 'WIRD GESENDET...';

      const name = backdrop.querySelector('#quote-name').value.trim();
      const company = backdrop.querySelector('#quote-company').value.trim();
      const email = backdrop.querySelector('#quote-email').value.trim();
      const phone = backdrop.querySelector('#quote-phone').value.trim();
      const zip = backdrop.querySelector('#quote-zip').value.trim();
      const employeeCount = parseInt(backdrop.querySelector('#quote-employees').value, 10) || 0;
      const budgetPerEmployee = Number(backdrop.querySelector('#quote-budget').value) || 0;
      const notes = backdrop.querySelector('#quote-notes').value.trim();

      try {
        const quoteRef = 'SOB-OFF-' + Math.floor(100000 + Math.random() * 900000);
        const prod = this.state?.activeProduct || {};
        const quotePayload = {
          quoteRef,
          product: {
            id: prod.id || 'sobral_worker',
            articleNumber: prod.articleNumber || prod.sku || '',
            name: prod.name || 'SOBRAL Workwear'
          },
          colors: this.state?.colors || {},
          logos: this.state?.logos || [],
          texts: this.state?.texts || [],
          customer: {
            company,
            name,
            email,
            phone,
            zip,
            employeeCount,
            budgetPerEmployee,
            budgetCurrency: 'CHF',
            notes
          },
          createdAt: new Date().toISOString()
        };

        const quoteUrl = window.SOBRAL_CUSTOMER?.quoteUrl || '/customizer/quote/request';
        try {
          await fetch(quoteUrl, {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
            body: JSON.stringify(quotePayload)
          });
        } catch (_) {
          // Standalone dev build without backend endpoint
        }

        try {
          const quotes = JSON.parse(localStorage.getItem('sobral_quote_requests') || '[]');
          quotes.unshift(quotePayload);
          localStorage.setItem('sobral_quote_requests', JSON.stringify(quotes.slice(0, 20)));
        } catch (_) {}

        confetti({ particleCount: 80, spread: 60, origin: { y: 0.6 } });
        this.renderSuccess({ quoteRef, company, name, email, employeeCount });
      } catch (err) {
        console.error('Quote error:', err);
        submitBtn.disabled = false;
        submitBtn.textContent = 'ANGEBOT JETZT ANFORDERN';
      }
    });
  }

  renderSuccess({ quoteRef, company, name, email, employeeCount }) {
    if (!this.modalEl) return;
    const card = this.modalEl.querySelector('.figma-quote-card');
    const leadLabel = company || name || email;
    const qtyNote = employeeCount > 0 ? ` (${employeeCount} Mitarbeiter)` : '';

    card.innerHTML = `
      <button type="button" class="figma-draft-close" id="btn-success-x" title="Schließen" aria-label="Schließen">✕</button>
      <div style="padding: 16px 8px; text-align: center;">
        <div class="quote-success-check">✓</div>
        <h3 class="figma-draft-title" style="margin-bottom: 6px;">VIELEN DANK!</h3>
        <div style="font-size: 12px; font-weight: 700; color: #FF4400; margin-bottom: 12px; letter-spacing: 0.4px;">
          REFERENZ: ${escapeHtml(quoteRef)}
        </div>
        <p class="figma-draft-subtitle" style="margin-bottom: 24px;">
          Deine Anfrage für <b>${escapeHtml(leadLabel)}</b>${qtyNote} wurde übermittelt.
          Wir melden uns innerhalb von 24 Stunden bei <b>${escapeHtml(email)}</b> mit deinem persönlichen Angebot.
        </p>
        <div class="quote-actions">
          <button type="button" class="figma-btn-primary-orange" id="btn-success-close">
            ZURÜCK ZUM KONFIGURATOR
          </button>
          <button type="button" class="figma-btn-outline-white" id="btn-success-pdf">
            ENTWURF ALS PDF HERUNTERLADEN
          </button>
        </div>
      </div>
    `;

    card.querySelector('#btn-success-x')?.addEventListener('click', () => this.close());
    card.querySelector('#btn-success-close')?.addEventListener('click', () => this.close());
    card.querySelector('#btn-success-pdf')?.addEventListener('click', async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true;
      btn.textContent = 'PDF WIRD ERSTELLT...';
      try {
        await downloadDraftPdf(this.viewer, this.state);
      } finally {
        btn.disabled = false;
        btn.textContent = 'ENTWURF ALS PDF HERUNTERLADEN';
      }
    });
  }

  close() {
    if (this.modalEl) {
      this.modalEl.remove();
      this.modalEl = null;
    }
  }
}
