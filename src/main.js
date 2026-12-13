import { TextureEngine } from './core/textureEngine.js';
import { ShirtViewer } from './core/viewer.js';
import { PhotoMockupViewer } from './components/photoMockupViewer.js';
import { ColorPanel, SPORT_PALETTES } from './components/colorPanel.js';
import { ElementsPanel } from './components/elementsPanel.js';
import { ViewControls } from './components/viewControls.js';
import { ExportModal, DiscardModal } from './components/exportModal.js';
import { SaveDraftModal } from './components/saveDraftModal.js';
import { QuoteModal } from './components/quoteModal.js';
import { CreationScreen } from './components/creationScreen.js';
import { ProductCatalog, resolveAssetUrl } from './core/products.js';
import { ProductSwitcher } from './components/productSwitcher.js';
import { HistoryManager } from './core/history.js';
import { DEFAULT_LOGOS, getLogoDataUrl } from './core/defaultLogos.js';
import { PATTERNS } from './core/patterns.js';
import { t, getLang, setLang } from './core/i18n.js';
import { ICONS } from './core/icons.js';
import { compositeBrandedExport } from './core/exportCompositor.js';
import { initMobileSelectPicker } from './components/mobileSelectPicker.js';

// Initial App State
let state = {
  selectedItemId: null,
  patternId: 'raglan_shoulder',
  colors: {
    helmet: '#ffcf24',
    primary: '#242935',
    trousers: '#242935',
    boots: '#1d1d1b',
    accent: '#ff4400',
    collar: '#242935',
    secondary: '#ffffff'
  },
  texts: [],
  logos: [
    {
      id: 'logo_firmenlogo',
      name: 'Firmenlogo',
      src: getLogoDataUrl(DEFAULT_LOGOS[0]),
      targetArticle: 'primary',
      zone: 'chest_left',
      scale: 0.4,
      rotation: 0,
      opacity: 1.0,
      tint: 'original',
      offsetX: 0,
      offsetY: 0,
      visible: true
    },
    {
      id: 'logo_rueckenlogo',
      name: 'Rückenlogo',
      src: getLogoDataUrl(DEFAULT_LOGOS[0]),
      targetArticle: 'primary',
      zone: 'back_center',
      scale: 0.82,
      rotation: 0,
      opacity: 1.0,
      tint: 'original',
      offsetX: 0,
      offsetY: 0,
      visible: true
    }
  ]
};

const frontDefaultLogoId = 'logo_firmenlogo';
const rearDefaultLogoId = 'logo_rueckenlogo';

function getSingleLogoZone(product) {
  if (product.category === 'bottoms') return 'leg_left';
  if (product.id === 'sobral_2003') return 'front';
  return null;
}

function getHiddenDefaultLogoId(product) {
  if (product.hideDefaultBackLogo) return rearDefaultLogoId;
  if (product.id === 'sobral_whe00113') return frontDefaultLogoId;
  return getSingleLogoZone(product) ? rearDefaultLogoId : null;
}

// Initialize Application
document.addEventListener('DOMContentLoaded', async () => {
  document.querySelectorAll('.stage-watermark-logo, .hud-sobral-logo').forEach((img) => {
    if (img.tagName === 'IMG') {
      img.src = resolveAssetUrl('images/sobral-workwear-logo.svg');
    }
  });

  const canvasContainer = document.getElementById('canvas-container');
  const viewControlsRoot = document.getElementById('view-controls-root');
  const tabContentRoot = document.getElementById('tab-content-root');
  const productSwitcherRoot = document.getElementById('product-switcher-root');

  let viewer = null;

  // 1. Initialize Product Catalog
  const catalog = new ProductCatalog();

  // Insert Static SVG Icons
  const initStaticIcons = () => {
    const elUndo = document.getElementById('icon-undo');
    if (elUndo) elUndo.innerHTML = ICONS.undo;

    const elRedo = document.getElementById('icon-redo');
    if (elRedo) elRedo.innerHTML = ICONS.redo;

    const elFlagDe = document.getElementById('flag-de');
    if (elFlagDe) elFlagDe.innerHTML = ICONS.flagDe;

    const elFlagEn = document.getElementById('flag-en');
    if (elFlagEn) elFlagEn.innerHTML = ICONS.flagEn;

    const elAddProd = document.getElementById('icon-add-prod');
    if (elAddProd) elAddProd.innerHTML = ICONS.plus;

    const elImport = document.getElementById('icon-import');
    if (elImport) elImport.innerHTML = ICONS.folderOpen;

    const elQuote = document.getElementById('icon-quote');
    if (elQuote) elQuote.innerHTML = ICONS.send;

    const elQuoteSidebar = document.getElementById('icon-quote-sidebar');
    if (elQuoteSidebar) elQuoteSidebar.innerHTML = ICONS.send;

    const elShuffle = document.getElementById('icon-shuffle');
    if (elShuffle) elShuffle.innerHTML = ICONS.shuffle;

    const elDownload = document.getElementById('icon-download');
    if (elDownload) elDownload.innerHTML = ICONS.download;

    const elDownloadSidebar = document.getElementById('icon-download-sidebar');
    if (elDownloadSidebar) elDownloadSidebar.innerHTML = ICONS.download;

    const elCrosshair = document.getElementById('icon-crosshair');
    if (elCrosshair) elCrosshair.innerHTML = ICONS.crosshair;

    const elTabColors = document.getElementById('tab-icon-colors');
    if (elTabColors) elTabColors.innerHTML = ICONS.palette;

    const elTabText = document.getElementById('tab-icon-text');
    if (elTabText) elTabText.innerHTML = ICONS.type;

    const elTabLogos = document.getElementById('tab-icon-logos');
    if (elTabLogos) elTabLogos.innerHTML = ICONS.shield;
  };

  initStaticIcons();

  // 2. Language Setup (German default, English option)
  const updateStaticTexts = () => {
    document.querySelectorAll('[data-i18n]').forEach(el => {
      const key = el.getAttribute('data-i18n');
      if (key) el.textContent = t(key);
    });

    document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
      const key = el.getAttribute('data-i18n-placeholder');
      if (key) el.placeholder = t(key);
    });

    const undoText = document.getElementById('undo-text');
    if (undoText) undoText.textContent = t('undo');

    const redoText = document.getElementById('redo-text');
    if (redoText) redoText.textContent = t('redo');

    const themeLabel = document.getElementById('theme-label');
    if (themeLabel) themeLabel.textContent = currentTheme === 'light' ? t('theme_dark') : t('theme_light');

    const addProdLabel = document.getElementById('add-prod-label');
    if (addProdLabel) addProdLabel.textContent = t('add_product_btn');

    const importLabel = document.getElementById('import-label');
    if (importLabel) importLabel.textContent = t('load_project');

    const randLabel = document.getElementById('randomize-label');
    if (randLabel) randLabel.textContent = t('random_design');

    const hintText = document.getElementById('viewport-hint-text');
    if (hintText) hintText.textContent = t('viewport_hint');

    const tabColors = document.getElementById('tab-label-colors');
    if (tabColors) tabColors.textContent = t('tab_colors');

    const tabText = document.getElementById('tab-label-text');
    if (tabText) tabText.textContent = t('tab_text');

    const tabLogos = document.getElementById('tab-label-logos');
    if (tabLogos) tabLogos.textContent = t('tab_logos');
  };

  let isAppReady = false;

  const applyLang = (lang) => {
    setLang(lang);
    document.documentElement.setAttribute('lang', lang);
    document.querySelectorAll('.lang-btn').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.lang === lang);
    });
    updateStaticTexts();
    if (!isAppReady) return;
    renderActivePanel();
    if (viewControls) viewControls.render();
    if (productSwitcher) productSwitcher.render();
    if (creationScreen && creationScreen.isOpen) {
      creationScreen.render();
    }
  };

  document.querySelectorAll('.lang-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      applyLang(btn.dataset.lang);
    });
  });

  // 3. Theme Setup (Dark by default)
  let currentTheme = localStorage.getItem('sobral_theme') || 'dark';
  const applyTheme = (theme) => {
    currentTheme = theme;
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('sobral_theme', theme);

    const themeIcon = document.getElementById('theme-icon');
    const themeLabel = document.getElementById('theme-label');
    if (themeIcon && themeLabel) {
      if (theme === 'light') {
        themeIcon.innerHTML = ICONS.moon;
        themeLabel.textContent = t('theme_dark');
      } else {
        themeIcon.innerHTML = ICONS.sun;
        themeLabel.textContent = t('theme_light');
      }
    }

    if (viewer) {
      viewer.setTheme('dark');
    }
  };

  applyTheme('dark');
  applyLang(getLang());

  // 4. Hydrate offline 3D models and photos from IndexedDB
  await catalog.hydrateOfflineModels();
  const urlParams = new URLSearchParams(window.location.search);
  // Old links to the retired plain Strassenbau look open the same outfit as QRUX
  const productAliases = { sobral_scan_strassenbau: 'sobral_scan_qrux' };
  const requestedProdId = productAliases[urlParams.get('product')] || urlParams.get('product') || 'sobral_worker';
  const initialProd = (requestedProdId && catalog.getProductById(requestedProdId)) || catalog.getActiveProduct() || DEFAULT_PRODUCTS[0];
  if (initialProd?.id) {
    catalog.activeProductId = initialProd.id;
  }
  let parkedDefaultLogo;
  const syncDefaultLogos = (product) => {
    const hiddenLogoId = getHiddenDefaultLogoId(product);
    if (parkedDefaultLogo && parkedDefaultLogo.id !== hiddenLogoId) {
      if (!state.logos.some(logo => logo.id === parkedDefaultLogo.id)) {
        if (parkedDefaultLogo.id === frontDefaultLogoId) state.logos.unshift(parkedDefaultLogo);
        else state.logos.push(parkedDefaultLogo);
      }
      parkedDefaultLogo = undefined;
    }
    const hiddenLogo = state.logos.find(logo => logo.id === hiddenLogoId);
    if (hiddenLogo) {
      parkedDefaultLogo = hiddenLogo;
      state.logos = state.logos.filter(logo => logo.id !== hiddenLogoId);
    }
  };
  syncDefaultLogos(initialProd);
  const initialFrontZone = getSingleLogoZone(initialProd);
  if (initialProd.zones?.[initialFrontZone]) {
    state.logos.find(logo => logo.id === frontDefaultLogoId).zone = initialFrontZone;
  }
  if (initialProd.id === 'sobral_whe00113') {
    state.logos.find(logo => logo.id === rearDefaultLogoId).zone = 'back';
  }
  state.activeProduct = initialProd;
  state.silhouette = initialProd.silhouette || 'tshirt';
  state.patternId = initialProd.patternId || 'raglan_shoulder';
  state.colors = {
    primary: initialProd.colors?.primary || initialProd.baseColor || '#1b2034',
    accent: initialProd.colors?.accent || initialProd.accentColor || '#5b6c84',
    collar: initialProd.colors?.collar || '#1b2034',
    secondary: initialProd.colors?.secondary || '#ffffff',
    helmet: initialProd.colors?.helmet || '#ffffff',
    torso: initialProd.colors?.torso || '#1B1A19',
    trousers: initialProd.colors?.trousers || '#1b2034',
    boots: initialProd.colors?.boots || '#1a1a1a'
  };
  state.productFrontPhoto = initialProd.frontPreview || null;
  state.productBackPhoto = initialProd.backPreview || null;
  state.productLeftPhoto = initialProd.leftPreview || null;
  state.productRightPhoto = initialProd.rightPreview || null;

  // 5. Create 2D Texture Engine
  const textureEngine = new TextureEngine(2048);
  await textureEngine.render(state);

  // 6. Create 3D Viewer with state getter
  viewer = new ShirtViewer(canvasContainer, textureEngine, () => state);
  window.__viewer = viewer;
  window.__appState = state;
  viewer.setTheme(currentTheme);
  window.appViewer = viewer;
  window.appCatalog = catalog;

  // 6. Create 2D Photo Mockup Viewer
  const viewportArea = document.querySelector('.viewport-area');
  const photoMockupViewer = new PhotoMockupViewer(viewportArea, () => state, () => onStateChange());

  let previousProductIdBeforeMannequin = null;

  // 7. Create View Controls with 3D/2D Mode switcher (4 Photo Angles) & Mannequin toggle
  const viewControls = new ViewControls(
    viewControlsRoot,
    viewer,
    (mode) => {
      if (mode === '3d') {
        photoMockupViewer.setActive(false);
        canvasContainer.style.display = 'block';
      } else if (mode === '2d_front') {
        photoMockupViewer.setActive(true, 'front');
        canvasContainer.style.display = 'none';
      } else if (mode === '2d_back') {
        photoMockupViewer.setActive(true, 'back');
        canvasContainer.style.display = 'none';
      } else if (mode === '2d_left') {
        photoMockupViewer.setActive(true, 'left');
        canvasContainer.style.display = 'none';
      } else if (mode === '2d_right') {
        photoMockupViewer.setActive(true, 'right');
        canvasContainer.style.display = 'none';
      }
    }
  );

  // 9. On-Page Product Creation Screen Manager
  const creationScreen = new CreationScreen(
    document.getElementById('product-creation-view'),
    catalog,
    (newProd) => {
      onProductSwitched(newProd);
    }
  );

  // 9.5. Product Catalog Dropdown Switcher
  let productSwitcher = null;
  if (productSwitcherRoot) {
    productSwitcher = new ProductSwitcher(
      productSwitcherRoot,
      catalog,
      () => {
        creationScreen.open(true);
      }
    );
  }

  const btnOpenAddProduct = document.getElementById('btn-open-add-product');
  if (btnOpenAddProduct) {
    btnOpenAddProduct.addEventListener('click', () => {
      creationScreen.open(true);
    });
  }

  const onProductSwitched = async (prod) => {
    syncDefaultLogos(prod);

    state.activeProduct = prod;
    state.productFrontPhoto = prod.frontPreview || null;
    state.productBackPhoto = prod.backPreview || null;
    state.productLeftPhoto = prod.leftPreview || null;
    state.productRightPhoto = prod.rightPreview || null;
    state.productTextureUrl = prod.textureUrl || null;

    // Adapt existing logos and texts to the new product's available zones
    if (prod.zones) {
      const validZones = Object.keys(prod.zones);
      const defaultZone = prod.zones['chest_left'] ? 'chest_left' : (prod.zones['chest_center'] ? 'chest_center' : validZones[0]);
      const ZONE_FALLBACKS = {
        chest_left: ['chest_left', 'leg_left', 'front', 'crown', 'chest_center', 'chest_right'],
        chest_right: ['chest_right', 'leg_right', 'side_right', 'side', 'chest_center', 'chest_left'],
        chest_center: ['chest_center', 'front', 'crown', 'leg_left', 'chest_left'],
        back_center: ['back_center', 'back', 'back_pocket', 'back_top', 'hood', 'side'],
        back_top: ['back_top', 'back_center', 'back', 'back_pocket', 'hood', 'side'],
        hood: ['hood', 'back_top', 'back_center', 'back', 'back_pocket'],
        sleeve_left: ['sleeve_left', 'side_left', 'side', 'leg_left', 'chest_left'],
        sleeve_right: ['sleeve_right', 'side_right', 'side', 'leg_right', 'chest_right'],
        leg_left: ['chest_left', 'front', 'crown', 'sleeve_left', 'chest_center'],
        leg_right: ['chest_right', 'side_right', 'side', 'sleeve_right', 'chest_center'],
        back_pocket: ['back_center', 'back', 'back_top', 'side', 'chest_center'],
        front: ['chest_left', 'chest_center', 'crown', 'leg_left'],
        side: ['back_center', 'back', 'back_pocket', 'sleeve_left', 'side_left', 'chest_right'],
        crown: ['chest_left', 'chest_center', 'front', 'leg_left'],
        side_left: ['sleeve_left', 'side', 'leg_left', 'chest_left'],
        side_right: ['sleeve_right', 'side', 'leg_right', 'chest_right'],
        back: ['back_center', 'back_pocket', 'back_top', 'side'],
        helmet_front: ['crown', 'front', 'chest_left', 'leg_left'],
        helmet_back: ['back', 'back_center', 'back_pocket', 'side'],
        trousers_thigh_left: ['leg_left', 'chest_left', 'front', 'crown'],
        trousers_thigh_right: ['leg_right', 'chest_right', 'side_right', 'side']
      };

      const items = [...(state.logos || []), ...(state.texts || [])];
      const usedZones = new Set(items.filter(item => validZones.includes(item.zone)).map(item => item.zone));
      const pickMappedZone = (oldZone) => {
        const candidates = [...(ZONE_FALLBACKS[oldZone] || []), defaultZone, ...validZones];
        const unused = candidates.find(z => validZones.includes(z) && !usedZones.has(z));
        if (unused) {
          usedZones.add(unused);
          return unused;
        }
        return candidates.find(z => validZones.includes(z)) || defaultZone;
      };

      const singleLogoZone = getSingleLogoZone(prod);
      items.forEach(item => {
        if (!validZones.includes(item.zone)) {
          item.zone = item.id === frontDefaultLogoId && prod.zones[singleLogoZone]
            ? singleLogoZone
            : pickMappedZone(item.zone);
          usedZones.add(item.zone);
          item.offsetX = 0;
          item.offsetY = 0;
        }
      });
    }

    state.selectedItemId = null;
    state.silhouette = prod.silhouette || 'tshirt';
    state.isSleeveless = prod.silhouette === 'tanktop' || !!prod.isSleeveless;
    // Pattern & Colors
    state.patternId = prod.patternId || (prod.colors?.accent && prod.colors.accent !== prod.colors.primary ? 'raglan_shoulder' : 'solid');

    const primaryCol = prod.colors?.primary || prod.baseColor || '#1b2034';
    const accentCol = prod.colors?.accent || prod.accentColor || '#ff4400';
    const collarCol = prod.colors?.collar || primaryCol;

    state.colors.primary = primaryCol;
    state.colors.accent = accentCol;
    state.colors.collar = collarCol;
    state.colors.secondary = prod.colors?.secondary || '#ffffff';
    state.colors.helmet = prod.colors?.helmet || '#ffffff';
    state.colors.torso = prod.colors?.torso || '#1B1A19';
    state.colors.trousers = prod.colors?.trousers || '#1b2034';
    state.colors.boots = prod.colors?.boots || '#1a1a1a';

    await textureEngine.render(state);
    // A newer selection may have happened while fabric/photo rendering awaited.
    if (state.activeProduct !== prod) return;

    if (viewer) {
      viewer.loadModel(prod.modelUrl || '/shirt_baked.glb');
      if (viewer.shirtMaterial && viewer.shirtMaterial.map) {
        viewer.shirtMaterial.map.needsUpdate = true;
      }
      viewer.updateDecals();
    }
    if (photoMockupViewer) {
      photoMockupViewer.render();
    }
    if (viewControls) {
      viewControls.setHasPhotos(!!(prod.frontPreview || prod.backPreview || prod.leftPreview || prod.rightPreview));
      viewControls.setMode('3d');
    }
    if (productSwitcher) productSwitcher.render();

    // Update Sidebar Header dynamically for Komplett-Outfit vs Single Garment
    const isWorker = prod?.silhouette === 'worker' || prod?.category === 'outfits';
    const titleEl = document.querySelector('.sidebar-title-main');
    const subEl = document.querySelector('.sidebar-title-sub');
    if (titleEl) {
      titleEl.textContent = isWorker ? 'DEIN KOMPLETT-OUTFIT' : prod.name.toUpperCase();
    }
    if (subEl) {
      subEl.textContent = isWorker ? 'Produkte zusammenstellen und personalisieren' : (prod.categoryName || 'Farben und Personalisierung anpassen');
    }

    setActiveTab('colors');
    clearTimeout(historyDebounce);
    historyManager.reset(state);
  };

  window.appSwitchProduct = onProductSwitched;
  catalog.onProductChange((newProd) => {
    onProductSwitched(newProd);
  });

  // 9. Setup History Manager (Ctrl+Z / Ctrl+Y)
  let activeTab = 'colors';
  let colorPanel = null;
  let elementsPanel = null;

  function renderActivePanel() {
    if (!tabContentRoot) return;
    tabContentRoot.innerHTML = '';
    if (activeTab === 'colors') {
      colorPanel = new ColorPanel(tabContentRoot, state, onStateChange, viewer);
    } else if (activeTab === 'elements') {
      elementsPanel = new ElementsPanel(tabContentRoot, state, onStateChange, setSelectedItem, {
        findPlacement: (type, item) => viewer?.findFreePlacement(type, item) || null
      });
    }
  }

  // Single selection shared by the 3D view and the Elements tab
  function setSelectedItem(id) {
    if (state.selectedItemId === (id || null)) return;
    state.selectedItemId = id || null;
    onStateUpdate('decals');
  }

  let historyDebounce = null;
  const commitHistoryNow = () => {
    clearTimeout(historyDebounce);
    historyManager.push(state);
  };

  const historyManager = new HistoryManager(state, (restoredState) => {
    clearTimeout(historyDebounce);
    Object.assign(state, restoredState);
    onStateUpdate();
    renderActivePanel();
  });

  const btnUndo = document.getElementById('btn-undo');
  const btnRedo = document.getElementById('btn-redo');
  if (btnUndo) btnUndo.addEventListener('click', () => historyManager.undo());
  if (btnRedo) btnRedo.addEventListener('click', () => historyManager.redo());

  // 10. State Update & History Push (split pipeline for smooth interaction)
  let updateTimeout = null;
  let pendingUpdateReason = null;
  const mergeReasons = (prev, next) => {
    if (!prev) return next;
    if (prev === next) return prev;
    return 'all';
  };

  const onStateUpdate = (reason = 'all') => {
    pendingUpdateReason = mergeReasons(pendingUpdateReason, reason);
    if (updateTimeout) cancelAnimationFrame(updateTimeout);
    updateTimeout = requestAnimationFrame(async () => {
      const currentReason = pendingUpdateReason || 'all';
      pendingUpdateReason = null;

      const isMultiMesh = !!viewer?.isMultiMesh;
      const needsTextureRender = !isMultiMesh || currentReason === 'texture';
      const needsDecals = currentReason === 'all' || currentReason === 'decals';

      if (needsTextureRender) {
        await textureEngine.render(state);
        if (viewer?.shirtMaterial?.map) {
          viewer.shirtMaterial.map.needsUpdate = true;
          viewer.requestRender();
        }
      }

      if (viewer) {
        if (currentReason === 'colors' || currentReason === 'all') {
          viewer.updateMaterialColor(state.colors);
        }
        if (needsDecals) {
          await viewer.updateDecals();
        }
      }

      if (photoMockupViewer?.active) {
        photoMockupViewer.render();
      }
    });
  };

  const onStateChange = (reason = 'all') => {
    onStateUpdate(reason);
    clearTimeout(historyDebounce);
    historyDebounce = setTimeout(() => {
      historyManager.push(state);
    }, 400);
  };

  const setActiveTab = async (tabName) => {
    activeTab = tabName;
    document.querySelectorAll('.stepper-tab, .tab-btn').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.tab === tabName);
    });

    // Update mobile next button label
    const btnMobileNext = document.getElementById('btn-mobile-next-step');
    if (btnMobileNext) {
      btnMobileNext.textContent = tabName === 'colors' ? 'Weiter: Elemente' : 'Angebot anfordern';
    }

    // Update drawer title and subtitle step indicator
    const mainTitle = document.querySelector('.sidebar-title-main');
    const subTitle = document.querySelector('.sidebar-title-sub');
    const prod = state.activeProduct;
    const isWorker = prod?.silhouette === 'worker' || prod?.category === 'outfits';
    const isMobile = typeof window !== 'undefined' && window.innerWidth <= 860;
    const productTitle = isWorker ? 'DEIN KOMPLETT-OUTFIT' : (prod?.name?.toUpperCase() || 'DEIN OUTFIT');

    if (tabName === 'colors') {
      if (mainTitle) mainTitle.textContent = productTitle;
      if (subTitle) subTitle.textContent = '1 / 2 · Produkte und Farben wählen';
    } else if (tabName === 'elements') {
      if (mainTitle) mainTitle.textContent = isMobile ? 'DEINE ELEMENTE' : productTitle;
      if (subTitle) subTitle.textContent = '2 / 2 · Texte und Bilder platzieren';
    }

    renderActivePanel();
  };

  // Material capabilities are known only once the asynchronous GLB load ends.
  canvasContainer.addEventListener('model-loaded', () => {
    if (activeTab === 'colors') colorPanel?.render();
  });
  renderActivePanel();
  isAppReady = true;
  initMobileSelectPicker();

  // 11. Wire up 3D Mouse Drag, Selection, and Corner Scaling
  viewer.onItemSelect = (type, itemId) => {
    setSelectedItem(itemId);
    if (activeTab !== 'elements') {
      setActiveTab('elements');
    } else if (elementsPanel) {
      elementsPanel.render();
    }
  };

  viewer.onDeselect = () => {
    if (state.selectedItemId) {
      setSelectedItem(null);
      if (activeTab === 'elements' && elementsPanel) elementsPanel.render();
    }
  };

  // 11.5. Direct 3D Part Picking (Click on shirt elements)
  viewer.onPartClick = (partId) => {
    if (activeTab !== 'colors') {
      setActiveTab('colors');
    }
    if (colorPanel) {
      colorPanel.setActiveZone(partId);
    }
  };

  viewer.onItemDrag = () => onStateUpdate('decals');
  viewer.onItemScale = () => onStateUpdate('decals');
  viewer.onItemRotate = () => onStateUpdate('decals');

  viewer.onItemDragEnd = () => {
    onStateUpdate('decals');
    commitHistoryNow();
    if (activeTab === 'elements' && elementsPanel) elementsPanel.render();
  };

  // 12. Stepper Tab Navigation Buttons
  document.querySelectorAll('.stepper-tab, .tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      setActiveTab(btn.dataset.tab);
    });
  });

  // Mobile Bottom "Weiter" Button
  const btnMobileNext = document.getElementById('btn-mobile-next-step');
  if (btnMobileNext) {
    btnMobileNext.addEventListener('click', () => {
      if (activeTab === 'colors') {
        setActiveTab('elements');
      } else {
        const quoteModal = new QuoteModal(viewer, state);
        quoteModal.open();
      }
    });
  }

  // 12.1. Change Product HUD Button
  const btnChangeProduct = document.getElementById('btn-change-product');
  if (btnChangeProduct) {
    btnChangeProduct.addEventListener('click', () => {
      // Toggle product switcher dropdown or open modal
      if (productSwitcher) {
        productSwitcher.toggleDropdown();
      }
    });
  }

  // 12.1a. Fullscreen / Expanded 3D Stage Mode
  const btnFullscreenStage = document.getElementById('btn-fullscreen-stage');
  const modalWindow = document.getElementById('configurator-modal-window');
  if (btnFullscreenStage && modalWindow) {
    btnFullscreenStage.addEventListener('click', () => {
      const isExpanded = modalWindow.classList.toggle('stage-expanded');
      const iconExpand = btnFullscreenStage.querySelector('.icon-expand');
      const iconCollapse = btnFullscreenStage.querySelector('.icon-collapse');
      const fsText = btnFullscreenStage.querySelector('.fs-text');
      if (iconExpand) iconExpand.style.display = isExpanded ? 'none' : 'inline-block';
      if (iconCollapse) iconCollapse.style.display = isExpanded ? 'inline-block' : 'none';
      if (fsText) fsText.textContent = isExpanded ? 'SCHLIESSEN' : '3D VOLLBILD';

      setTimeout(() => {
        if (viewer) viewer.onWindowResize();
      }, 100);
      setTimeout(() => {
        if (viewer) viewer.onWindowResize();
      }, 350);
    });
  }

  // 12.1b. Mobile Export HUD button (desktop uses the sidebar footer button)
  const btnHudExport = document.getElementById('btn-hud-export');
  if (btnHudExport) {
    btnHudExport.addEventListener('click', () => new ExportModal(viewer, state).open());
  }

  // 12.2. Close Configurator Button (Figma Frame 1876:9611 Discard Modal)
  const triggerCloseConfigurator = () => {
    const discardModal = new DiscardModal(
      () => {
        const exportModal = new ExportModal(viewer, state);
        exportModal.open();
      },
      () => {
        const modalBackdrop = document.getElementById('configurator-modal-backdrop');
        const shopBackdrop = document.querySelector('.shop-background-backdrop');
        if (modalBackdrop) modalBackdrop.style.display = 'none';
        if (shopBackdrop) shopBackdrop.style.display = 'none';
      }
    );
    discardModal.open();
  };

  const btnCloseConfigurator = document.getElementById('btn-close-configurator');
  if (btnCloseConfigurator) {
    btnCloseConfigurator.addEventListener('click', triggerCloseConfigurator);
  }
  const btnStageClose = document.getElementById('btn-stage-close');
  if (btnStageClose) {
    btnStageClose.addEventListener('click', triggerCloseConfigurator);
  }

  // 13. Randomize Design Button
  const btnRandomize = document.getElementById('btn-randomize');
  if (btnRandomize) {
    btnRandomize.addEventListener('click', () => {
      const randomPattern = PATTERNS[Math.floor(Math.random() * PATTERNS.length)];
      state.patternId = randomPattern.id;

      const paletteCopy = [...SPORT_PALETTES].sort(() => 0.5 - Math.random());
      state.colors.primary = paletteCopy[0].hex;
      state.colors.accent = paletteCopy[1].hex;
      state.colors.collar = paletteCopy[2].hex;
      state.colors.secondary = paletteCopy[3].hex;

      onStateUpdate();
      commitHistoryNow();
      renderActivePanel();
    });
  }

  // 14. Project Import Function
  const loadProjectDesign = (importedData) => {
    if (importedData.patternId) state.patternId = importedData.patternId;
    if (importedData.colors) state.colors = { ...state.colors, ...importedData.colors };
    if (Array.isArray(importedData.texts)) state.texts = importedData.texts;
    if (Array.isArray(importedData.logos)) state.logos = importedData.logos;
    state.selectedItemId = null;

    onStateUpdate();
    commitHistoryNow();
    renderActivePanel();
  };

  // 15. Import Modal Trigger
  const btnImport = document.getElementById('btn-open-import');
  if (btnImport) {
    btnImport.addEventListener('click', () => {
      const modal = new ImportModal((designData) => {
        loadProjectDesign(designData);
      });
      modal.open();
    });
  }

  // 16. Drag & Drop JSON file directly on 3D Viewport
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('drop', (e) => {
    if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
      const file = e.dataTransfer.files[0];
      if (file.name.endsWith('.json') || file.type === 'application/json') {
        e.preventDefault();
        const reader = new FileReader();
        reader.onload = (event) => {
          try {
            const data = JSON.parse(event.target.result);
            loadProjectDesign(data);
          } catch (err) {
            console.error('Failed to parse dropped JSON project:', err);
          }
        };
        reader.readAsText(file);
      }
    }
  });

  // 17. Entwurf speichern (Save to Customer Account or prompt Login)
  const btnSidebarExport = document.getElementById('btn-sidebar-export');
  if (btnSidebarExport) {
    btnSidebarExport.addEventListener('click', () => {
      const modal = new SaveDraftModal(viewer, state);
      modal.open();
    });
  }

  // 17.1 Download / Export Modal (Opens overlay to save PDF, PNG, JPG)
  const btnSidebarDownload = document.getElementById('btn-sidebar-download');
  if (btnSidebarDownload) {
    btnSidebarDownload.addEventListener('click', () => {
      const modal = new ExportModal(viewer, state);
      modal.open();
    });
  }

  // 17b. Direct Quote Request Modal
  const btnSidebarQuote = document.getElementById('btn-sidebar-quote');
  if (btnSidebarQuote) {
    btnSidebarQuote.addEventListener('click', () => {
      const quoteModal = new QuoteModal(viewer, state);
      quoteModal.open();
    });
  }

  // 18. Keyboard Delete / Backspace to delete selected item
  window.addEventListener('keydown', (e) => {
    if (e.key === 'Delete' || e.key === 'Backspace') {
      const activeEl = document.activeElement;
      const tag = activeEl ? activeEl.tagName.toLowerCase() : '';
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || activeEl?.isContentEditable) {
        return; // Let user edit text inside form fields
      }

      if (state.selectedItemId) {
        e.preventDefault();
        const selectedId = state.selectedItemId;
        const isText = state.texts.some(t => t.id === selectedId);
        const isLogo = state.logos.some(l => l.id === selectedId);

        if (isText) {
          state.texts = state.texts.filter(t => t.id !== selectedId);
        } else if (isLogo) {
          state.logos = state.logos.filter(l => l.id !== selectedId);
        }

        state.selectedItemId = null;
        onStateUpdate();
        commitHistoryNow();
        renderActivePanel();
      }
    }
  });
});
