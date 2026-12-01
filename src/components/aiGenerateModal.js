/**
 * "Bild mit KI generieren": captures the 4 views of the current 3D model, asks the backend for one
 * photorealistic 2x2 collage (front, back, left, right) and downloads it. No prompt, no history.
 */

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function normalizeMediaUrl(url) {
  if (!url) return '';
  // Stored URLs may point to the production CDN, which does not host these files
  if (url.startsWith('https://cdn.sobral.ch/customizer/ai/')) {
    return `${window.location.origin}/media/customizer/ai/${url.slice('https://cdn.sobral.ch/customizer/ai/'.length)}`;
  }
  return url;
}

const POLL_INTERVAL_MS = 3500;
const POLL_MAX_TRIES = 90;

export class AiGenerateModal {
  constructor(viewer, state) {
    this.viewer = viewer;
    this.state = state;
    this.modalEl = null;
    this.isGenerating = false;
    this.resultUrl = null;
  }

  getCustomerConfig() {
    return window.SOBRAL_CUSTOMER || {
      isLoggedIn: false,
      accountUrl: '/customer/account/login',
      registerUrl: '/customer/account/create',
      aiStatusUrl: '/customizer/ai/status',
      aiGenerateUrl: '/customizer/ai/generate'
    };
  }

  async open() {
    this.close();

    const backdrop = document.createElement('div');
    backdrop.className = 'figma-draft-backdrop';
    backdrop.id = 'ai-generate-modal-root';
    backdrop.innerHTML = `
      <div class="figma-draft-card ai-modal-card">
        <button class="figma-draft-close" id="btn-ai-modal-close" title="Schließen">✕</button>
        <h2 class="figma-draft-title">BILD MIT KI GENERIEREN</h2>
        <div id="ai-modal-body"></div>
      </div>
    `;
    document.body.appendChild(backdrop);
    this.modalEl = backdrop;

    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop && !this.isGenerating) this.close();
    });
    backdrop.querySelector('#btn-ai-modal-close')?.addEventListener('click', () => {
      if (!this.isGenerating) this.close();
    });

    this.renderProgress('Wird vorbereitet...');
    const status = await this.loadStatus();
    if (!this.modalEl) return;

    if (!status.loggedIn) {
      this.renderLogin(status);
      return;
    }
    if (status.quota && status.quota.canGenerate === false) {
      this.renderMessage('Für dein Konto sind gerade keine KI-Bilder verfügbar. Bitte kontaktiere uns, wir schalten dir weitere frei.');
      return;
    }
    this.generate();
  }

  close() {
    if (this.modalEl) {
      this.modalEl.remove();
      this.modalEl = null;
    }
  }

  async loadStatus() {
    const cfg = this.getCustomerConfig();
    try {
      const res = await fetch(cfg.aiStatusUrl || '/customizer/ai/status', { credentials: 'same-origin' });
      if (res.ok && (res.headers.get('content-type') || '').includes('application/json')) {
        return await res.json();
      }
    } catch (_) {
      // Standalone dev build without Magento backend
    }
    return {
      loggedIn: Boolean(cfg.isLoggedIn),
      loginUrl: cfg.accountUrl || '/customer/account/login',
      registerUrl: cfg.registerUrl || '/customer/account/create',
      quota: null
    };
  }

  setBody(html) {
    const body = this.modalEl?.querySelector('#ai-modal-body');
    if (body) body.innerHTML = html;
    return body;
  }

  renderLogin(status) {
    const loginUrl = escapeHtml(status.loginUrl || '/customer/account/login');
    const registerUrl = escapeHtml(status.registerUrl || '/customer/account/create');
    this.setBody(`
      <p class="figma-draft-subtitle">Melde dich an, um ein fotorealistisches Bild deines Outfits zu erstellen.</p>
      <div class="ai-modal-actions">
        <a class="figma-btn-primary-orange ai-modal-link" href="${loginUrl}">ANMELDEN</a>
        <a class="figma-btn-outline-white ai-modal-link" href="${registerUrl}">KONTO ERSTELLEN</a>
      </div>
    `);
  }

  renderProgress(text) {
    this.setBody(`
      <p class="figma-draft-subtitle">Fotorealistische Ansichten von vorne, hinten, links und rechts in einem Bild.</p>
      <div class="ai-modal-progress">
        <span class="ai-modal-spinner" aria-hidden="true"></span>
        <span>${escapeHtml(text)}</span>
      </div>
      <p class="ai-modal-hint">Das dauert etwa 1–2 Minuten. Bitte das Fenster nicht schließen.</p>
    `);
  }

  renderMessage(text, { retry = false } = {}) {
    const body = this.setBody(`
      <p class="figma-draft-subtitle">${escapeHtml(text)}</p>
      <div class="ai-modal-actions">
        ${retry ? '<button type="button" class="figma-btn-primary-orange" id="btn-ai-retry">ERNEUT VERSUCHEN</button>' : ''}
        <button type="button" class="figma-btn-outline-white" id="btn-ai-close">SCHLIESSEN</button>
      </div>
    `);
    body?.querySelector('#btn-ai-retry')?.addEventListener('click', () => this.generate());
    body?.querySelector('#btn-ai-close')?.addEventListener('click', () => this.close());
  }

  renderDone() {
    const url = escapeHtml(this.resultUrl);
    const body = this.setBody(`
      <p class="figma-draft-subtitle">Fertig. Dein Bild wurde heruntergeladen.</p>
      <img src="${url}" alt="KI-Bild deines Outfits" class="ai-modal-result">
      <div class="ai-modal-actions">
        <button type="button" class="figma-btn-primary-orange" id="btn-ai-close">OK</button>
        <button type="button" class="figma-btn-outline-white" id="btn-ai-download">ERNEUT HERUNTERLADEN</button>
      </div>
    `);
    body?.querySelector('#btn-ai-close')?.addEventListener('click', () => this.close());
    body?.querySelector('#btn-ai-download')?.addEventListener('click', () => this.download());
  }

  // Only what the prompt needs; logo images are already visible in the captured views
  buildConfig() {
    const s = this.state || {};
    return {
      colors: s.colors || {},
      texts: (s.texts || []).map(t => ({ text: t.text, zone: t.zone, color: t.color, visible: t.visible !== false })),
      logos: (s.logos || []).map(l => ({ name: l.name, zone: l.zone, visible: l.visible !== false }))
    };
  }

  async generate() {
    if (this.isGenerating) return;
    this.isGenerating = true;
    this.modalEl?.querySelector('#btn-ai-modal-close')?.setAttribute('disabled', 'disabled');

    try {
      this.renderProgress('Ansichten werden aufgenommen...');
      const views = {
        front: await this.viewer.captureAngle('front', 1024, 1024, true),
        back: await this.viewer.captureAngle('back', 1024, 1024, true),
        left: await this.viewer.captureAngle('left', 1024, 1024, true),
        right: await this.viewer.captureAngle('right', 1024, 1024, true)
      };

      this.renderProgress('Bild wird erstellt...');
      const cfg = this.getCustomerConfig();
      const product = this.state?.activeProduct;
      const res = await fetch(cfg.aiGenerateUrl || '/customizer/ai/generate', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          productId: product?.id || 'custom',
          productName: product?.name || 'Workwear',
          views,
          config: this.buildConfig()
        })
      });
      const data = await res.json().catch(() => ({}));

      if (data.code === 'AUTH_REQUIRED') {
        this.renderLogin(data);
        return;
      }
      if (data.code === 'QUOTA_EXCEEDED') {
        this.renderMessage('Für dein Konto sind gerade keine KI-Bilder verfügbar. Bitte kontaktiere uns, wir schalten dir weitere frei.');
        return;
      }
      if (!res.ok || !data.success || !data.generation) {
        throw new Error(data.message || 'Die Anfrage ist fehlgeschlagen.');
      }
      if (data.skeletonMode) {
        throw new Error('Die KI-Generierung ist noch nicht eingerichtet.');
      }

      const generation = await this.waitForResult(data.generation);
      this.resultUrl = normalizeMediaUrl(generation.resultImageUrl);
      await this.download();
      this.renderDone();
    } catch (err) {
      console.error('AI generation failed:', err);
      this.renderMessage(`Das Bild konnte nicht erstellt werden. ${err.message || ''}`.trim(), { retry: true });
    } finally {
      this.isGenerating = false;
      this.modalEl?.querySelector('#btn-ai-modal-close')?.removeAttribute('disabled');
    }
  }

  async waitForResult(generation) {
    let gen = generation;
    const cfg = this.getCustomerConfig();
    const pollBase = cfg.aiPollUrl || '/customizer/ai/poll';
    const sep = pollBase.includes('?') ? '&' : '?';

    for (let i = 0; i < POLL_MAX_TRIES; i++) {
      if (gen.status === 'completed' && gen.resultImageUrl) return gen;
      if (gen.status === 'failed') throw new Error(gen.errorMessage || '');
      await new Promise(r => setTimeout(r, POLL_INTERVAL_MS));
      if (!this.modalEl) throw new Error('abgebrochen');
      const res = await fetch(`${pollBase}${sep}id=${encodeURIComponent(gen.id)}`, { credentials: 'same-origin' });
      const data = await res.json().catch(() => ({}));
      if (data?.generation) gen = data.generation;
    }
    throw new Error('Zeitüberschreitung.');
  }

  async download() {
    if (!this.resultUrl) return;
    const name = `sobral-ki-bild-${new Date().toISOString().slice(0, 10)}.png`;
    try {
      const blob = await (await fetch(this.resultUrl, { credentials: 'same-origin' })).blob();
      const href = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = href;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(href), 2000);
    } catch (_) {
      window.open(this.resultUrl, '_blank', 'noopener');
    }
  }
}
