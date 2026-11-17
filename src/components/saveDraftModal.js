import confetti from 'canvas-confetti';

/**
 * Save Draft Modal:
 * Allows logged-in users to save their 3D design to their Magento customer account,
 * or prompts guest users to log in / register with local browser storage fallback.
 */
export class SaveDraftModal {
  constructor(viewer, state) {
    this.viewer = viewer;
    this.state = state;
    this.modalEl = null;
  }

  async open() {
    this.close();

    // Check login status via customizer API
    let isLoggedIn = false;
    let customerEmail = '';
    let customerId = 0;
    try {
      const res = await fetch('/customizer/ai/status', { cache: 'no-store' });
      if (res.ok) {
        const data = await res.json();
        isLoggedIn = Boolean(data.isLoggedIn);
        customerEmail = data.customerEmail || '';
        customerId = data.customerId || 0;
      }
    } catch (e) {
      console.warn('Could not verify customer login status:', e);
    }

    const backdrop = document.createElement('div');
    backdrop.className = 'figma-draft-backdrop';
    backdrop.id = 'save-draft-modal-root';

    const defaultTitle = `${this.state.activeProduct?.name || 'Mein SOBRAL Outfit'} · ${new Date().toLocaleDateString('de-DE')}`;

    if (isLoggedIn) {
      backdrop.innerHTML = `
        <div class="figma-draft-card" id="figma-save-card-body">
          <button class="figma-draft-close" id="btn-save-close" title="Schließen">✕</button>
          <div style="display:inline-flex; align-items:center; gap:6px; padding: 5px 12px; background: #e6f7ed; color: #0d8a43; border-radius: 4px; font-size: 11px; font-weight: 700; margin-bottom: 14px; text-transform: uppercase;">
            <span style="display:inline-block; width:6px; height:6px; border-radius:50%; background:#0d8a43;"></span>
            Angemeldet: ${customerEmail}
          </div>
          <h2 class="figma-draft-title">ENTWURF SPEICHERN</h2>
          <p class="figma-draft-subtitle">Speichere deine Konfiguration dauerhaft in deinem Kundenkonto, um sie jederzeit erneut zu öffnen.</p>

          <div style="text-align: left; margin: 20px 0;">
            <label style="display: block; font-size: 11px; font-weight: 700; color: #1D1D1B; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 6px;">Name des Entwurfs</label>
            <input type="text" id="input-save-draft-title" value="${defaultTitle}" style="width: 100%; box-sizing: border-box; height: 44px; padding: 0 14px; border: 1px solid #d1d5db; border-radius: 4px; font-size: 14px; font-family: inherit; outline: none; background: #fafafa;" />
          </div>

          <div id="save-status-msg" style="display: none; padding: 10px 14px; border-radius: 4px; margin-bottom: 16px; font-size: 13px; font-weight: 600;"></div>

          <button class="figma-btn-primary-orange" id="btn-save-to-account">IN KUNDENKONTO SPEICHERN</button>
          <button class="figma-btn-outline-white" id="btn-save-cancel">ABBRECHEN</button>
        </div>
      `;
    } else {
      backdrop.innerHTML = `
        <div class="figma-draft-card" id="figma-save-card-body">
          <button class="figma-draft-close" id="btn-save-close" title="Schließen">✕</button>
          <h2 class="figma-draft-title">ENTWURF SPEICHERN</h2>
          <p class="figma-draft-subtitle">Um deinen Entwurf dauerhaft in deinem Kundenkonto zu sichern und auf allen Geräten abzurufen, melde dich bitte an.</p>

          <div class="figma-draft-desc-box" style="margin: 20px 0; text-align: left;">
            <div style="font-size: 12px; font-weight: 700; color: #1D1D1B; text-transform: uppercase; letter-spacing: 0.4px; margin-bottom: 8px;">Deine Vorteile mit Kundenkonto:</div>
            <ul style="margin: 0; padding-left: 20px; font-size: 12px; color: #4b5563; line-height: 1.6;">
              <li>Entwürfe dauerhaft speichern und jederzeit weiter bearbeiten</li>
              <li>Farben, Logos und Beschriftungen erneut laden</li>
              <li>Direkt unverbindliche Angebote für Teams & Firmen anfordern</li>
            </ul>
          </div>

          <div id="save-status-msg" style="display: none; padding: 10px 14px; border-radius: 4px; margin-bottom: 16px; font-size: 13px; font-weight: 600;"></div>

          <button class="figma-btn-primary-orange" id="btn-save-login">JETZT ANMELDEN / REGISTRIEREN</button>
          <button class="figma-btn-outline-white" id="btn-save-local">LOKAL IM BROWSER ZWISCHENSPEICHERN</button>
        </div>
      `;
    }

    document.body.appendChild(backdrop);
    this.modalEl = backdrop;

    this.bindEvents(backdrop, isLoggedIn);
  }

  bindEvents(backdrop, isLoggedIn) {
    const closeBtn = backdrop.querySelector('#btn-save-close');
    const cancelBtn = backdrop.querySelector('#btn-save-cancel');
    const closeAll = () => this.close();

    if (closeBtn) closeBtn.addEventListener('click', closeAll);
    if (cancelBtn) cancelBtn.addEventListener('click', closeAll);
    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) closeAll();
    });

    if (isLoggedIn) {
      const saveBtn = backdrop.querySelector('#btn-save-to-account');
      if (saveBtn) {
        saveBtn.addEventListener('click', () => this.handleSaveToAccount());
      }
    } else {
      const loginBtn = backdrop.querySelector('#btn-save-login');
      if (loginBtn) {
        loginBtn.addEventListener('click', () => {
          // Save state to localStorage before redirecting so nothing is lost
          this.saveToLocalStorage();
          const currentUrl = encodeURIComponent(window.location.href);
          window.location.href = `/customer/account/login/referer/${btoa(window.location.href)}/`;
        });
      }

      const localBtn = backdrop.querySelector('#btn-save-local');
      if (localBtn) {
        localBtn.addEventListener('click', () => this.handleSaveLocal());
      }
    }
  }

  async handleSaveToAccount() {
    const card = this.modalEl?.querySelector('#figma-save-card-body');
    const saveBtn = card?.querySelector('#btn-save-to-account');
    const titleInput = card?.querySelector('#input-save-draft-title');
    const msgEl = card?.querySelector('#save-status-msg');

    const title = (titleInput?.value || '').trim() || `${this.state.activeProduct?.name || 'Mein SOBRAL Outfit'}`;

    if (saveBtn) {
      saveBtn.disabled = true;
      saveBtn.textContent = 'WIRD GESPEICHERT...';
    }

    try {
      // 1. Capture thumbnail
      let previewUrl = '';
      if (this.viewer && typeof this.viewer.captureAngle === 'function') {
        previewUrl = await this.viewer.captureAngle('front', 600, 600, true);
      }

      // 2. Prepare payload
      const config = {
        colors: this.state.colors || {},
        texts: this.state.texts || [],
        logos: this.state.logos || [],
        activeProduct: this.state.activeProduct || null
      };

      // 3. Save to Magento backend
      const res = await fetch('/customizer/design/save', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Requested-With': 'XMLHttpRequest'
        },
        body: JSON.stringify({
          title,
          productId: this.state.activeProduct?.id || 'sobral_worker',
          previewImage: previewUrl,
          config
        })
      });

      const data = await res.json();
      if (!res.ok || !data.success) {
        throw new Error(data.message || 'Fehler beim Speichern');
      }

      // Also sync to local storage
      this.saveToLocalStorage(title);

      confetti({ particleCount: 50, spread: 60, origin: { y: 0.6 } });

      // Render success state
      if (card) {
        card.innerHTML = `
          <button class="figma-draft-close" id="btn-save-close" title="Schließen">✕</button>
          <div style="font-size: 36px; margin-bottom: 12px;">✅</div>
          <h2 class="figma-draft-title">ENTWURF GESPEICHERT!</h2>
          <p class="figma-draft-subtitle" style="margin-bottom: 24px;">Dein Entwurf „${title}“ wurde sicher in deinem Kundenkonto hinterlegt.</p>

          <button class="figma-btn-primary-orange" id="btn-save-view-account" style="margin-bottom: 10px;">ZU MEINEN ENTWÜRFEN</button>
          <button class="figma-btn-outline-white" id="btn-save-done">WEITER BEARBEITEN</button>
        `;

        card.querySelector('#btn-save-close')?.addEventListener('click', () => this.close());
        card.querySelector('#btn-save-done')?.addEventListener('click', () => this.close());
        card.querySelector('#btn-save-view-account')?.addEventListener('click', () => {
          window.location.href = '/customizer/account/designs';
        });
      }
    } catch (err) {
      console.error('Save design error:', err);
      if (msgEl) {
        msgEl.style.display = 'block';
        msgEl.style.background = '#fef2f2';
        msgEl.style.color = '#dc2626';
        msgEl.textContent = err.message || 'Entwurf konnte nicht gespeichert werden.';
      }
      if (saveBtn) {
        saveBtn.disabled = false;
        saveBtn.textContent = 'IN KUNDENKONTO SPEICHERN';
      }
    }
  }

  handleSaveLocal() {
    const card = this.modalEl?.querySelector('#figma-save-card-body');
    const title = `${this.state.activeProduct?.name || 'Mein SOBRAL Outfit'} · ${new Date().toLocaleDateString('de-DE')}`;
    this.saveToLocalStorage(title);

    confetti({ particleCount: 30, spread: 50, origin: { y: 0.6 } });

    if (card) {
      card.innerHTML = `
        <button class="figma-draft-close" id="btn-save-close" title="Schließen">✕</button>
        <div style="font-size: 36px; margin-bottom: 12px;">💾</div>
        <h2 class="figma-draft-title">LOKAL GESPEICHERT</h2>
        <p class="figma-draft-subtitle" style="margin-bottom: 24px;">Dein Entwurf wurde in diesem Browser zwischengespeichert. Um ihn dauerhaft zu sichern, erstelle ein Kundenkonto.</p>

        <button class="figma-btn-primary-orange" id="btn-save-login-after" style="margin-bottom: 10px;">JETZT KONTO ERSTELLEN</button>
        <button class="figma-btn-outline-white" id="btn-save-done">WEITER BEARBEITEN</button>
      `;

      card.querySelector('#btn-save-close')?.addEventListener('click', () => this.close());
      card.querySelector('#btn-save-done')?.addEventListener('click', () => this.close());
      card.querySelector('#btn-save-login-after')?.addEventListener('click', () => {
        window.location.href = `/customer/account/create/`;
      });
    }
  }

  saveToLocalStorage(customTitle) {
    try {
      const title = customTitle || `${this.state.activeProduct?.name || 'Mein SOBRAL Outfit'} · ${new Date().toLocaleDateString('de-DE')}`;
      const savedDesigns = JSON.parse(localStorage.getItem('sobral_saved_designs') || '[]');
      savedDesigns.unshift({
        id: 'sobral_' + Date.now(),
        title,
        date: new Date().toISOString(),
        product: this.state.activeProduct?.id || 'sobral_worker',
        colors: { ...this.state.colors },
        logos: [...this.state.logos],
        texts: [...this.state.texts]
      });
      localStorage.setItem('sobral_saved_designs', JSON.stringify(savedDesigns.slice(0, 30)));
    } catch (e) {
      console.warn('LocalStorage save failed:', e);
    }
  }

  close() {
    if (this.modalEl) {
      this.modalEl.remove();
      this.modalEl = null;
    }
    const existing = document.getElementById('save-draft-modal-root');
    if (existing) existing.remove();
  }
}
