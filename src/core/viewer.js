import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/examples/jsm/loaders/DRACOLoader.js';
import { resolveAssetUrl } from './products.js';
import { getMaterialColorControls } from './materialColors.js';
import { applyMaterialColorway, disposeMaterialColorway } from './materialColorways.js';
import { ModelLoadingIndicator } from '../components/modelLoading.js';
import { DecalGeometry } from 'three/addons/geometries/DecalGeometry.js';
import { ConvexGeometry } from 'three/addons/geometries/ConvexGeometry.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { FabricTextureGenerator } from './fabricTexture.js';
import { ModelStorage } from './modelStorage.js';
import { t } from './i18n.js';

export class ShirtViewer {
  constructor(containerElement, textureEngine, getStateFn) {
    this.container = containerElement;
    this.textureEngine = textureEngine;
    this.getState = getStateFn || (() => ({}));

    this.scene = null;
    this.camera = null;
    this.renderer = null;
    this.controls = null;
    this.shirtMesh = null;
    this.shirtMaterial = null;
    this.shirtGroup = null;
    this.productMeshes = [];
    this.materialGroups = new Map();
    this.clonedMaterials = new Map();
    this.isMultiMesh = false;
    this.decalGroup = new THREE.Group();
    this._loadId = 0;
    this.shadowMesh = null;
    this.cameraTransition = null;
    this.componentVisibility = { prints: true, straps: true, inside: true };
    this.isWireframe = false;

    this._needsRender = true;
    this._rafId = null;

    this.isAutoRotating = false;
    this.isTransitioningCamera = false;

    // Raycasting & Interaction Modes: 'idle', 'move', 'scale', 'rotate'
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this.mouse = new THREE.Vector2();
    this.dragMode = 'idle';
    this.draggedItem = null;
    this.draggedType = null; // 'text' or 'logo'
    this.dragStartUV = null;
    this.dragStartOffset = null;
    this.dragStartFontSize = 50;
    this.dragStartScale = 1.0;
    this.dragStartRotation = 0;
    this.dragStartDistance = 0;
    this.activeHandle = null;

    // Gizmo & Decals State
    this.gizmoGroup = null;
    this.selectedDecalMesh = null;
    this.isDragging = false;
    this.isTransforming = false;

    // Callbacks
    this.onItemSelect = null;
    this.onItemDrag = null;
    this.onItemScale = null;
    this.onItemRotate = null;
    this.onItemDragEnd = null;
    this.onDeselect = null;
    this.onBackgroundChange = null;

    this.lights = {};
    this.currentTheme = 'dark';
    this.currentBackground = 'dark';
    try {
      this.currentBackground = localStorage.getItem('sobral_viewer_bg') || 'dark';
    } catch (e) {}

    this._isUpdatingControls = false;
    this._prevCamPos = new THREE.Vector3();
    this._prevCamQuat = new THREE.Quaternion();
    this._prevTarget = new THREE.Vector3();

    this.loadingIndicator = new ModelLoadingIndicator(this.container, () => this.loadModel(this.lastRequestedModelUrl));
    this.init();
  }

  init() {
    const width = this.container.clientWidth || window.innerWidth;
    const height = this.container.clientHeight || window.innerHeight;
    const mobileLayout = window.matchMedia('(max-width: 860px)').matches;
    this.mobileLayout = mobileLayout;
    this.displayPixelRatio = Math.min(window.devicePixelRatio, 1.5);
    this.restoreOrbitResolution = false;

    // 1. Scene
    this.scene = new THREE.Scene();

    // 2. Camera
    this.camera = new THREE.PerspectiveCamera(38, width / height, 0.02, 100);
    this.camera.position.set(0, 0.05, 1.55);

    // 3. Renderer
    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      preserveDrawingBuffer: true,
      powerPreference: 'high-performance'
    });
    this.renderer.setPixelRatio(this.displayPixelRatio);
    this.renderer.setSize(width, height);
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.0;
    this.renderer.shadowMap.enabled = !mobileLayout;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.container.appendChild(this.renderer.domElement);

    // 4. OrbitControls
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = mobileLayout ? 0.14 : 0.06;
    this.controls.enablePan = false;
    this.controls.minDistance = 0.58;
    this.controls.maxDistance = 2.5;
    this.controls.minPolarAngle = 0.08;
    this.controls.maxPolarAngle = Math.PI * 0.58;
    this.controls.target.set(0, 0.05, 0);
    this.controls.update();

    this.controls.addEventListener('change', () => {
      if (!this._isUpdatingControls) {
        this.requestRender();
      }
    });
    this.controls.addEventListener('start', () => {
      this.cameraTransition = null;
      this.restoreOrbitResolution = false;
      if (this.mobileLayout && this.renderer.getPixelRatio() > 1) {
        this.renderer.setPixelRatio(1);
      }
      this.requestRender();
    });
    this.controls.addEventListener('end', () => {
      this.restoreOrbitResolution = this.mobileLayout;
      this.requestRender();
    });

    // 5. Lighting Setup
    this.setupLighting();

    // 6. Ground Shadow & Decals
    this.setupGroundShadow();
    this.scene.add(this.decalGroup);
    this.setBackground(this.currentBackground);

    // 7. Load GLB Model (Active product model or default)
    const initialModelUrl = this.getState()?.activeProduct?.modelUrl || '/shirt_baked.glb';
    this.loadModel(initialModelUrl);

    // 8. Event Listeners for Raycasting & Gizmo Controls
    this.setupPointerEvents();
    window.addEventListener('resize', this.onWindowResize.bind(this));

    // 9. Start On-Demand Render Loop
    this.animate = this.animate.bind(this);
    this.requestRender();
  }

  setupLighting() {
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.75);
    this.scene.add(ambientLight);
    this.lights.ambient = ambientLight;

    const keyLight = new THREE.DirectionalLight(0xffffff, 1.4);
    keyLight.position.set(2, 3, 2.5);
    keyLight.castShadow = this.renderer.shadowMap.enabled;
    keyLight.shadow.mapSize.width = 1024;
    keyLight.shadow.mapSize.height = 1024;
    keyLight.shadow.bias = -0.0001;
    this.scene.add(keyLight);
    this.lights.key = keyLight;

    const fillLight = new THREE.DirectionalLight(0xdbeafe, 0.7);
    fillLight.position.set(-2.5, 2, 2);
    this.scene.add(fillLight);
    this.lights.fill = fillLight;

    const rimLight = new THREE.DirectionalLight(0xfff7ed, 0.85);
    rimLight.position.set(0, 3, -2.5);
    this.scene.add(rimLight);
    this.lights.rim = rimLight;
  }

  setupGroundShadow() {
    const shadowGeo = new THREE.PlaneGeometry(0.8, 0.8);
    const shadowCanvas = document.createElement('canvas');
    shadowCanvas.width = 256;
    shadowCanvas.height = 256;
    const sCtx = shadowCanvas.getContext('2d');
    const grad = sCtx.createRadialGradient(128, 128, 10, 128, 128, 120);
    grad.addColorStop(0, 'rgba(0,0,0,0.45)');
    grad.addColorStop(0.5, 'rgba(0,0,0,0.15)');
    grad.addColorStop(1, 'rgba(0,0,0,0)');
    sCtx.fillStyle = grad;
    sCtx.fillRect(0, 0, 256, 256);

    const shadowTex = new THREE.CanvasTexture(shadowCanvas);
    const shadowMat = new THREE.MeshBasicMaterial({
      map: shadowTex,
      transparent: true,
      opacity: 0.6,
      depthWrite: false
    });

    const shadowMesh = new THREE.Mesh(shadowGeo, shadowMat);
    shadowMesh.rotation.x = -Math.PI / 2;
    shadowMesh.position.y = -0.32;
    this.shadowMesh = shadowMesh;
    this.scene.add(shadowMesh);
  }

  loadModel(modelUrl = '/shirt_baked.glb') {
    this._loadId = (this._loadId || 0) + 1;
    const currentLoadId = this._loadId;
    this.lastRequestedModelUrl = modelUrl;
    this.pendingReadyLoadId = null;
    this.isModelLoading = true;
    this.loadingIndicator.show();

    if (this.shirtGroup) {
      this.scene.remove(this.shirtGroup);
      this.shirtGroup.traverse((node) => {
        if (node.isMesh) {
          if (node.geometry) node.geometry.dispose();
          if (node.material) {
            const mats = Array.isArray(node.material) ? node.material : [node.material];
            mats.forEach(m => {
              disposeMaterialColorway(m);
              m._sobralTintMap?.dispose();
              m._sobralShadeMap?.dispose();
              m.dispose();
            });
          }
        }
      });
      this.shirtGroup = null;
      this.shirtMesh = null;
    }
    this.shirtMaterial = null;
    this.productMeshes = [];
    this.loadedModelUrl = null;
    this.materialGroups.clear();
    this.clonedMaterials.clear();

    const loader = new GLTFLoader();
    const dracoLoader = new DRACOLoader();
    dracoLoader.setDecoderPath(resolveAssetUrl('/draco/'));
    loader.setDRACOLoader(dracoLoader);
    const product = this.getState()?.activeProduct;
    const assetUrl = window.matchMedia('(max-width: 860px)').matches &&
      product?.modelUrl === modelUrl && product.mobileModelUrl
      ? product.mobileModelUrl
      : modelUrl;
    loader.load(
      assetUrl,
      async (gltf) => {
        dracoLoader.dispose();
        if (this._loadId !== currentLoadId) {
          this.disposeUnloadedModel(gltf.scene);
          return;
        }
        this.loadingIndicator.prepare();
        // Paint the preparation indicator before CPU-heavy mesh/texture work.
        await new Promise(resolve => requestAnimationFrame(() => setTimeout(resolve, 0)));
        if (this._loadId !== currentLoadId) {
          this.disposeUnloadedModel(gltf.scene);
          return;
        }
        try {
        const root = gltf.scene;

        const meshesInGltf = [];
        root.traverse((node) => {
          if (!node.isMesh) return;
          meshesInGltf.push(node);
          // navy share per vertex (glTF _SOBRALSEC) for the zone shader
          const g = node.geometry, key = g && Object.keys(g.attributes).find(k => /^_?sobralsec$/i.test(k));
          if (key && key !== 'sobralSec') { g.setAttribute('sobralSec', g.attributes[key]); g.deleteAttribute(key); }
        });

        // Modular Worker mannequin splitting: extract Worker_boots from Worker_neutral
        const workerNeutral = meshesInGltf.find(m => m.name === 'Worker_neutral');
        if (workerNeutral && !meshesInGltf.some(m => m.name === 'Worker_boots')) {
          const srcGeo = workerNeutral.geometry;
          const pos = srcGeo.attributes.position;
          const index = srcGeo.index;
          if (pos && index) {
            const bootIndices = [];
            const neutralIndices = [];
            for (let i = 0; i < index.count; i += 3) {
              const a = index.getX(i);
              const ya = pos.getY(a);
              if (ya < -0.6) {
                bootIndices.push(index.getX(i), index.getX(i + 1), index.getX(i + 2));
              } else {
                neutralIndices.push(index.getX(i), index.getX(i + 1), index.getX(i + 2));
              }
            }

            const createSubGeometry = (indices) => {
              const subGeo = new THREE.BufferGeometry();
              const oldNorm = srcGeo.attributes.normal;
              const oldUv = srcGeo.attributes.uv;
              const oldToNew = new Map();
              const newPos = [];
              const newNorm = [];
              const newUv = [];
              const newIndices = [];

              for (let i = 0; i < indices.length; i++) {
                const oldIdx = indices[i];
                let newIdx = oldToNew.get(oldIdx);
                if (newIdx === undefined) {
                  newIdx = oldToNew.size;
                  oldToNew.set(oldIdx, newIdx);
                  newPos.push(pos.getX(oldIdx), pos.getY(oldIdx), pos.getZ(oldIdx));
                  if (oldNorm) newNorm.push(oldNorm.getX(oldIdx), oldNorm.getY(oldIdx), oldNorm.getZ(oldIdx));
                  if (oldUv) newUv.push(oldUv.getX(oldIdx), oldUv.getY(oldIdx));
                }
                newIndices.push(newIdx);
              }

              subGeo.setAttribute('position', new THREE.Float32BufferAttribute(newPos, 3));
              if (oldNorm) subGeo.setAttribute('normal', new THREE.Float32BufferAttribute(newNorm, 3));
              if (oldUv) subGeo.setAttribute('uv', new THREE.Float32BufferAttribute(newUv, 2));
              subGeo.setIndex(newIndices);
              subGeo.computeBoundingBox();
              subGeo.computeBoundingSphere();
              return subGeo;
            };

            const bootGeo = createSubGeometry(bootIndices);
            const cleanNeutGeo = createSubGeometry(neutralIndices);

            workerNeutral.geometry = cleanNeutGeo;

            const origMat = Array.isArray(workerNeutral.material) ? workerNeutral.material[0] : workerNeutral.material;
            const bootMat = origMat.clone();
            bootMat.name = 'boots';
            bootMat.userData = { sobralRole: 'boots' };

            const bootMesh = new THREE.Mesh(bootGeo, bootMat);
            bootMesh.name = 'Worker_boots';
            bootMesh.position.copy(workerNeutral.position);
            bootMesh.rotation.copy(workerNeutral.rotation);
            bootMesh.scale.copy(workerNeutral.scale);
            if (workerNeutral.parent) {
              workerNeutral.parent.add(bootMesh);
            } else {
              root.add(bootMesh);
            }
            meshesInGltf.push(bootMesh);
          }
        }

        // The visible inner top (T-shirt / hoodie under an open jacket) gets its own
        // 'torso' material so it can be recoloured apart from face and hands.
        if (product?.modelUrl === modelUrl && product.trimAbove?.length) {
          this.trimTrianglesAbove(meshesInGltf, product.trimAbove);
        }
        // skin is never metal: some scans carry a stray metalness map that
        // makes palms look like glass
        for (const name of product?.modelUrl === modelUrl ? product.matteMeshes || [] : []) {
          const material = meshesInGltf.find(m => m.name === name)?.material;
          if (material) { material.metalness = 0; material.metalnessMap = null; material.needsUpdate = true; }
        }
        // hands whose scan photo is unusable: one even, matte skin over the whole hand
        for (const name of product?.modelUrl === modelUrl ? product.plainSkin || [] : []) {
          const mesh = meshesInGltf.find(m => m.name === name);
          const material = mesh?.material, geo = mesh?.geometry;
          if (!material?.map || !geo?.index) continue;
          const sample = this.sampleMapImage(material.map), uv = geo.attributes.uv, index = geo.index;
          const cols = [];
          for (let t = 0; t < index.count; t += 3 * 11) {
            const ids = [index.getX(t), index.getX(t + 1), index.getX(t + 2)];
            cols.push(sample(ids.reduce((sum, i) => sum + uv.getX(i), 0) / 3, ids.reduce((sum, i) => sum + uv.getY(i), 0) / 3));
          }
          const med = [0, 1, 2].map(c => cols.map(x => x[c]).sort((a, b) => a - b)[Math.floor(cols.length / 2)] / 255);
          for (const key of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap']) material[key] = null;
          material.color.setRGB(med[0] * 0.92, med[1] * 0.88, med[2] * 0.86, THREE.SRGBColorSpace);
          material.metalness = 0;
          material.roughness = product?.plainSkinSoft ? 0.92 : 0.7;
          if (product?.plainSkinSoft) {
            // Soften backface-flip contrast inside open scan seams on hands.
            material.emissive.copy(material.color);
            material.emissiveIntensity = 0.32;
          }
          // smooth shading across the scan's split vertices
          const pos = geo.attributes.position, keyOf = new Map(), acc = new Map();
          const normal = geo.attributes.normal;
          for (let i = 0; i < pos.count; i++) {
            const k = `${Math.round(pos.getX(i) / 1e-4)},${Math.round(pos.getY(i) / 1e-4)},${Math.round(pos.getZ(i) / 1e-4)}`;
            keyOf.set(i, k);
            const a = acc.get(k) || [0, 0, 0];
            a[0] += normal.getX(i); a[1] += normal.getY(i); a[2] += normal.getZ(i);
            acc.set(k, a);
          }
          for (let i = 0; i < pos.count; i++) {
            const a = acc.get(keyOf.get(i)), l = Math.hypot(...a) || 1;
            normal.setXYZ(i, a[0] / l, a[1] / l, a[2] / l);
          }
          normal.needsUpdate = true;
          material.needsUpdate = true;
        }
        for (const { mesh: name, shrink = 0.96 } of product?.modelUrl === modelUrl ? product.hullFill || [] : []) {
          const mesh = meshesInGltf.find(m => m.name === name);
          const pos = mesh?.geometry?.attributes.position;
          if (!pos) continue;
          for (const side of [-1, 1]) {
            const pts = [];
            for (let i = 0; i < pos.count; i++) if (pos.getX(i) * side > 0) pts.push(new THREE.Vector3(pos.getX(i), pos.getY(i), pos.getZ(i)));
            if (pts.length < 20) continue;
            const c = pts.reduce((a, p) => a.add(p), new THREE.Vector3()).multiplyScalar(1 / pts.length);
            const hull = new ConvexGeometry(pts.map(p => p.clone().sub(c).multiplyScalar(shrink).add(c)));
            hull.computeVertexNormals();
            const material = mesh.material.clone();
            material.side = THREE.FrontSide;
            const fill = new THREE.Mesh(hull, material);
            fill.name = `${name}_hull`;
            fill.position.copy(mesh.position);
            fill.quaternion.copy(mesh.quaternion);
            fill.scale.copy(mesh.scale);
            fill.userData.sobralNoDecal = true;
            fill.raycast = () => {};
            mesh.parent.add(fill);
          }
        }
        if (product?.modelUrl === modelUrl && product.plainPalms?.length) {
          this.plainPalms(meshesInGltf, product.plainPalms);
        }
        if (product?.modelUrl === modelUrl && product.dropBoxes?.length) {
          this.dropTrianglesInBoxes(meshesInGltf, product.dropBoxes);
        }
        if (product?.modelUrl === modelUrl && product.flattenDents?.length) {
          this.flattenMeshDents(meshesInGltf, product.flattenDents);
        }
        if (product?.modelUrl === modelUrl && product.fillHoles?.length) {
          this.fillMeshHoles(meshesInGltf, product.fillHoles);
        }
        if (product?.modelUrl === modelUrl && product.dropFragments?.length) {
          this.dropLooseFragments(meshesInGltf, product.dropFragments);
        }
        if (product?.modelUrl === modelUrl && product.textureRepairs?.length) {
          this.repairTextureSpots(meshesInGltf, product.textureRepairs);
        }
        if (product?.modelUrl === modelUrl && product.foreignCleanup?.length) {
          this.detachForeignTriangles(meshesInGltf, product.foreignCleanup);
        }
        if (product?.modelUrl === modelUrl && product.torsoParts?.length) {
          this.splitTorsoParts(meshesInGltf, product.torsoParts);
          // a textured hole patch (fillHoles) of a mesh that became fabric as a
          // whole is the same fabric: it takes that material and its colour
          for (const part of product.torsoParts) {
            const source = meshesInGltf.find(m => m.name === part.mesh);
            const patch = meshesInGltf.find(m => m.name === `${part.mesh}_patch` && m.material.map);
            if (source && patch && !part.y && !Array.isArray(source.material) && source.material.map) patch.material = source.material;
          }
        }

        const isSobralSortiment = modelUrl.includes('/models/sobral-') || meshesInGltf.length > 1;
        this.isMultiMesh = isSobralSortiment;

        if (isSobralSortiment) {
          this.isAiModel = true;
          meshesInGltf.forEach((node) => {
            this.productMeshes.push(node);
            node.castShadow = true;
            node.receiveShadow = true;

            const sourceMaterials = Array.isArray(node.material) ? node.material : [node.material];
            const materials = sourceMaterials.map((source) => {
              let material = this.clonedMaterials.get(source.uuid);
              if (!material) {
                material = source.clone();
                this.clonedMaterials.set(source.uuid, material);
                const role = material.userData?.sobralRole || material.name;
                if (!this.materialGroups.has(role)) {
                  this.materialGroups.set(role, new Set());
                }
                this.materialGroups.get(role).add(material);
              }
              return material;
            });
            node.material = Array.isArray(node.material) ? materials : materials[0];

            // Prevent waist bleed & z-fighting between jacket hem and trousers waist
            if (node.name === 'Worker_trousers') {
              node.renderOrder = 1;
              materials.forEach(mat => {
                mat.polygonOffset = true;
                mat.polygonOffsetFactor = 1.0;
                mat.polygonOffsetUnits = 1.0;
              });
            } else if (node.name === 'Worker_fabric_primary') {
              node.renderOrder = 2;
            } else if (node.name === 'Worker_boots') {
              node.renderOrder = 1;
            } else if (node.name === 'Worker_helmet') {
              node.renderOrder = 3;
            }
          });

          // Set primary mesh reference for raycasting fallback
          for (const mesh of meshesInGltf) {
            if (mesh.material?.userData?.sobralCapLine) this.clipBelowCapLine(mesh.material, mesh.material.userData.sobralCapLine);
          }
          if (product?.modelUrl === modelUrl && product.greySkin?.length) {
            for (const { mesh: name, color } of product.greySkin) {
              meshesInGltf.filter(m => m.name === name).forEach(m => this.applyGreyToSkin(m.material, color));
            }
          }
          this.shirtMesh = meshesInGltf[0] || null;

          // Standalone single garment / helmet mode
          root.updateMatrixWorld(true);
          const bounds = new THREE.Box3().setFromObject(root);
          const size = bounds.getSize(new THREE.Vector3());
          const maxSize = Math.max(size.x, size.y, size.z);
          if (maxSize > 0) {
            const displayHeight = 0.72;
            root.scale.multiplyScalar(displayHeight / maxSize);
            root.updateMatrixWorld(true);
          }
          const center = new THREE.Box3().setFromObject(root).getCenter(new THREE.Vector3());
          root.position.sub(center);
          root.position.y += 0.05;
          root.updateMatrixWorld(true);

          this.scene.add(root);
          this.shirtGroup = root;

          if (this.shadowMesh) {
            const isWorker = this.getState().activeProduct?.silhouette === 'worker';
            const bbox = new THREE.Box3().setFromObject(root);
            this.shadowMesh.position.y = bbox.min.y + 0.002;
            this.shadowMesh.scale.set(isWorker ? 1.5 : 1.0, isWorker ? 1.5 : 1.0, isWorker ? 1.5 : 1.0);
          }

          if (this.controls) {
            const isWorker = this.getState().activeProduct?.silhouette === 'worker';
            this.controls.enablePan = false;
            this.controls.minDistance = isWorker ? 0.58 : 0.48;
            this.controls.maxDistance = 3.5;
            this.controls.minPolarAngle = 0.08;
            this.controls.maxPolarAngle = Math.PI * 0.58;
            this.controls.target.set(0, 0.05, 0);
            this.camera.position.set(0, 0.05, 1.55);
            this.controls.update();
          }

          // Expose actual material capabilities only after this model is ready.
          this.loadedModelUrl = modelUrl;
          this.updateMaterialColor(this.getState().colors);
          this.updateDecals();
          this.setComponentVisibility(this.componentVisibility);
          if (this.isWireframe) this.setWireframe(true);
        } else {
          // Legacy single mesh mode (/shirt_baked.glb)
          this.isAiModel = false;
          root.traverse((child) => {
            if (child.isMesh) {
              this.shirtMesh = child;
              this.productMeshes.push(child);

              const origMat = child.material;
              const dynamicTexture = this.textureEngine.getTexture();
              if (this.renderer) {
                dynamicTexture.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
              }

              let normalMap = origMat?.normalMap || null;
              if (!normalMap) {
                const normalCanvas = FabricTextureGenerator.getFabricNormalMapCanvas();
                const fabricNormalTex = new THREE.CanvasTexture(normalCanvas);
                fabricNormalTex.wrapS = THREE.RepeatWrapping;
                fabricNormalTex.wrapT = THREE.RepeatWrapping;
                fabricNormalTex.repeat.set(24, 24);
                fabricNormalTex.needsUpdate = true;
                normalMap = fabricNormalTex;
              }

              this.shirtMaterial = new THREE.MeshStandardMaterial({
                map: dynamicTexture,
                normalMap: normalMap,
                normalScale: new THREE.Vector2(0.4, 0.4),
                roughness: 0.9,
                metalness: 0.02,
                aoMap: origMat?.aoMap || null,
                aoMapIntensity: 0.7,
                side: THREE.DoubleSide,
                transparent: true,
                alphaTest: 0.5
              });

              child.material = this.shirtMaterial;
              child.castShadow = true;
              child.receiveShadow = true;

              this.textureEngine.render(this.getState()).then(() => {
                dynamicTexture.needsUpdate = true;
                this.requestRender();
              });
            }
          });

          // Compute Bounding Box and scale/center dynamically
          const box = new THREE.Box3().setFromObject(root);
          const size = box.getSize(new THREE.Vector3());
          const maxDim = Math.max(size.x, size.y, size.z);
          if (maxDim > 0.001) {
            const targetDim = 0.85;
            const scaleFactor = targetDim / maxDim;
            root.scale.set(scaleFactor, scaleFactor, scaleFactor);
          }

          const updatedBox = new THREE.Box3().setFromObject(root);
          const center = updatedBox.getCenter(new THREE.Vector3());
          root.position.sub(center);
          root.position.y += 0.05;

          this.scene.add(root);
          this.shirtGroup = root;

          if (this.shadowMesh) {
            const isWorker = this.getState().activeProduct?.silhouette === 'worker';
            const bbox = new THREE.Box3().setFromObject(root);
            this.shadowMesh.position.y = bbox.min.y + 0.002;
            this.shadowMesh.scale.set(isWorker ? 1.5 : 1.0, isWorker ? 1.5 : 1.0, isWorker ? 1.5 : 1.0);
          }

          if (this.controls) {
            const isWorker = this.getState().activeProduct?.silhouette === 'worker';
            this.controls.enablePan = false;
            this.controls.minDistance = isWorker ? 0.58 : 0.48;
            this.controls.maxDistance = 3.5;
            this.controls.minPolarAngle = 0.08;
            this.controls.maxPolarAngle = Math.PI * 0.58;
            this.controls.target.set(0, 0.05, 0);
            this.camera.position.set(0, 0.05, 1.55);
            this.controls.update();
          }
        }
        this.loadedModelUrl = modelUrl;
        this.container.dispatchEvent(new CustomEvent('model-loaded'));
        // animate() hides the indicator only after rendering the first frame.
        this.pendingReadyLoadId = currentLoadId;
        this.requestRender();
        } catch (error) {
          this.failModelLoad(currentLoadId, error);
        }
      },
      (event) => {
        if (this._loadId === currentLoadId) this.loadingIndicator.update(event);
      },
      (error) => {
        dracoLoader.dispose();
        this.failModelLoad(currentLoadId, error);
      }
    );
  }

  disposeUnloadedModel(root) {
    root.traverse(node => {
      if (!node.isMesh) return;
      node.geometry?.dispose();
      for (const material of Array.isArray(node.material) ? node.material : [node.material]) {
        if (!material) continue;
        for (const value of Object.values(material)) if (value?.isTexture) value.dispose();
        material.dispose();
      }
    });
  }

  failModelLoad(loadId, error) {
    if (this._loadId !== loadId) return;
    this.isModelLoading = false;
    this.pendingReadyLoadId = null;
    this.loadedModelUrl = null;
    this.loadingIndicator.fail();
    console.error('Error loading 3D model:', error);
  }

  getColorControls() {
    const product = this.getState().activeProduct;
    if (!product || this.loadedModelUrl !== product.modelUrl) return [];
    return getMaterialColorControls(product, this.materialGroups.keys());
  }

  // Texels of a material's map under the triangles of the given geometries
  // (centroid samples), for colour tests and the shade reference.
  sampleMapImage(map, maxSize = 1024) {
    const image = map?.image;
    if (!image?.width || !image?.height) return null;
    const scale = Math.min(1, maxSize / Math.max(image.width, image.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(image.width * scale));
    canvas.height = Math.max(1, Math.round(image.height * scale));
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const { data, width, height } = context.getImageData(0, 0, canvas.width, canvas.height);
    const flipY = map.flipY;
    return (u, v) => {
      u -= Math.floor(u);
      v -= Math.floor(v);
      const x = Math.min(width - 1, Math.floor(u * width));
      const y = Math.min(height - 1, Math.floor((flipY ? 1 - v : v) * height));
      const i = (y * width + x) * 4;
      return [data[i], data[i + 1], data[i + 2]];
    };
  }

  /**
   * Give the inner top its own 'torso' material. A part is either a whole mesh
   * ({ mesh }) or the triangles of a shared scan mesh that match a region rule
   * (local mesh coordinates, plus the photo texel under each triangle):
   * { mesh, y: [min, max], xAbsMax, maxSat, darkBelowY, darkMaxLum, exclude: [{ yMin, xAbsMax, zMin }] }.
   * Skin-coloured triangles never count as fabric.
   */
  // A smooth cap edge around the head: y = a + b cos t + c cos 2t, t the angle
  // around the head's axis (0 = facing front, +z)
  capLineY({ center = [0, 0], a, b = 0, c = 0 }, x, z) {
    const t = Math.atan2(x - center[0], z - center[1]);
    return a + b * Math.cos(t) + c * Math.cos(2 * t);
  }

  // Discard fragments below the cap line (mesh-local position), drawn over the
  // skin copy of the border triangles.
  clipBelowCapLine(material, { center = [0, 0], a, b = 0, c = 0 }) {
    const previous = material.onBeforeCompile;
    material.polygonOffset = true;
    material.polygonOffsetFactor = -1;
    material.polygonOffsetUnits = -1;
    material.onBeforeCompile = (shader, renderer) => {
      previous?.call(material, shader, renderer);
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\nvarying vec3 vSobralLocal;')
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvSobralLocal = position;');
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', '#include <common>\nvarying vec3 vSobralLocal;')
        .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
  {
    float sbT = atan( vSobralLocal.x - (${center[0].toFixed(5)}), vSobralLocal.z - (${center[1].toFixed(5)}) );
    float sbY = ${a.toFixed(5)} + ${b.toFixed(5)} * cos( sbT ) + ${c.toFixed(5)} * cos( 2.0 * sbT );
    if ( vSobralLocal.y < sbY ) discard;
  }`);
    };
    const key = material.customProgramCacheKey?.bind(material);
    material.customProgramCacheKey = () => `${key ? key() : ''}|sobral-capline-${a}-${b}-${c}`;
    material.needsUpdate = true;
  }

  // Returns (a, b, c) => whether `other` lies along the triangle's normal
  // (within `dist`, world units) rather than only off to its side.
  coverTest(mesh, other, dist, lateral) {
    const opos = other?.geometry?.attributes.position;
    const pos = mesh.geometry.attributes.position;
    if (!opos) return null;
    mesh.updateWorldMatrix(true, false);
    other.updateWorldMatrix(true, false);
    const grid = new Map(), key = (x, y, z) => `${x},${y},${z}`, v = new THREE.Vector3();
    const pts = new Float32Array(opos.count * 3);
    for (let i = 0; i < opos.count; i++) {
      v.fromBufferAttribute(opos, i).applyMatrix4(other.matrixWorld);
      pts.set([v.x, v.y, v.z], i * 3);
      const k = key(Math.floor(v.x / dist), Math.floor(v.y / dist), Math.floor(v.z / dist));
      (grid.get(k) || grid.set(k, []).get(k)).push(i);
    }
    const A = new THREE.Vector3(), B = new THREE.Vector3(), C = new THREE.Vector3(), n = new THREE.Vector3(), d = new THREE.Vector3();
    return (a, b, c) => {
      A.fromBufferAttribute(pos, a).applyMatrix4(mesh.matrixWorld);
      B.fromBufferAttribute(pos, b).applyMatrix4(mesh.matrixWorld);
      C.fromBufferAttribute(pos, c).applyMatrix4(mesh.matrixWorld);
      n.subVectors(C, B).cross(d.subVectors(A, B)).normalize();
      const m = A.add(B).add(C).multiplyScalar(1 / 3);
      const gx = Math.floor(m.x / dist), gy = Math.floor(m.y / dist), gz = Math.floor(m.z / dist);
      for (let x = gx - 1; x <= gx + 1; x++) for (let y = gy - 1; y <= gy + 1; y++) for (let z = gz - 1; z <= gz + 1; z++) {
        for (const i of grid.get(key(x, y, z)) || []) {
          d.set(pts[i * 3] - m.x, pts[i * 3 + 1] - m.y, pts[i * 3 + 2] - m.z);
          const along = Math.abs(d.dot(n));
          if (along <= dist && Math.sqrt(Math.max(0, d.lengthSq() - along * along)) <= lateral) return true;
        }
      }
      return false;
    };
  }

  splitTorsoParts(meshes, parts) {
    for (const part of parts) {
      const source = meshes.find(m => m.name === part.mesh);
      if (!source || Array.isArray(source.material)) continue;
      const role = part.role || 'torso';
      const torsoMaterial = source.material.clone();
      torsoMaterial.name = role;
      // tinted over the photo's own folds (prepareShadeTexture)
      torsoMaterial.userData = { ...torsoMaterial.userData, sobralRole: role, sobralShadeTint: true, sobralGreyOnly: part.greyOnly };

      const geo = source.geometry;
      const pos = geo.attributes.position;
      const uv = geo.attributes.uv;
      const index = geo.index;
      // Whole-mesh parts (no y range) only need the map for an optional height limit
      const sample = part.y ? this.sampleMapImage(source.material.map) : null;
      if (!pos || !index || (part.y && (!uv || !sample))) {
        if (!part.y) source.material = torsoMaterial;
        continue;
      }

      const count = index.count / 3;
      const label = new Uint8Array(count);
      const border = new Set();
      // nearMesh: keep only triangles that another mesh (the cap) covers or
      // crosses, i.e. it lies right along their normal; open skin next to its
      // edge only has it off to the side
      const covered = part.nearMesh ? this.coverTest(source, meshes.find(m => m.name === part.nearMesh), part.nearDist ?? 0.006, part.nearLateral ?? 0.0025) : null;
      // nyMax: only triangles facing down at least this much (a brim's underside)
      const faceNormalY = (a, b, c) => {
        const ux = pos.getX(b) - pos.getX(a), uy = pos.getY(b) - pos.getY(a), uz = pos.getZ(b) - pos.getZ(a);
        const wx = pos.getX(c) - pos.getX(a), wy = pos.getY(c) - pos.getY(a), wz = pos.getZ(c) - pos.getZ(a);
        const nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx;
        return ny / (Math.hypot(nx, ny, nz) || 1);
      };
      for (let t = 0; t < count; t++) {
        const a = index.getX(3 * t), b = index.getX(3 * t + 1), c = index.getX(3 * t + 2);
        const x = (pos.getX(a) + pos.getX(b) + pos.getX(c)) / 3;
        const y = (pos.getY(a) + pos.getY(b) + pos.getY(c)) / 3;
        const z = (pos.getZ(a) + pos.getZ(b) + pos.getZ(c)) / 3;
        let fabric = part.nyMax !== undefined && faceNormalY(a, b, c) > part.nyMax ? false : part.y
          ? y >= part.y[0] && y <= part.y[1] && (!part.xAbsMax || Math.abs(x) <= part.xAbsMax) && (!part.xAbsMin || Math.abs(x) >= part.xAbsMin) && (part.zMax === undefined || z <= part.zMax) && (part.zMin === undefined || z >= part.zMin)
            && (part.maxRadius === undefined || Math.hypot(x - part.aboveCapLine.center[0], z - part.aboveCapLine.center[1]) <= part.maxRadius)
          : part.yMax === undefined || y <= part.yMax;
        // aboveCapLine: triangles reaching above the line go to the part; those
        // crossing it stay in the rest too, and the part's shader cuts them
        // exactly at the line (a smooth edge instead of whole-triangle steps)
        if (fabric && part.aboveCapLine) {
          const over = [a, b, c].map(i => pos.getY(i) - this.capLineY(part.aboveCapLine, pos.getX(i), pos.getZ(i)));
          fabric = Math.max(...over) > 0;
          if (fabric && Math.min(...over) < 0) border.add(t);
        }
        if (fabric && covered) {
          label[t] = covered(a, b, c) ? 1 : 0;
          continue;
        }
        if (fabric && part.y) {
          const [r, g, bl] = sample((uv.getX(a) + uv.getX(b) + uv.getX(c)) / 3, (uv.getY(a) + uv.getY(b) + uv.getY(c)) / 3);
          const lum = (0.2126 * r + 0.7152 * g + 0.0722 * bl) / 255;
          const sat = (Math.max(r, g, bl) - Math.min(r, g, bl)) / 255;
          const skin = part.skinCheck !== false && r > g + 12 && r > bl + 20 && lum > 0.2;
          // boxes near the face keep only clearly fabric-bright texels (beard/hair are darker)
          const box = (part.exclude || []).find(e => y >= e.yMin && Math.abs(x) <= e.xAbsMax && z >= e.zMin);
          fabric = !skin && (part.minLum === undefined || lum >= part.minLum)
            && (!box || (box.keepLumAbove !== undefined && lum > box.keepLumAbove))
            && (part.maxSat === undefined || sat <= part.maxSat
              || (part.darkBelowY !== undefined && y < part.darkBelowY && lum <= part.darkMaxLum));
        }
        label[t] = fabric ? 1 : 0;
      }
      this.flipSmallIslands(pos, index, label, part.island ?? 60);

      const torso = [];
      const rest = [];
      for (let t = 0; t < count; t++) {
        (label[t] ? torso : rest).push(index.getX(3 * t), index.getX(3 * t + 1), index.getX(3 * t + 2));
        if (label[t] && border.has(t)) rest.push(index.getX(3 * t), index.getX(3 * t + 1), index.getX(3 * t + 2));
      }
      if (!torso.length) continue;
      if (!rest.length) {
        source.material = torsoMaterial;
        continue;
      }

      const torsoGeo = geo.clone();
      torsoGeo.setIndex(torso);
      torsoGeo.computeBoundingBox();
      torsoGeo.computeBoundingSphere();
      geo.setIndex(rest);
      geo.computeBoundingBox();
      geo.computeBoundingSphere();

      // applied after the product's materials are cloned (clone drops shader hooks)
      if (part.aboveCapLine) torsoMaterial.userData.sobralCapLine = part.aboveCapLine;
      const torsoMesh = new THREE.Mesh(torsoGeo, torsoMaterial);
      torsoMesh.name = `${source.name}_${role}`;
      torsoMesh.position.copy(source.position);
      torsoMesh.quaternion.copy(source.quaternion);
      torsoMesh.scale.copy(source.scale);
      (source.parent || source).add(torsoMesh);
      meshes.push(torsoMesh);
    }
  }

  // Drop triangles whose centre lies in a box (mesh space, mirrored in x on
  // request) and that face up/down more than `minNy`, or (`maxEdge`) whose
  // longest edge is longer: fused scan webbing, bogus caps across the figure.
  dropTrianglesInBoxes(meshes, list) {
    for (const { mesh: name, min = [-9, -9, -9], max = [9, 9, 9], mirrorX = false, minNy = 0, maxEdge, onMesh, onDist = 0.004, onLateral = 0.003, maxAbsNy, belowCapLine, maxRadius, minRadius, nearBoundary } of list) {
      const mesh = meshes.find(m => m.name === name);
      const geo = mesh?.geometry;
      const pos = geo?.attributes.position, index = geo?.index;
      if (!pos || !index) continue;
      // onMesh: only triangles lying on that mesh's surface (a cap edge resting
      // on the forehead, not the brim that stands off it)
      const onSurface = onMesh ? this.coverTest(mesh, meshes.find(m => m.name === onMesh), onDist, onLateral) : null;
      // nearBoundary: only triangles within that distance of an open edge (torn
      // scan flaps and the frayed rims of holes; intact surface stays)
      let nearEdge = null;
      if (nearBoundary) {
        const keyOf = new Map(), weld = new Int32Array(pos.count);
        for (let i = 0; i < pos.count; i++) {
          const k = `${Math.round(pos.getX(i) / 1e-5)},${Math.round(pos.getY(i) / 1e-5)},${Math.round(pos.getZ(i) / 1e-5)}`;
          if (!keyOf.has(k)) keyOf.set(k, i);
          weld[i] = keyOf.get(k);
        }
        const count = new Map();
        for (let t = 0; t < index.count; t += 3) for (let e = 0; e < 3; e++) {
          const a = weld[index.getX(t + e)], b = weld[index.getX(t + (e + 1) % 3)];
          const k = a < b ? `${a}_${b}` : `${b}_${a}`;
          count.set(k, (count.get(k) || 0) + 1);
        }
        const grid = new Map(), cell = nearBoundary;
        for (const [k, n] of count) {
          if (n !== 1) continue;
          for (const i of k.split('_').map(Number)) {
            const g = `${Math.floor(pos.getX(i) / cell)},${Math.floor(pos.getY(i) / cell)},${Math.floor(pos.getZ(i) / cell)}`;
            (grid.get(g) || grid.set(g, []).get(g)).push(i);
          }
        }
        nearEdge = (c) => {
          const gx = Math.floor(c[0] / cell), gy = Math.floor(c[1] / cell), gz = Math.floor(c[2] / cell);
          for (let x = gx - 1; x <= gx + 1; x++) for (let y = gy - 1; y <= gy + 1; y++) for (let z = gz - 1; z <= gz + 1; z++) {
            for (const i of grid.get(`${x},${y},${z}`) || []) {
              if (Math.hypot(pos.getX(i) - c[0], pos.getY(i) - c[1], pos.getZ(i) - c[2]) < nearBoundary) return true;
            }
          }
          return false;
        };
      }
      const kept = [];
      for (let t = 0; t < index.count; t += 3) {
        const ids = [index.getX(t), index.getX(t + 1), index.getX(t + 2)];
        const V = ids.map(i => [pos.getX(i), pos.getY(i), pos.getZ(i)]);
        const c = [0, 1, 2].map(a => (V[0][a] + V[1][a] + V[2][a]) / 3);
        const x = mirrorX ? Math.abs(c[0]) : c[0];
        let drop = x >= min[0] && x <= max[0] && c[1] >= min[1] && c[1] <= max[1] && c[2] >= min[2] && c[2] <= max[2];
        if (maxEdge !== undefined) {
          const e = (a, b) => Math.hypot(V[a][0] - V[b][0], V[a][1] - V[b][1], V[a][2] - V[b][2]);
          drop = drop && Math.max(e(0, 1), e(1, 2), e(2, 0)) > maxEdge;
        } else if (drop && minNy) {
          const u = [0, 1, 2].map(a => V[1][a] - V[0][a]), w = [0, 1, 2].map(a => V[2][a] - V[0][a]);
          const n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
          drop = Math.abs(n[1]) / (Math.hypot(...n) || 1) >= minNy;
        }
        if (drop && belowCapLine) drop = c[1] < this.capLineY(belowCapLine, c[0], c[2]);
        if (drop && maxRadius !== undefined) {
          const center = belowCapLine?.center || [0, 0];
          drop = Math.hypot(c[0] - center[0], c[2] - center[1]) <= maxRadius;
        }
        // minRadius: only what stands out from the head (a cap edge hanging over an ear)
        if (drop && minRadius !== undefined) drop = Math.hypot(c[0], c[2]) >= minRadius;
        if (drop && maxAbsNy !== undefined) {
          const u = [0, 1, 2].map(a => V[1][a] - V[0][a]), w = [0, 1, 2].map(a => V[2][a] - V[0][a]);
          const n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
          drop = Math.abs(n[1]) / (Math.hypot(...n) || 1) <= maxAbsNy;
        }
        if (drop && onSurface) drop = onSurface(...ids);
        if (drop && nearEdge) drop = nearEdge(c);
        if (!drop) kept.push(...ids);
      }
      geo.setIndex(kept);
      geo.computeBoundingSphere();
    }
  }

  // Palms whose photo is unusable (scanned through clear gloves: crumpled
  // plastic) become plain skin: triangles of a hand (|x| >= minAbsX) facing the
  // body (normal x against the hand's side) move to a matte sibling mesh in
  // the median colour of the rest of the hand.
  plainPalms(meshes, list) {
    for (const { mesh: name, minAbsX = 0.2, facing = 0.25 } of list) {
      const mesh = meshes.find(m => m.name === name);
      const geo = mesh?.geometry, pos = geo?.attributes.position, uv = geo?.attributes.uv, index = geo?.index;
      if (!pos || !uv || !index || !mesh.parent) continue;
      const sample = this.sampleMapImage(mesh.material.map);
      const keep = [], palm = [], cols = [];
      for (let t = 0; t < index.count; t += 3) {
        const ids = [index.getX(t), index.getX(t + 1), index.getX(t + 2)];
        const V = ids.map(i => [pos.getX(i), pos.getY(i), pos.getZ(i)]);
        const cx = (V[0][0] + V[1][0] + V[2][0]) / 3;
        if (Math.abs(cx) < minAbsX) { keep.push(...ids); continue; }
        const u = [0, 1, 2].map(a => V[1][a] - V[0][a]), w = [0, 1, 2].map(a => V[2][a] - V[0][a]);
        const n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
        const inward = -Math.sign(cx) * n[0] / (Math.hypot(...n) || 1);
        if (inward > facing) palm.push(...ids);
        else {
          keep.push(...ids);
          if (sample && t % 21 === 0) cols.push(sample(ids.reduce((s2, i) => s2 + uv.getX(i), 0) / 3, ids.reduce((s2, i) => s2 + uv.getY(i), 0) / 3));
        }
      }
      if (!palm.length) continue;
      geo.setIndex(keep);
      const palmGeo = geo.clone();
      palmGeo.setIndex(palm);
      // the palms are crude fans: one averaged normal per hand shades them evenly
      const sum = { '-1': [0, 0, 0], '1': [0, 0, 0] };
      for (let k = 0; k < palm.length; k += 3) {
        const V = [0, 1, 2].map(j => [pos.getX(palm[k + j]), pos.getY(palm[k + j]), pos.getZ(palm[k + j])]);
        const u = [0, 1, 2].map(a => V[1][a] - V[0][a]), w = [0, 1, 2].map(a => V[2][a] - V[0][a]);
        const n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
        const side = String(Math.sign(V[0][0]) || 1);
        for (let a = 0; a < 3; a++) sum[side][a] += n[a];
      }
      const normals = new Float32Array(pos.count * 3);
      for (const i of palm) {
        const n = sum[String(Math.sign(pos.getX(i)) || 1)], l = Math.hypot(...n) || 1;
        normals.set([n[0] / l, n[1] / l, n[2] / l], 3 * i);
      }
      palmGeo.setAttribute('normal', new THREE.BufferAttribute(normals, 3));
      const material = mesh.material.clone();
      for (const key of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap', 'bumpMap']) material[key] = null;
      material.metalness = 0;
      material.roughness = 0.8;
      if (cols.length) {
        const med = [0, 1, 2].map(c => cols.map(x => x[c]).sort((a, b) => a - b)[Math.floor(cols.length / 2)] / 255);
        material.color.setRGB(med[0], med[1], med[2], THREE.SRGBColorSpace);
      }
      material.name = `${mesh.material.name}_palm`;
      material.userData = { ...material.userData, sobralRole: 'neutral' };
      const palmMesh = new THREE.Mesh(palmGeo, material);
      palmMesh.name = `${mesh.name}_palm`;
      palmMesh.position.copy(mesh.position);
      palmMesh.quaternion.copy(mesh.quaternion);
      palmMesh.scale.copy(mesh.scale);
      mesh.parent.add(palmMesh);
      meshes.push(palmMesh);
    }
  }

  // Press a scanned pit (reads as a hole) flat: vertices within `radius` of
  // `center` move onto the plane of the surrounding ring of surface.
  // cover: a disc of that radius (same material, the centre's UV) on the plane
  // hides a tunnel that flattening cannot close (a drawcord eyelet).
  flattenMeshDents(meshes, list) {
    for (const { mesh: name, center, radius, ring = radius * 1.7, inwardOnly = false, cover = 0, coverAt = center } of list) {
      const mesh = meshes.find(m => m.name === name);
      const geo = mesh?.geometry;
      const pos = geo?.attributes.position, normal = geo?.attributes.normal;
      if (!pos || !normal) continue;
      const dist = i => Math.hypot(pos.getX(i) - center[0], pos.getY(i) - center[1], pos.getZ(i) - center[2]);
      const c = [0, 0, 0], n = [0, 0, 0];
      let k = 0;
      for (let i = 0; i < pos.count; i++) {
        const d = dist(i);
        if (d < radius || d > ring) continue;
        for (let a = 0; a < 3; a++) { c[a] += pos.getComponent(i, a); n[a] += normal.getComponent(i, a); }
        k++;
      }
      if (!k) continue;
      const nl = Math.hypot(...n) || 1;
      for (let a = 0; a < 3; a++) { c[a] /= k; n[a] /= nl; }
      for (let i = 0; i < pos.count; i++) {
        if (dist(i) >= radius) continue;
        const off = (pos.getX(i) - c[0]) * n[0] + (pos.getY(i) - c[1]) * n[1] + (pos.getZ(i) - c[2]) * n[2];
        // inwardOnly: lift the pit's floor and walls, leave the hood rim above the plane alone
        if (inwardOnly && off > -0.0015) continue;
        pos.setXYZ(i, pos.getX(i) - off * n[0], pos.getY(i) - off * n[1], pos.getZ(i) - off * n[2]);
        // keep each layer's facing (outer shell / lining)
        const side = Math.sign(normal.getX(i) * n[0] + normal.getY(i) * n[1] + normal.getZ(i) * n[2]) || 1;
        normal.setXYZ(i, side * n[0], side * n[1], side * n[2]);
      }
      pos.needsUpdate = true;
      normal.needsUpdate = true;
      geo.computeBoundingSphere();
      if (cover > 0 && mesh.parent) {
        // the disc faces outwards: mean normal of the outer surface around
        // `coverAt` (normals pointing away from the body axis; the ring mean
        // mixes in the lining and the rim and tilts the disc)
        const nv = new THREE.Vector3(), radial = new THREE.Vector3(coverAt[0], 0, coverAt[2]).normalize();
        for (let i = 0; i < pos.count; i++) {
          if (Math.hypot(pos.getX(i) - coverAt[0], pos.getY(i) - coverAt[1], pos.getZ(i) - coverAt[2]) > cover * 1.6) continue;
          const nn = new THREE.Vector3(normal.getX(i), normal.getY(i), normal.getZ(i));
          if (nn.dot(radial) > 0.2) nv.add(nn);
        }
        if (nv.lengthSq() < 1e-8) nv.copy(radial);
        nv.normalize();
        const o = new THREE.Vector3(...coverAt).addScaledVector(nv, 0.001);
        const u = new THREE.Vector3().crossVectors(nv, Math.abs(nv.y) < 0.9 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(1, 0, 0)).normalize();
        const w = new THREE.Vector3().crossVectors(nv, u);
        let near = 0, best = Infinity;
        // colour from the fabric around the pit (the eyelet itself is often a dark zone)
        for (let i = 0; i < pos.count; i++) {
          const d = Math.hypot(pos.getX(i) - coverAt[0], pos.getY(i) - coverAt[1], pos.getZ(i) - coverAt[2]);
          // an outer-surface vertex (the lining's UVs map to a dark shade)
          const facing = normal.getX(i) * nv.x + normal.getY(i) * nv.y + normal.getZ(i) * nv.z;
          if (d > cover * 1.3 && facing > 0.6 && d < best) { best = d; near = i; }
        }
        const uvAttr = geo.attributes.uv, uv1Attr = geo.attributes.uv1;
        const P = [], N = [], U = [], U1 = [], seg = 24;
        for (let s = 0; s < seg; s++) {
          for (const q of [o, null, null]) {
            const k = q ? null : P.length / 3 % 3 === 1 ? s : s + 1;
            const pt = q || o.clone().addScaledVector(u, Math.cos(2 * Math.PI * k / seg) * cover).addScaledVector(w, Math.sin(2 * Math.PI * k / seg) * cover);
            P.push(pt.x, pt.y, pt.z);
            N.push(nv.x, nv.y, nv.z);
            // a small UV spread: identical UVs give the normal map no tangent frame (renders black)
            const du = q ? 0 : Math.cos(2 * Math.PI * k / seg) * 0.002, dv = q ? 0 : Math.sin(2 * Math.PI * k / seg) * 0.002;
            if (uvAttr) U.push(uvAttr.getX(near) + du, uvAttr.getY(near) + dv);
            if (uv1Attr) U1.push(uv1Attr.getX(near) + du, uv1Attr.getY(near) + dv);
          }
        }
        const disc = new THREE.BufferGeometry();
        disc.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
        disc.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3));
        if (U.length) disc.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2));
        if (U1.length) disc.setAttribute('uv1', new THREE.Float32BufferAttribute(U1, 2));
        // the same material object: the jacket colour and its zones follow
        const discMesh = new THREE.Mesh(disc, mesh.material);
        discMesh.name = `${mesh.name}_cover`;
        discMesh.position.copy(mesh.position);
        discMesh.quaternion.copy(mesh.quaternion);
        discMesh.scale.copy(mesh.scale);
        discMesh.userData.sobralNoDecal = true;
        discMesh.raycast = () => {};
        mesh.parent.add(discMesh);
        meshes.push(discMesh);
      }
    }
  }

  // Close open scan holes (the backs of hands are often missing): every
  // boundary loop gets a fan to its centre, in a sibling mesh whose vertex
  // colours are the photo texels at the loop, so the patch reads as skin.
  fillMeshHoles(meshes, list) {
    for (const { mesh: name, minEdges = 3, maxEdges = 120, minAbsX = 0, minY = -Infinity, textured = false, center, radius = 0.01 } of list) {
      const mesh = meshes.find(m => m.name === name);
      const geo = mesh?.geometry, pos = geo?.attributes.position, uv = geo?.attributes.uv, index = geo?.index;
      if (!pos || !index || !mesh.parent) continue;
      const sample = uv && mesh.material.map ? this.sampleMapImage(mesh.material.map) : null;
      const keyOf = new Map(), weld = new Int32Array(pos.count);
      for (let i = 0; i < pos.count; i++) {
        const k = `${Math.round(pos.getX(i) / 1e-4)},${Math.round(pos.getY(i) / 1e-4)},${Math.round(pos.getZ(i) / 1e-4)}`;
        if (!keyOf.has(k)) keyOf.set(k, i);
        weld[i] = keyOf.get(k);
      }
      const count = new Map();
      const directed = [];
      for (let t = 0; t < index.count; t += 3) for (let e = 0; e < 3; e++) {
        const a = weld[index.getX(t + e)], b = weld[index.getX(t + (e + 1) % 3)];
        const k = a < b ? `${a}_${b}` : `${b}_${a}`;
        count.set(k, (count.get(k) || 0) + 1);
        directed.push([a, b, k]);
      }
      const edges = directed.filter(([, , k]) => count.get(k) === 1);
      // loops = connected boundary vertices
      const parent = new Map();
      const find = (x) => { while (parent.get(x) !== x) { parent.set(x, parent.get(parent.get(x))); x = parent.get(x); } return x; };
      for (const [a, b] of edges) {
        if (!parent.has(a)) parent.set(a, a);
        if (!parent.has(b)) parent.set(b, b);
        parent.set(find(a), find(b));
      }
      const loops = new Map();
      for (const [a, b] of edges) {
        const r = find(a);
        if (!loops.has(r)) loops.set(r, { edges: [], verts: new Set() });
        loops.get(r).edges.push([a, b]);
        loops.get(r).verts.add(a).add(b);
      }
      // one skin colour for every patch: the median of the photo over the
      // hand triangles (texels at a hole's rim are often atlas gutter)
      const skin = mesh.material.map ? new THREE.Color(0.75, 0.6, 0.52) : mesh.material.color.clone();
      if (sample) {
        const cols = [];
        for (let t = 0; t < index.count; t += 3 * 7) {
          const ids = [index.getX(t), index.getX(t + 1), index.getX(t + 2)];
          if (Math.abs(ids.reduce((sum, i) => sum + pos.getX(i), 0) / 3) < minAbsX) continue;
          cols.push(sample(ids.reduce((sum, i) => sum + uv.getX(i), 0) / 3, ids.reduce((sum, i) => sum + uv.getY(i), 0) / 3));
        }
        if (cols.length) {
          const med = [0, 1, 2].map(c => cols.map(x => x[c]).sort((a, b) => a - b)[Math.floor(cols.length / 2)] / 255);
          skin.setRGB(med[0], med[1], med[2], THREE.SRGBColorSpace);
        }
      }
      // big, warped openings get no fan (it would cut through the hand): the
      // inside of the shell shows plain skin instead
      const shellMaterial = mesh.material;
      const inner = skin.clone();
      if (!textured) shellMaterial.onBeforeCompile = (shader) => {
        shader.uniforms.sobralInner = { value: inner };
        shader.fragmentShader = shader.fragmentShader
          .replace('#include <common>', '#include <common>\nuniform vec3 sobralInner;')
          .replace('#include <map_fragment>', '#include <map_fragment>\n  if ( ! gl_FrontFacing ) diffuseColor.rgb = sobralInner;');
      };
      if (!textured) {
        shellMaterial.customProgramCacheKey = () => 'sobral-inner-skin-v1';
        shellMaterial.needsUpdate = true;
      }
      const normal = geo.attributes.normal, uv1 = geo.attributes.uv1;
      const P = [], N = [], U = [], U1 = [];
      for (const loop of loops.values()) {
        if (loop.edges.length < minEdges || loop.edges.length > maxEdges) continue;
        const verts = [...loop.verts];
        const centre = [0, 1, 2].map(a => verts.reduce((sum, i) => sum + pos.getComponent(i, a), 0) / verts.length);
        if (Math.abs(centre[0]) < minAbsX || centre[1] < minY) continue;
        // center/radius: only the hole(s) whose centre lies there
        if (center && Math.hypot(centre[0] - center[0], centre[1] - center[1], centre[2] - center[2]) > radius) continue;
        // textured patch colour: the rim vertex with the median brightness, so a
        // rim touching the logo or the other colour zone does not decide it
        let anchor = verts[0];
        if (textured && sample && uv) {
          const lum = i => { const c = sample(uv.getX(i), uv.getY(i)); return c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11; };
          const ranked = verts.map(i => [lum(i), i]).sort((x, y) => x[0] - y[0]);
          anchor = ranked[Math.floor(ranked.length / 2)][1];
        }
        // one normal per hole (the rim's mean): an even, matte surface
        const nc = [0, 1, 2].map(a => normal ? verts.reduce((sum, i) => sum + normal.getComponent(i, a), 0) : 0);
        const nl = Math.hypot(...nc) || 1;
        for (const [a, b] of loop.edges) {
          for (const i of [b, a]) {
            P.push(pos.getX(i), pos.getY(i), pos.getZ(i));
            if (normal) N.push(nc[0] / nl, nc[1] / nl, nc[2] / nl);
          }
          P.push(...centre);
          N.push(nc[0] / nl, nc[1] / nl, nc[2] / nl);
          // textured patches keep the rim's own UVs (the centre borrows one rim vertex's)
          // one rim texel for the whole patch: stretched UVs across the hole streak
          if (textured && uv) for (let k = 0; k < 3; k++) U.push(uv.getX(anchor), uv.getY(anchor));
          if (textured && uv1) for (let k = 0; k < 3; k++) U1.push(uv1.getX(anchor), uv1.getY(anchor));
        }
      }
      if (!P.length) continue;
      const patchGeo = new THREE.BufferGeometry();
      patchGeo.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
      if (N.length === P.length) patchGeo.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3));
      else patchGeo.computeVertexNormals();
      if (U.length) patchGeo.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2));
      if (U1.length) patchGeo.setAttribute('uv1', new THREE.Float32BufferAttribute(U1, 2));
      const material = mesh.material.clone();
      if (!textured) {
        for (const key of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap', 'bumpMap']) material[key] = null;
        material.metalness = 0;
        material.roughness = 0.75;
        material.color.copy(skin);
      }
      // where a fan crosses the real surface (non-planar holes), the skin wins
      material.polygonOffset = true;
      material.polygonOffsetFactor = 4;
      material.polygonOffsetUnits = 4;
      material.side = THREE.DoubleSide;
      material.name = textured ? mesh.material.name : `${mesh.material.name}_patch`;
      if (!textured) material.userData = { ...material.userData, sobralRole: 'neutral' };
      const patch = new THREE.Mesh(patchGeo, material);
      patch.name = `${mesh.name}_patch`;
      patch.position.copy(mesh.position);
      patch.quaternion.copy(mesh.quaternion);
      patch.scale.copy(mesh.scale);
      // prints must not land on a flat hole patch (they stretched across it):
      // clicks pass through to the jacket, and decal projection skips it
      patch.userData.sobralNoDecal = true;
      patch.raycast = () => {};
      mesh.parent.add(patch);
      meshes.push(patch);
    }
  }

  // Delete small loose scan fragments (welded components under `maxSize`
  // triangles) near `center`: debris of an object scanned with the body.
  dropLooseFragments(meshes, list) {
    for (const { mesh: name, center, radius, maxSize = 40 } of list) {
      const geo = meshes.find(m => m.name === name)?.geometry;
      const pos = geo?.attributes.position, index = geo?.index;
      if (!pos || !index) continue;
      const { root, size } = this.weldedComponents(pos, index);
      const kept = [];
      for (let t = 0; t < index.count / 3; t++) {
        const ids = [0, 1, 2].map(k => index.getX(3 * t + k));
        const c = [0, 1, 2].map(a => ids.reduce((sum, i) => sum + pos.getComponent(i, a), 0) / 3);
        const near = Math.hypot(c[0] - center[0], c[1] - center[1], c[2] - center[2]) <= radius;
        if (!near || size[root[t]] >= maxSize) kept.push(...ids);
      }
      geo.setIndex(kept);
      geo.computeBoundingSphere();
    }
  }

  // Paint out a scanned foreign object baked into a photo texture (a strap on
  // the jaw). Scan atlases are fragmented, so neighbours in the texture mean
  // nothing: each triangle near `center` whose texels are redder than
  // `redRatio` ((r - g) / r) takes the mean colour of the non-red triangles
  // around it on the surface.
  repairTextureSpots(meshes, list) {
    for (const { mesh: name, center, radius, redRatio = 0.42, redShare = 0.3, blend = 0.008, pale, darkMaxLum, greenBleed } of list) {
      const mesh = meshes.find(m => m.name === name);
      const geo = mesh?.geometry, map = mesh?.material?.map, image = map?.image;
      const pos = geo?.attributes.position, uv = geo?.attributes.uv, index = geo?.index;
      if (!pos || !uv || !index || !image?.width) continue;
      const W = image.width, H = image.height;
      const canvas = document.createElement('canvas');
      canvas.width = W;
      canvas.height = H;
      const context = canvas.getContext('2d', { willReadFrequently: true });
      context.drawImage(image, 0, 0);
      const toPx = (i) => {
        let u = uv.getX(i), v = uv.getY(i);
        u -= Math.floor(u);
        v -= Math.floor(v);
        return [u * W, (map.flipY ? 1 - v : v) * H];
      };
      // the texels of a triangle: those inside it, plus its corners and centre
      // (scan triangles are often smaller than a texel)
      const texels = (ids) => {
        const [a, b, d] = ids.map(toPx);
        const out = new Set();
        for (const [px, py] of [a, b, d, [(a[0] + b[0] + d[0]) / 3, (a[1] + b[1] + d[1]) / 3]]) {
          const x = Math.floor(px), y = Math.floor(py);
          if (x >= 0 && y >= 0 && x < W && y < H) out.add(y * W + x);
        }
        const area = (b[0] - a[0]) * (d[1] - a[1]) - (d[0] - a[0]) * (b[1] - a[1]);
        if (!area) return [...out];
        const bx0 = Math.max(0, Math.floor(Math.min(a[0], b[0], d[0]))), bx1 = Math.min(W - 1, Math.ceil(Math.max(a[0], b[0], d[0])));
        const by0 = Math.max(0, Math.floor(Math.min(a[1], b[1], d[1]))), by1 = Math.min(H - 1, Math.ceil(Math.max(a[1], b[1], d[1])));
        if ((bx1 - bx0) * (by1 - by0) > 4096) return [...out];
        for (let y = by0; y <= by1; y++) for (let x = bx0; x <= bx1; x++) {
          const px = x + 0.5, py = y + 0.5;
          const w1 = ((px - a[0]) * (d[1] - a[1]) - (d[0] - a[0]) * (py - a[1])) / area;
          const w2 = ((b[0] - a[0]) * (py - a[1]) - (px - a[0]) * (b[1] - a[1])) / area;
          if (w1 >= -0.1 && w2 >= -0.1 && w1 + w2 <= 1.1) out.add(y * W + x);
        }
        return [...out];
      };
      const data = context.getImageData(0, 0, W, H).data;
      const tris = [];
      for (let t = 0; t < index.count / 3; t++) {
        const ids = [0, 1, 2].map(k => index.getX(3 * t + k));
        const c = [0, 1, 2].map(a => ids.reduce((sum, i) => sum + pos.getComponent(i, a), 0) / 3);
        if (Math.hypot(c[0] - center[0], c[1] - center[1], c[2] - center[2]) > radius + blend) continue;
        const px = texels(ids);
        // `pale`: washed-out, nearly white texels (a smeared scan palm) instead of red ones
        // `darkMaxLum`: unpainted dark/navy spots (e.g. inner hood folds)
        // `greenBleed`: yellow-green jacket spill baked onto skin (e.g. neck sides)
        const isRed = greenBleed
          ? i => { const r = data[4 * i], g = data[4 * i + 1], b = data[4 * i + 2];
            return g > r * 1.05 && g > b * 1.25; }
          : darkMaxLum !== undefined
            ? i => (0.2126 * data[4 * i] + 0.7152 * data[4 * i + 1] + 0.0722 * data[4 * i + 2]) / 255 <= darkMaxLum
            : pale
              ? i => { const r = data[4 * i], g = data[4 * i + 1], b = data[4 * i + 2];
                return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 >= pale.minLum && (Math.max(r, g, b) - Math.min(r, g, b)) / 255 <= pale.maxSat; }
              : i => data[4 * i] > 0 && (data[4 * i] - data[4 * i + 1]) / data[4 * i] > redRatio;
        const redPx = px.filter(isRed);
        const ownPx = px.filter(i => !isRed(i));
        // a triangle's own clean colour (its non-red texels) feeds its neighbours
        const col = [0, 1, 2].map(k => ownPx.reduce((sum, i) => sum + data[4 * i + k], 0) / Math.max(1, ownPx.length));
        const red = Math.hypot(c[0] - center[0], c[1] - center[1], c[2] - center[2]) <= radius
          && redPx.length > 0 && redPx.length >= redShare * px.length;
        tris.push({ c, px: red ? px : [], col, red, clean: ownPx.length > 0 });
      }
      const clean = tris.filter(t => !t.red && t.clean);
      const bad = tris.filter(t => t.red);
      if (!bad.length || !clean.length) continue;
      for (const t of bad) {
        let reach = blend, near = [];
        while (!near.length && reach <= radius * 2) {
          near = clean.filter(o => Math.hypot(o.c[0] - t.c[0], o.c[1] - t.c[1], o.c[2] - t.c[2]) <= reach);
          reach *= 1.5;
        }
        if (!near.length) continue;
        const col = [0, 1, 2].map(k => near.reduce((sum, o) => sum + o.col[k], 0) / near.length);
        t.fill = col;
      }
      const patch = context.createImageData(1, 1);
      for (const t of bad) {
        if (!t.fill) continue;
        for (const i of t.px) {
          patch.data.set([...t.fill.map(Math.round), 255]);
          context.putImageData(patch, i % W, Math.floor(i / W));
        }
      }
      const texture = map.clone();
      texture.name = map.name;
      texture.source = new THREE.Source(canvas);
      texture.needsUpdate = true;
      mesh.material.map = texture;
      mesh.material.needsUpdate = true;
    }
  }

  // Drop triangles above a height in the mesh's own space: the ragged top of
  // a scanned boot shaft that is hidden in the trouser leg but pokes through it.
  trimTrianglesAbove(meshes, list) {
    for (const { mesh: name, y: limit } of list) {
      const geo = meshes.find(m => m.name === name)?.geometry;
      const pos = geo?.attributes.position, index = geo?.index;
      if (!pos || !index) continue;
      const kept = [];
      for (let i = 0; i < index.count; i += 3) {
        const a = index.getX(i), b = index.getX(i + 1), c = index.getX(i + 2);
        if ((pos.getY(a) + pos.getY(b) + pos.getY(c)) / 3 <= limit) kept.push(a, b, c);
      }
      geo.setIndex(kept);
      geo.computeBoundingBox();
      geo.computeBoundingSphere();
    }
  }

  // Scanned caps carry stray pieces of skin and hair (eye corners, ear tops,
  // temples) that would take the cap colour. Triangles whose photo colour is
  // far from the cap's own median colour move to a neutral copy that keeps the
  // photo; small islands follow their surroundings.
  detachForeignTriangles(meshes, list) {
    for (const { mesh: name, maxDistance = 0.32, warmDistance = 0.1, looseDistance = 0.1, island = 40, foreignIsland = 8, greyMinLum } of list) {
      const source = meshes.find(m => m.name === name);
      const geo = source?.geometry;
      const pos = geo?.attributes.position, uv = geo?.attributes.uv, index = geo?.index;
      const sample = source && !Array.isArray(source.material) ? this.sampleMapImage(source.material.map) : null;
      if (!pos || !uv || !index || !sample) continue;
      const count = index.count / 3;
      const colours = new Float32Array(count * 3);
      for (let t = 0; t < count; t++) {
        const ids = [index.getX(3 * t), index.getX(3 * t + 1), index.getX(3 * t + 2)];
        const points = [[0, 1, 2], [0], [1], [2]].map(set => sample(
          set.reduce((sum, k) => sum + uv.getX(ids[k]), 0) / set.length,
          set.reduce((sum, k) => sum + uv.getY(ids[k]), 0) / set.length));
        for (let c = 0; c < 3; c++) colours[3 * t + c] = points.reduce((sum, p) => sum + p[c], 0) / points.length / 255;
      }
      const median = [0, 1, 2].map(c => {
        const values = Array.from({ length: count }, (_, t) => colours[3 * t + c]).sort((a, b) => a - b);
        return values[Math.floor(values.length / 2)];
      });
      // a light, unsaturated grey (a grey cap's underside) is cap fabric, never skin or hair
      const isGrey = t => {
        if (greyMinLum === undefined) return false;
        const [r, g, b] = [0, 1, 2].map(c => colours[3 * t + c]);
        return Math.max(r, g, b) - Math.min(r, g, b) <= 0.08 && 0.2126 * r + 0.7152 * g + 0.0722 * b >= greyMinLum;
      };
      const label = new Uint8Array(count);
      for (let t = 0; t < count; t++) {
        const d = Math.hypot(colours[3 * t] - median[0], colours[3 * t + 1] - median[1], colours[3 * t + 2] - median[2]);
        // skin is warmer than a grey/black cap; a lit part of the cap is only lighter
        const warm = Math.abs((colours[3 * t] - colours[3 * t + 2]) - (median[0] - median[2]));
        label[t] = (d <= maxDistance && warm <= warmDistance) || isGrey(t) ? 1 : 0;
      }
      // A loose little piece (not the cap's main body) stays cap only when its
      // mean colour really is the cap's: skin, hair and brows go as a whole.
      const { root, size } = this.weldedComponents(pos, index);
      let main = 0;
      for (let t = 0; t < count; t++) if (size[root[t]] > size[root[main]]) main = t;
      const sums = new Float32Array(count * 3);
      for (let t = 0; t < count; t++) for (let c = 0; c < 3; c++) sums[3 * root[t] + c] += colours[3 * t + c];
      for (let t = 0; t < count; t++) {
        const r = root[t];
        if (r === root[main] || size[r] >= 400) continue;
        const d = Math.hypot(...[0, 1, 2].map(c => sums[3 * r + c] / size[r] - median[c]));
        label[t] = d <= looseDistance || isGrey(t) ? 1 : 0;
      }
      // cap specks inside skin go; only tiny skin specks inside the cap come back
      this.flipSmallIslands(pos, index, label, island, foreignIsland);
      const keep = [];
      const rest = [];
      for (let t = 0; t < count; t++) {
        (label[t] ? keep : rest).push(index.getX(3 * t), index.getX(3 * t + 1), index.getX(3 * t + 2));
      }
      if (!rest.length || !keep.length) continue;
      const restGeo = geo.clone();
      restGeo.setIndex(rest);
      restGeo.computeBoundingBox();
      restGeo.computeBoundingSphere();
      geo.setIndex(keep);
      geo.computeBoundingBox();
      geo.computeBoundingSphere();
      const material = source.material.clone();
      material.name = `${source.material.name}_photo`;
      material.userData = { ...material.userData, sobralRole: 'neutral' };
      const restMesh = new THREE.Mesh(restGeo, material);
      restMesh.name = `Worker_neutral_${source.name}_photo`;
      restMesh.position.copy(source.position);
      restMesh.quaternion.copy(source.quaternion);
      restMesh.scale.copy(source.scale);
      (source.parent || source).add(restMesh);
      meshes.push(restMesh);
    }
  }

  // Triangle components over welded vertices: root triangle and size per root.
  weldedComponents(pos, index) {
    const count = index.count / 3;
    const weld = new Map();
    const wid = new Int32Array(pos.count);
    for (let i = 0; i < pos.count; i++) {
      const key = `${Math.round(pos.getX(i) * 1e4)},${Math.round(pos.getY(i) * 1e4)},${Math.round(pos.getZ(i) * 1e4)}`;
      let id = weld.get(key);
      if (id === undefined) { id = weld.size; weld.set(key, id); }
      wid[i] = id;
    }
    const parent = new Int32Array(count).map((_, i) => i);
    const find = x => { while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; };
    const first = new Int32Array(weld.size).fill(-1);
    for (let t = 0; t < count; t++) {
      for (let k = 0; k < 3; k++) {
        const v = wid[index.getX(3 * t + k)];
        if (first[v] < 0) first[v] = t;
        else parent[find(t)] = find(first[v]);
      }
    }
    const root = new Int32Array(count);
    const size = new Int32Array(count);
    for (let t = 0; t < count; t++) { root[t] = find(t); size[root[t]]++; }
    return { root, size };
  }

  // Connected islands (triangles sharing welded vertices) of one label smaller
  // than `island` triangles that touch the other label take that label: no
  // untinted specks inside the top, no tinted specks on skin or hair.
  flipSmallIslands(pos, index, label, island, islandZero = island) {
    const count = label.length;
    if (!island || !count) return;
    const weld = new Map();
    const wid = new Int32Array(pos.count);
    for (let i = 0; i < pos.count; i++) {
      const key = `${Math.round(pos.getX(i) * 1e4)},${Math.round(pos.getY(i) * 1e4)},${Math.round(pos.getZ(i) * 1e4)}`;
      let id = weld.get(key);
      if (id === undefined) { id = weld.size; weld.set(key, id); }
      wid[i] = id;
    }
    const parent = new Int32Array(count).map((_, i) => i);
    const find = x => { while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; };
    const first = [new Int32Array(weld.size).fill(-1), new Int32Array(weld.size).fill(-1)];
    for (let t = 0; t < count; t++) {
      const own = first[label[t]];
      for (let k = 0; k < 3; k++) {
        const v = wid[index.getX(3 * t + k)];
        if (own[v] < 0) own[v] = t;
        else parent[find(t)] = find(own[v]);
      }
    }
    const size = new Int32Array(count);
    for (let t = 0; t < count; t++) size[find(t)]++;
    const touches = new Uint8Array(count);
    for (let v = 0; v < weld.size; v++) {
      if (first[0][v] >= 0 && first[1][v] >= 0) {
        touches[find(first[0][v])] = 1;
        touches[find(first[1][v])] = 1;
      }
    }
    for (let t = 0; t < count; t++) {
      const root = find(t);
      if (touches[root] && size[root] < (label[t] ? island : islandZero)) label[t] = 1 - label[t];
    }
  }

  // Tint the inner top while keeping the scan's folds: the map becomes the
  // photo luminance relative to the garment's median (stored sRGB-encoded, so
  // the shader gets the plain ratio), and the colour carries the gain back.
  prepareShadeTexture(material) {
    if (material._sobralShadeMap) return true;
    const source = material.map;
    const image = source?.image;
    if (!image?.width || !image?.height) return false;
    const mesh = this.productMeshes.find(m => m.material === material);
    const sample = this.sampleMapImage(source, 512);
    const geo = mesh?.geometry;
    if (!sample || !geo?.attributes.uv) return false;

    const uv = geo.attributes.uv;
    const index = geo.index;
    const triangles = index ? index.count / 3 : uv.count / 3;
    const step = Math.max(1, Math.floor(triangles / 4000));
    const lums = [];
    for (let t = 0; t < triangles; t += step) {
      const ids = [0, 1, 2].map(k => (index ? index.getX(3 * t + k) : 3 * t + k));
      const [r, g, b] = sample(ids.reduce((s, i) => s + uv.getX(i), 0) / 3, ids.reduce((s, i) => s + uv.getY(i), 0) / 3);
      lums.push((0.2126 * r + 0.7152 * g + 0.0722 * b) / 255);
    }
    lums.sort((a, b) => a - b);
    const ref = Math.max(0.03, lums[Math.floor(lums.length / 2)] || 0.5);

    const GAIN = 1.3;
    const maxSize = 2048;
    const scale = Math.min(1, maxSize / Math.max(image.width, image.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
    const encode = (c) => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);
    const lut = new Uint8ClampedArray(256);
    for (let i = 0; i < 256; i++) {
      const shade = Math.min(GAIN, Math.max(0.55, (i / 255) / ref));
      lut[i] = Math.round(encode(shade / GAIN) * 255);
    }
    const d = pixels.data;
    for (let i = 0; i < d.length; i += 4) {
      d[i] = d[i + 1] = d[i + 2] = lut[Math.round(0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2])];
    }
    context.putImageData(pixels, 0, 0);
    const texture = source.clone();
    texture.source = new THREE.Source(canvas);
    texture.needsUpdate = true;
    material._sobralShadeMap = texture;
    material.map = texture;
    material.userData.sobralShadeGain = GAIN;
    if (material.userData.sobralGreyOnly) this.applyGreyOnlyTint(material, source);
    material.needsUpdate = true;
    return true;
  }

  // A cap's grey underside baked into the forehead: its light, unsaturated
  // texels become skin (keeping the photo's light and shade), so no cap
  // colour reaches the face.
  applyGreyToSkin(material, hex) {
    if (!material?.map) return;
    const skin = new THREE.Color(hex);
    material.onBeforeCompile = (shader) => {
      shader.uniforms.sobralSkin = { value: skin };
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform vec3 sobralSkin;')
        .replace('#include <map_fragment>', `#include <map_fragment>
  vec3 sbP = pow( diffuseColor.rgb, vec3( 1.0 / 2.2 ) );
  float sbS = max( max( sbP.r, sbP.g ), sbP.b ) - min( min( sbP.r, sbP.g ), sbP.b );
  float sbL = dot( sbP, vec3( 0.2126, 0.7152, 0.0722 ) );
  float sbG = smoothstep( 0.2, 0.12, sbS ) * smoothstep( 0.22, 0.3, sbL );
  // strongly saturated label/tag colour baked in too (skin stays well below)
  sbG = max( sbG, smoothstep( 0.38, 0.46, sbS ) );
  diffuseColor.rgb = mix( diffuseColor.rgb, sobralSkin * clamp( sbL / 0.5, 0.6, 1.1 ), sbG );`);
    };
    material.customProgramCacheKey = () => 'sobral-grey-skin-v3';
    material.needsUpdate = true;
  }

  // Only the light, unsaturated texels take the tint (a grey band baked into
  // skin); skin and dark hair in the same triangles keep the photo.
  applyGreyOnlyTint(material, photo) {
    material.onBeforeCompile = (shader) => {
      shader.uniforms.sobralPhoto = { value: photo };
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform sampler2D sobralPhoto;')
        .replace('#include <map_fragment>', `#include <map_fragment>
  vec3 sbPhoto = pow( texture2D( sobralPhoto, vMapUv ).rgb, vec3( 1.0 / 2.2 ) );
  float sbSat = max( max( sbPhoto.r, sbPhoto.g ), sbPhoto.b ) - min( min( sbPhoto.r, sbPhoto.g ), sbPhoto.b );
  float sbLum = dot( sbPhoto, vec3( 0.2126, 0.7152, 0.0722 ) );
  float sbGrey = smoothstep( 0.2, 0.12, sbSat ) * smoothstep( 0.22, 0.3, sbLum );
  diffuseColor.rgb = mix( texture2D( sobralPhoto, vMapUv ).rgb, diffuseColor.rgb, sbGrey );`);
    };
    material.customProgramCacheKey = () => 'sobral-grey-only-v1';
    material.needsUpdate = true;
  }

  // Remove the baked base hue, not surface detail. A dark/blue source texture
  // otherwise multiplies the picker color and prevents white/red recoloring.
  prepareTintTexture(material) {
    if (!material.map || material._sobralTintMap) return;
    const source = material.map;
    const image = source.image;
    if (!image?.width || !image?.height) return;
    const canvas = document.createElement('canvas');
    canvas.width = image.width;
    canvas.height = image.height;
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.drawImage(image, 0, 0);
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
    for (let i = 0; i < pixels.data.length; i += 4) {
      const luminance = (0.2126 * pixels.data[i] + 0.7152 * pixels.data[i + 1] + 0.0722 * pixels.data[i + 2]) / 255;
      const value = Math.round(96 + 159 * Math.sqrt(luminance));
      pixels.data[i] = pixels.data[i + 1] = pixels.data[i + 2] = value;
    }
    context.putImageData(pixels, 0, 0);
    const texture = source.clone();
    texture.source = new THREE.Source(canvas);
    texture.needsUpdate = true;
    material._sobralTintMap = texture;
    material.map = texture;
    material.needsUpdate = true;
  }

  // Keep the scan photo as the material and recolour by the baked mask
  // (scripts/bake_scan_fabric_mask.py): R = fabric (tint, shading from the
  // photo), G = reflective tape (uniform silver incl. its pattern),
  // B = large dark patches (tint with flat shading).
  loadFabricMaskTexture(url, colorSpace = THREE.NoColorSpace) {
    this._fabricMaskTextures = this._fabricMaskTextures || new Map();
    const key = `${url}|${colorSpace}`;
    let tex = this._fabricMaskTextures.get(key);
    if (!tex) {
      tex = new THREE.TextureLoader().load(url, () => this.requestRender());
      tex.flipY = false; // same orientation as glTF textures
      tex.colorSpace = colorSpace;
      if (this.renderer) tex.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
      this._fabricMaskTextures.set(key, tex);
    }
    return tex;
  }

  // Zone map (scripts/garments/) in the clean SobralUV layout:
  // RGBA = primary fabric, reflective tape, secondary contrast panels, fixed detail blend;
  // detailUrl carries un-tinted logos/tags/hardware; pbrUrl carries roughness & metalness;
  // shadeUrl carries normalized fold/seam occlusion.
  applyFabricZones(material, fabricMask, hex, secondaryHex, keepTint = false) {
    let uniforms = material.userData.sobralZones;
    if (!uniforms) {
      const zonesTex = this.loadFabricMaskTexture(fabricMask.url);
      uniforms = {
        sobralZones: { value: zonesTex },
        sobralShade: { value: this.loadFabricMaskTexture(fabricMask.shadeUrl) },
        sobralDetail: { value: fabricMask.detailUrl ? this.loadFabricMaskTexture(fabricMask.detailUrl, THREE.SRGBColorSpace) : zonesTex },
        sobralPbr: { value: fabricMask.pbrUrl ? this.loadFabricMaskTexture(fabricMask.pbrUrl) : zonesTex },
        sobralHasDetail: { value: fabricMask.detailUrl ? 1.0 : 0.0 },
        sobralHasPbr: { value: fabricMask.pbrUrl ? 1.0 : 0.0 },
        sobralTint: { value: new THREE.Color() },
        sobralTint2: { value: new THREE.Color() },
        sobralUseTint2: { value: 0 },
        sobralTape: { value: new THREE.Color(fabricMask.tapeColor || '#a9aaa6') },
        sobralShadeScale: { value: fabricMask.shadeScale || 1.25 },
        sobralKeepTint: { value: keepTint ? 1 : 0 }
      };
      material.userData.sobralZones = uniforms;
      material.color.set(0xffffff);
      material.onBeforeCompile = (shader) => {
        Object.assign(shader.uniforms, uniforms);
        shader.vertexShader = shader.vertexShader
          .replace('#include <common>', '#include <common>\n#ifndef USE_UV1\nattribute vec2 uv1;\n#endif\nattribute float sobralSec;\nvarying vec2 vSobralUv;\nvarying float vSobralSec;')
          .replace('#include <uv_vertex>', '#include <uv_vertex>\nvSobralUv = uv1;\nvSobralSec = sobralSec;');
        shader.fragmentShader = shader.fragmentShader
          .replace('#include <common>', `#include <common>
varying float vSobralSec;
uniform sampler2D sobralZones;
uniform sampler2D sobralShade;
uniform sampler2D sobralDetail;
uniform sampler2D sobralPbr;
uniform float sobralHasDetail;
uniform float sobralHasPbr;
uniform vec3 sobralTint;
uniform vec3 sobralTint2;
uniform float sobralUseTint2;
uniform vec3 sobralTape;
uniform float sobralShadeScale;
uniform float sobralKeepTint;
varying vec2 vSobralUv;`)
          .replace('#include <map_fragment>', `
#ifdef USE_MAP
  vec4 sampledDiffuseColor = texture2D( map, vMapUv );
  vec4 sbZone4 = texture2D( sobralZones, vSobralUv );
  vec3 sbZ = sbZone4.rgb;
  // per-vertex navy share (unwrap_scan_garments.py SEC_FIELD): its 0.5
  // contour is the panel edge, smooth through the triangles
  float sbOnly = step( 1.5, vSobralSec );
  float sbW = vSobralSec - 2.0 * sbOnly;
  sbZ = vec3( sbZ.r + sbZ.b * sbOnly, sbZ.g, sbZ.b * ( 1.0 - sbOnly ) );
  float sbFw = max( fwidth( sbW ), 1e-4 );
  float sbSec = smoothstep( 0.5 - sbFw, 0.5 + sbFw, sbW );
  sbZ = vec3( sbZ.r * ( 1.0 - sbSec ), sbZ.g, sbZ.b + sbZ.r * sbSec );
  float sbKeep = clamp( 1.0 - sbZ.r - sbZ.g - sbZ.b, 0.0, 1.0 );
  // photo-kept and tape texels of a one-colour part (cap rim, sweatband) take the tint too
  // (and its secondary zone, which has no colour of its own: it showed the photo)
  float sbFoldB = sobralKeepTint * ( 1.0 - sobralUseTint2 );
  sbZ.r += ( sbKeep + sbZ.g ) * sobralKeepTint + sbZ.b * sbFoldB;
  sbZ.b *= 1.0 - sbFoldB;
  sbZ.g *= 1.0 - sobralKeepTint;
  sbKeep *= 1.0 - sobralKeepTint;
  float sbShade = texture2D( sobralShade, vSobralUv ).r * sobralShadeScale;
  vec3 sbSecondary = mix( sampledDiffuseColor.rgb, sobralTint2 * sbShade, sobralUseTint2 );
  vec3 sbColor = sbZ.r * sobralTint * sbShade
    + sbZ.g * sobralTape * clamp( sbShade, 0.78, 1.22 )
    + sbZ.b * sbSecondary
    + sbKeep * sampledDiffuseColor.rgb;
  if ( sobralHasDetail > 0.5 ) {
    vec4 sbDet = texture2D( sobralDetail, vSobralUv );
    vec3 sbDetColor = sbDet.rgb * mix( 1.0, sbShade, 0.35 );
    sbColor = mix( sbColor, sbDetColor, sbZone4.a * sbDet.a );
  }
  diffuseColor.rgb *= sbColor;
  diffuseColor.a *= sampledDiffuseColor.a;
#endif`)
          .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
if ( sobralHasPbr > 0.5 ) {
  roughnessFactor = texture2D( sobralPbr, vSobralUv ).r;
}`)
          .replace('#include <metalnessmap_fragment>', `#include <metalnessmap_fragment>
if ( sobralHasPbr > 0.5 ) {
  metalnessFactor = texture2D( sobralPbr, vSobralUv ).g;
}`);
      };
      material.customProgramCacheKey = () => 'sobral-fabric-zones-v6';
      material.needsUpdate = true;
    }
    uniforms.sobralTint.value.set(hex);
    // Without a secondary colour the contrast panels keep the scan photo.
    uniforms.sobralUseTint2.value = secondaryHex ? 1 : 0;
    if (secondaryHex) uniforms.sobralTint2.value.set(secondaryHex);
  }

  applyFabricMaskTint(material, fabricMask, hex, secondaryHex, role) {
    if (fabricMask.format === 'zones') return this.applyFabricZones(material, fabricMask, hex, secondaryHex, fabricMask.keepTintRoles?.includes(role));
    let uniforms = material.userData.sobralMask;
    if (!uniforms) {
      this._fabricMaskTextures = this._fabricMaskTextures || new Map();
      let maskTex = this._fabricMaskTextures.get(fabricMask.url);
      if (!maskTex) {
        maskTex = new THREE.TextureLoader().load(fabricMask.url, () => this.requestRender());
        maskTex.flipY = false; // same orientation as glTF textures
        maskTex.colorSpace = THREE.NoColorSpace;
        if (this.renderer) maskTex.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
        this._fabricMaskTextures.set(fabricMask.url, maskTex);
      }
      uniforms = {
        sobralMask: { value: maskTex },
        sobralTint: { value: new THREE.Color() },
        sobralRef: { value: fabricMask.refLuminance || 0.8 },
        sobralTapeRef: { value: fabricMask.tapeLuminance || 0.35 },
        sobralFill: { value: fabricMask.fillShade || 0.8 }
      };
      material.userData.sobralMask = uniforms;
      material.color.set(0xffffff);
      // Masks authored in the clean SobralUV layout (TEXCOORD_1, see
      // scripts/unwrap_scan_garments.py) are sampled with uv1; older masks
      // live in the photo atlas UVs.
      const maskUv = fabricMask.uvChannel === 1 ? 'vSobralUv' : 'vMapUv';
      material.onBeforeCompile = (shader) => {
        Object.assign(shader.uniforms, uniforms);
        if (maskUv === 'vSobralUv') {
          shader.vertexShader = shader.vertexShader
            .replace('#include <common>', '#include <common>\n#ifndef USE_UV1\nattribute vec2 uv1;\n#endif\nvarying vec2 vSobralUv;')
            .replace('#include <uv_vertex>', '#include <uv_vertex>\nvSobralUv = uv1;');
        }
        shader.fragmentShader = shader.fragmentShader
          .replace('#include <common>', `#include <common>\nuniform sampler2D sobralMask;\nuniform vec3 sobralTint;\nuniform float sobralRef;\nuniform float sobralTapeRef;\nuniform float sobralFill;${maskUv === 'vSobralUv' ? '\nvarying vec2 vSobralUv;' : ''}`)
          .replace('#include <map_fragment>', `
#ifdef USE_MAP
  vec4 sampledDiffuseColor = texture2D( map, vMapUv );
  vec3 sbMask = texture2D( sobralMask, ${maskUv} ).rgb;
  float sbLum = dot( sampledDiffuseColor.rgb, vec3( 0.2126, 0.7152, 0.0722 ) );
  float sbShade = mix( clamp( sbLum / sobralRef, 0.4, 1.25 ), sobralFill, sbMask.b );
  vec3 sbTape = vec3( sobralTapeRef * clamp( sbLum / sobralTapeRef, 0.95, 1.05 ) );
  // Kept photo detail only where the photo really is dark: the mask and the
  // photo atlas differ in resolution, so a kept texel can overlap fabric.
  float sbRecolour = 1.0 - ( 1.0 - sbMask.r ) * ( 1.0 - smoothstep( 0.08, 0.2, sbLum ) );
  vec3 sbColor = mix( sampledDiffuseColor.rgb, sobralTint * sbShade, sbRecolour );
  sbColor = mix( sbColor, sbTape, sbMask.g );
  diffuseColor.rgb *= sbColor;
  diffuseColor.a *= sampledDiffuseColor.a;
#endif`);
      };
      material.customProgramCacheKey = () => `sobral-fabric-mask-v7-${maskUv}`;
      material.needsUpdate = true;
    }
    uniforms.sobralTint.value.set(hex);
  }

  updateMaterialColor(colors) {
    if (!colors) return;
    if (this.isMultiMesh) {
      const product = this.getState().activeProduct;
      if (this.loadedModelUrl !== product?.modelUrl) return;
      for (const control of this.getColorControls()) {
        for (const role of control.roles) {
          for (const material of this.materialGroups.get(role) || []) {
            const colorways = product.materialColorways?.[control.id];
            if (colorways) {
              const defaultHex = product.colors[control.id].toLowerCase();
              const colorway = colorways[(colors[control.id] || defaultHex).toLowerCase()] || colorways[defaultHex];
              const mobile = window.matchMedia('(max-width: 860px)').matches;
              material.color.set(0xffffff);
              applyMaterialColorway(
                material,
                mobile ? colorway.mobile : colorway.desktop,
                () => this.requestRender(),
                product.textureRepairs?.length
                  ? (mat) => {
                      const matching = product.textureRepairs.filter(r =>
                        this.productMeshes.some(m => m.name === r.mesh && m.material === mat)
                      );
                      if (matching.length) this.repairTextureSpots(this.productMeshes, matching);
                    }
                  : undefined
              );
              continue;
            }
            if (material.userData.sobralShadeTint && material.map && this.prepareShadeTexture(material)) {
              material.color.set(colors[control.id] || '#ffffff').multiplyScalar(material.userData.sobralShadeGain);
              continue;
            }
            if (product.fabricMask?.roles.includes(role) && material.map) {
              const hex = colors[control.id] || '#ffffff';
              const entry = product.palettes?.[control.id]?.find(p => p.hex.toLowerCase() === hex.toLowerCase());
              this.applyFabricMaskTint(material, product.fabricMask, hex, entry?.secondary, role);
              continue;
            }
            if (product.preserveTextureRoles?.includes(role)) {
              material.color.set(0xffffff);
              continue;
            }
            if (product.colorMaterials) {
              this.prepareTintTexture(material);
            } else if (product.silhouette === 'worker' && material.map) {
              // Keep the original worker's established separate-part coloring.
              material.map = null;
              material.needsUpdate = true;
            }
            material.color.set(colors[control.id] || '#ffffff');
          }
        }
      }
      // A small number of two-tone products have a fixed body with a named
      // colorway exception (JUSTUS white/anthracite). Never tint it as an insert.
      for (const [role, binding] of Object.entries(product.materialColorOverrides || {})) {
        const selected = (colors[binding.control] || product.colors[binding.control]).toLowerCase();
        for (const material of this.materialGroups.get(role) || []) {
          material.color.set(binding.variants[selected] || binding.default);
        }
      }
      // Face, skin and gloves are never recolored (only reset textured materials; untextured materials keep their glTF baseColor).
      for (const role of ['neutral', 'skin']) {
        this.materialGroups.get(role)?.forEach(material => {
          if (material.map) material.color.set(0xffffff);
        });
      }
    } else if (this.shirtMaterial) {
      this.shirtMaterial.color.set(0xffffff);
    }
    this.requestRender();
  }

  // Multi-material glTF primitives may be one continuous garment surface.
  // Only explicitly tagged authoring nodes opt into cross-primitive printing.
  // Zone frame for offsets: front/back zones measure offsetX along world X (as
  // before); side zones (ray along X) measure it across the side, along Z, so a
  // print on the side of an arm stays where it was dropped.
  zoneFrame(zoneDef) {
    const [rx, ry, rz] = zoneDef.rayOrigin;
    const origin = new THREE.Vector3(rx, ry, rz);
    let dir = zoneDef.rayDir ? new THREE.Vector3(...zoneDef.rayDir) : new THREE.Vector3(-rx * 0.5, 0, -rz * 0.5);
    if (dir.lengthSq() === 0) dir = new THREE.Vector3(0, 0, -1);
    dir.normalize();
    const right = Math.abs(dir.z) >= Math.abs(dir.x)
      ? new THREE.Vector3(1, 0, 0)
      : new THREE.Vector3().crossVectors(dir, new THREE.Vector3(0, 1, 0)).normalize();
    return { origin, dir, right };
  }

  zoneOffsetsAt(zoneDef, point) {
    const { origin, right } = this.zoneFrame(zoneDef);
    return {
      offsetX: Math.round(point.clone().sub(origin).dot(right) * 1000),
      offsetY: Math.round((origin.y - point.y) * 1000)
    };
  }

  zoneRay(zoneDef, offsetX = 0, offsetY = 0) {
    const { origin, dir, right } = this.zoneFrame(zoneDef);
    origin.addScaledVector(right, (offsetX || 0) * 0.001);
    origin.y -= (offsetY || 0) * 0.001;
    return { origin, dir };
  }

  // Printable surface along a zone ray, preferring the zone's own garment mesh
  // (the same rule updateDecals places prints with).
  raycastPrintable(targetMeshes, origin, direction, preferredRole = null) {
    // Exclude neutral mesh (skin/face/boots) so decals never accidentally attach to face
    const validMeshes = targetMeshes.filter(m => !m.name?.startsWith('Worker_neutral'));
    if (!validMeshes.length) return null;

    const ray = new THREE.Raycaster(origin, direction.normalize());

    if (preferredRole) {
      // Try direct raycast against only the preferred meshes first
      const prefMeshes = validMeshes.filter(m => 
        m.name?.toLowerCase().includes(preferredRole.toLowerCase()) ||
        (m.parent?.userData?.sobralDecalSurface && m.parent.name.toLowerCase() === preferredRole.toLowerCase()) ||
        m.material?.name?.toLowerCase() === preferredRole.toLowerCase()
      );
      if (prefMeshes.length > 0) {
        const directHits = ray.intersectObjects(prefMeshes, false);
        if (directHits.length > 0) return directHits[0];
      }
    }

    const intersects = ray.intersectObjects(validMeshes, false);
    if (!intersects.length) return null;

    if (preferredRole) {
      const preferred = intersects.find(hit => 
        hit.object.name?.toLowerCase().includes(preferredRole.toLowerCase()) ||
        (hit.object.parent?.userData?.sobralDecalSurface && hit.object.parent.name.toLowerCase() === preferredRole.toLowerCase()) ||
        hit.object.material?.name?.toLowerCase() === preferredRole.toLowerCase()
      );
      if (preferred) return preferred;
    }

    const candidate = intersects.find(hit => hit.object.userData?.decalTarget === true);
    return candidate || intersects[0];
  }

  // Oriented rectangle a print covers on the model (center, in-plane axes incl.
  // its rotation, size in metres). Kept on each decal mesh to place copies apart.
  makeFootprint(center, quaternion, w, h, zoneDef) {
    return {
      center: center.clone(),
      right: new THREE.Vector3(1, 0, 0).applyQuaternion(quaternion),
      up: new THREE.Vector3(0, 1, 0).applyQuaternion(quaternion),
      normal: new THREE.Vector3(0, 0, 1).applyQuaternion(quaternion),
      w,
      h,
      zoneScale: zoneDef?.defaultScale || 1
    };
  }

  footprintsOverlap(a, b, gap = 0.012) {
    if (a.normal.dot(b.normal) > 0.3) {
      // roughly the same side: compare the rectangles in a's plane
      const d = b.center.clone().sub(a.center);
      if (Math.abs(d.dot(a.normal)) > 0.06) return false;
      const extX = Math.abs(b.right.dot(a.right)) * b.w / 2 + Math.abs(b.up.dot(a.right)) * b.h / 2;
      const extY = Math.abs(b.right.dot(a.up)) * b.w / 2 + Math.abs(b.up.dot(a.up)) * b.h / 2;
      return Math.abs(d.dot(a.right)) < a.w / 2 + extX + gap
        && Math.abs(d.dot(a.up)) < a.h / 2 + extY + gap;
    }
    // different sides (chest vs sleeve): only when they wrap into each other
    const ra = Math.hypot(a.w, a.h) / 2;
    const rb = Math.hypot(b.w, b.h) / 2;
    return a.center.distanceTo(b.center) < (ra + rb) * 0.7 + gap;
  }

  /**
   * Spot for a copy of an element that does not overlap any visible print:
   * next to the original in its zone first, then the free zones of the same
   * garment, then the other garments. Returns { zone, offsetX, offsetY } or null.
   */
  findFreePlacement(type, item) {
    const zones = this.getState()?.activeProduct?.zones || {};
    if (!this.isMultiMesh || !this.productMeshes?.length || !zones[item.zone]?.rayOrigin) return null;

    // Spots handed out to copies whose decals are not rendered yet count as taken too
    const obstacles = [
      ...this.decalGroup.children.map(o => o.userData?.footprint).filter(Boolean),
      ...(this._reservedFootprints || []).map(r => r.fp)
    ];
    const own = this.decalGroup.children.find(o => o.userData?.id === item.id && o.userData.footprint)?.userData.footprint;
    const srcScale = own?.zoneScale || zones[item.zone].defaultScale || 1;
    let w = own?.w;
    let h = own?.h;
    if (!own) {
      if (type === 'logo') {
        w = h = 0.18 * srcScale * (item.scale || 1);
      } else {
        w = 0.28 * srcScale * 0.7;
        h = 0.14 * srcScale * Math.min(1, ((item.fontSize || 54) * 1.05) / 256);
      }
    }

    const meshOf = (o) => (o?.parent?.userData?.sobralDecalSurface ? o.parent : o);
    const printable = this.productMeshes.filter(m => !m.name?.startsWith('Worker_neutral'));
    const normalOf = (hit) => hit.face.normal.clone()
      .applyNormalMatrix(new THREE.Matrix3().getNormalMatrix(hit.object.matrixWorld)).normalize();

    // The whole print must sit on the same garment, facing out, without falling off an edge
    const cornersOnSurface = (fp, object) => {
      const caster = new THREE.Raycaster();
      for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
        const p = fp.center.clone().addScaledVector(fp.right, a * fp.w * 0.45).addScaledVector(fp.up, b * fp.h * 0.45);
        caster.set(p.clone().addScaledVector(fp.normal, 0.12), fp.normal.clone().negate());
        const first = caster.intersectObjects(this.productMeshes, false)[0];
        if (!first || meshOf(first.object) !== meshOf(object)) return false;
        if (Math.abs(first.point.clone().sub(p).dot(fp.normal)) > 0.05) return false;
      }
      return true;
    };

    const sameMesh = (z) => (zones[z].targetMesh || '').toLowerCase() === (zones[item.zone].targetMesh || '').toLowerCase();
    const zoneOrder = [
      item.zone,
      ...Object.keys(zones).filter(z => z !== item.zone && zones[z].rayOrigin && sameMesh(z)),
      ...Object.keys(zones).filter(z => z !== item.zone && zones[z].rayOrigin && !sameMesh(z))
    ];
    const steps = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, 1], [1, -1], [-1, -1], [2, 0], [-2, 0], [0, 2], [0, -2]];
    const deadline = performance.now() + 1500;
    // Raycasts on scan garments are slow (~10 ms each): rule out spots that clearly
    // overlap from the zone ray alone, at the depth/orientation of the last hit.
    const estimate = (origin, dir, ref) => ref && {
      ...ref,
      center: origin.clone().addScaledVector(dir, ref.depth)
    };

    for (const zone of zoneOrder) {
      const def = zones[zone];
      const k = (def.defaultScale || 1) / srcScale;
      const cw = w * k;
      const ch = h * k;
      const isSource = zone === item.zone;
      const baseX = isSource ? (item.offsetX || 0) : 0;
      const baseY = isSource ? (item.offsetY || 0) : 0;
      const stepX = cw * 1000 + 20;
      const stepY = ch * 1000 + 20;
      const deltas = isSource ? steps : [[0, 0], ...steps];
      let ref = null;
      if (isSource && own) {
        const { origin, dir } = this.zoneRay(def, item.offsetX, item.offsetY);
        ref = { ...own, depth: own.center.clone().sub(origin).dot(dir) };
      }
      for (const [dx, dy] of deltas) {
        if (performance.now() > deadline) return null;
        const offsetX = Math.round(baseX + dx * stepX);
        const offsetY = Math.round(baseY + dy * stepY);
        if (Math.abs(offsetX) > 180 || Math.abs(offsetY) > 180) continue;
        const { origin, dir } = this.zoneRay(def, offsetX, offsetY);
        const guess = estimate(origin, dir, ref && { ...ref, w: cw, h: ch });
        if (guess && obstacles.some(o => this.footprintsOverlap(guess, o, 0))) continue;
        const hit = this.raycastPrintable(printable, origin, dir.clone(), def.targetMesh || def.role);
        if (!hit?.face) continue;
        if (def.targetMesh && meshOf(hit.object).name?.toLowerCase() !== def.targetMesh.toLowerCase()) continue;
        const n = normalOf(hit);
        if (n.dot(dir) > -0.55) continue;
        let worldUp = new THREE.Vector3(0, 1, 0);
        if (Math.abs(n.dot(worldUp)) > 0.92) worldUp = new THREE.Vector3(0, 0, -1);
        const right = new THREE.Vector3().crossVectors(worldUp, n).normalize();
        const up = new THREE.Vector3().crossVectors(n, right).normalize();
        const q = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(right, up, n));
        if (item.rotation) {
          q.multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), THREE.MathUtils.degToRad(item.rotation)));
        }
        const fp = this.makeFootprint(hit.point, q, cw, ch, def);
        ref = { ...fp, depth: hit.distance };
        if (obstacles.some(o => this.footprintsOverlap(fp, o))) continue;
        if (!cornersOnSurface(fp, hit.object)) continue;
        (this._reservedFootprints ||= []).push({ fp, at: performance.now() });
        return { zone, offsetX, offsetY };
      }
    }
    return null;
  }

  createDecalGeometry(mesh, point, orientation, size) {
    return this.dropSideFacingDecalTriangles(this.buildDecalGeometry(mesh, point, orientation, size), orientation);
  }

  // A deep projector box also catches folds that face sideways to the print
  // (e.g. the jacket's side next to a chest logo), where the print smears into
  // long streaks. Keep only triangles that face the projector.
  dropSideFacingDecalTriangles(geo, orientation, minFacing = 0.3) {
    const pos = geo?.attributes.position, normal = geo?.attributes.normal;
    if (!pos || !normal || geo.index || pos.count < 3) return geo;
    const dir = new THREE.Vector3(0, 0, 1).applyEuler(orientation);
    const facing = [];
    let sum = 0;
    for (let t = 0; t < pos.count; t += 3) {
      let d = 0;
      for (let k = 0; k < 3; k++) d += normal.getX(t + k) * dir.x + normal.getY(t + k) * dir.y + normal.getZ(t + k) * dir.z;
      facing.push(d / 3);
      sum += d;
    }
    const sign = sum < 0 ? -1 : 1;
    const keep = facing.map(d => d * sign >= minFacing);
    if (keep.every(Boolean)) return geo;
    const out = new THREE.BufferGeometry();
    for (const [name, attr] of Object.entries(geo.attributes)) {
      const w = attr.itemSize, src = attr.array, dst = [];
      keep.forEach((ok, i) => { if (ok) for (let j = i * 3 * w; j < (i + 1) * 3 * w; j++) dst.push(src[j]); });
      out.setAttribute(name, new THREE.BufferAttribute(new src.constructor(dst), w, attr.normalized));
    }
    geo.dispose();
    return out;
  }

  buildDecalGeometry(mesh, point, orientation, size) {
    const surface = mesh.userData?.sobralDecalSurface || mesh.parent?.userData?.sobralDecalSurface;
    if (!surface) return new DecalGeometry(mesh, point, orientation, size);
    const parts = this.productMeshes
      .filter(candidate => !candidate.userData?.sobralNoDecal)
      .filter(candidate => (candidate.userData?.sobralDecalSurface || candidate.parent?.userData?.sobralDecalSurface) === surface)
      .map(candidate => ({ candidate, geo: new DecalGeometry(candidate, point, orientation, size) }));
    // A small or moved print often misses one of the primitives: its empty
    // decal geometry has a different attribute set and mergeGeometries()
    // returns null, which made the element disappear. Merge only the parts
    // that received triangles, on their common attributes.
    const filled = parts.filter(p => p.geo.attributes.position?.count > 0);
    const own = parts.find(p => p.candidate === mesh)?.geo;
    if (filled.length <= 1) {
      const keep = filled[0]?.geo || own || parts[0]?.geo;
      parts.forEach(p => { if (p.geo !== keep) p.geo.dispose(); });
      return keep || new DecalGeometry(mesh, point, orientation, size);
    }
    const common = Object.keys(filled[0].geo.attributes)
      .filter(name => filled.every(p => p.geo.attributes[name]));
    for (const { geo } of filled) {
      for (const name of Object.keys(geo.attributes)) if (!common.includes(name)) geo.deleteAttribute(name);
    }
    const merged = mergeGeometries(filled.map(p => p.geo), false);
    if (merged) {
      parts.forEach(p => p.geo.dispose());
      return merged;
    }
    const fallback = own && own.attributes.position?.count > 0 ? own : filled[0].geo;
    parts.forEach(p => { if (p.geo !== fallback) p.geo.dispose(); });
    return fallback;
  }

  async updateDecals(stateOverride = null) {
    const updateId = this._decalUpdateId = (this._decalUpdateId || 0) + 1;
    const loadId = this._loadId;
    const startedAt = performance.now();
    // Clear previous decals
    while (this.decalGroup.children.length > 0) {
      const obj = this.decalGroup.children[0];
      if (obj.geometry) obj.geometry.dispose();
      if (obj.material) {
        if (obj.material.map) obj.material.map.dispose();
        obj.material.dispose();
      }
      this.decalGroup.remove(obj);
    }

    if (!this.isAiModel && !this.isMultiMesh) return;

    const state = stateOverride || this.getState();
    const activeProduct = state.activeProduct;
    const selectedId = stateOverride ? null : state.selectedItemId;

    // Orange dashed frame around the selected element (excluded from picking and exports)
    const addSelectionFrame = (hit, orient, size, id) => {
      if (!selectedId || id !== selectedId) return;
      const pad = Math.min(size.x, size.y) * 0.25;
      const frameSize = new THREE.Vector3(size.x + pad, size.y + pad, size.z);
      const canvas = document.createElement('canvas');
      canvas.width = 512;
      canvas.height = Math.max(64, Math.round(512 * frameSize.y / frameSize.x));
      const ctx = canvas.getContext('2d');
      ctx.strokeStyle = '#ff4400';
      ctx.lineWidth = 10;
      ctx.setLineDash([30, 18]);
      ctx.strokeRect(5, 5, canvas.width - 10, canvas.height - 10);
      const tex = new THREE.CanvasTexture(canvas);
      tex.colorSpace = THREE.SRGBColorSpace;
      const frame = new THREE.Mesh(
        this.createDecalGeometry(hit.object, hit.point, orient, frameSize),
        new THREE.MeshBasicMaterial({
          map: tex,
          transparent: true,
          depthTest: true,
          depthWrite: false,
          polygonOffset: true,
          polygonOffsetFactor: -6,
          polygonOffsetUnits: -6
        })
      );
      frame.userData = { type: 'selection', id };
      this.decalGroup.add(frame);
    };
    const targetMeshes = this.isMultiMesh ? this.productMeshes : (this.shirtMesh ? [this.shirtMesh] : []);
    if (!targetMeshes.length) return;

    const raycastSurfaceRaw = (origin, direction, preferredRole = null) => this.raycastPrintable(targetMeshes, origin, direction, preferredRole);

    const raycastSurface = (origin, direction, preferredRole = null) => {
      const hit = raycastSurfaceRaw(origin, direction, preferredRole);
      if (hit) {
        hit.rayDir = direction.clone().normalize();
        hit.rayRole = preferredRole;
      }
      return hit;
    };

    // A zone ray can miss at a silhouette edge (e.g. the side of an arm while
    // dragging). Keep the element on its last surface spot instead of dropping it.
    if (!this._lastDecalHits || this._lastDecalHitsLoad !== loadId) {
      this._lastDecalHits = new Map();
      this._lastDecalHitsLoad = loadId;
    }
    const keepLastHit = (id, hit) => {
      if (hit) { this._lastDecalHits.set(id, hit); return hit; }
      return this._lastDecalHits.get(id) || null;
    };

    const faceNormalWorld = (hit) => hit.face.normal.clone().applyNormalMatrix(
      new THREE.Matrix3().getNormalMatrix(hit.object.matrixWorld)
    ).normalize();

    // Scan surfaces are noisy: a single face normal can tilt the decal box so part of
    // the print falls outside its depth. Average the normals of a small cross of rays.
    const decalNormal = (hit, spread) => {
      const normal = faceNormalWorld(hit);
      if (!activeProduct?.smoothDecalNormals || !hit.rayDir) return normal;
      const d = hit.rayDir;
      const helper = Math.abs(d.y) > 0.9 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0);
      const r = new THREE.Vector3().crossVectors(helper, d).normalize();
      const u = new THREE.Vector3().crossVectors(d, r).normalize();
      for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1], [0.7, 0.7], [-0.7, 0.7], [0.7, -0.7], [-0.7, -0.7]]) {
        const o = hit.point.clone().addScaledVector(d, -0.3).addScaledVector(r, a * spread).addScaledVector(u, b * spread);
        const h = raycastSurfaceRaw(o, d.clone(), hit.rayRole);
        if (h?.face && h.object === hit.object) normal.add(faceNormalWorld(h));
      }
      return normal.normalize();
    };

    // Project Logos onto 3D Mesh
    for (const logo of state.logos || []) {
      if (!logo.visible) continue;
      const loadImageFn = (src) => {
        if (typeof this.textureEngine?.loadImage === 'function') return this.textureEngine.loadImage(src);
        if (typeof this.textureEngine?.constructor?.loadImage === 'function') return this.textureEngine.constructor.loadImage(src);
        return new Promise(r => { const i = new Image(); i.crossOrigin = 'anonymous'; i.onload = () => r(i); i.onerror = () => r(null); i.src = src; });
      };
      const img = await loadImageFn(logo.src);
      if (updateId !== this._decalUpdateId || loadId !== this._loadId) return;
      if (!img) continue;

      const logoTex = new THREE.CanvasTexture(img);
      logoTex.colorSpace = THREE.SRGBColorSpace;

      const zoneDef = activeProduct?.zones?.[logo.zone];
      let hit = null;

      if (zoneDef?.rayOrigin) {
        const { origin, dir } = this.zoneRay(zoneDef, logo.offsetX, logo.offsetY);
        hit = raycastSurface(origin, dir, zoneDef.targetMesh || zoneDef.role);
        hit = keepLastHit(logo.id, hit);
      }

      if (!hit) {
        const isHelmetLogo = logo.targetArticle === 'helmet' || logo.zone?.includes('helmet') || logo.zone === 'crown';
        const isTrousersLogo = logo.targetArticle === 'trousers' || logo.zone?.includes('trousers') || logo.zone?.includes('thigh');
        const defaultYLogo = isHelmetLogo ? 0.74 : (isTrousersLogo ? -0.32 : 0.08);
        const targetRoleLogo = isHelmetLogo ? 'Worker_helmet' : (isTrousersLogo ? 'Worker_trousers' : 'Worker_fabric_primary');

        const isFront = !logo.zone?.includes('back');
        const isLeft = logo.zone?.includes('left');
        const isRight = logo.zone?.includes('right');

        let origin, dir;
        if (isLeft) {
          origin = new THREE.Vector3(0.5, defaultYLogo - (logo.offsetY || 0) * 0.002, (logo.offsetX || 0) * 0.002);
          dir = new THREE.Vector3(-1, 0, 0);
        } else if (isRight) {
          origin = new THREE.Vector3(-0.5, defaultYLogo - (logo.offsetY || 0) * 0.002, (logo.offsetX || 0) * 0.002);
          dir = new THREE.Vector3(1, 0, 0);
        } else if (isFront) {
          origin = new THREE.Vector3((logo.offsetX || 0) * 0.002, defaultYLogo - (logo.offsetY || 0) * 0.002, 0.6);
          dir = new THREE.Vector3(0, 0, -1);
        } else {
          origin = new THREE.Vector3(-(logo.offsetX || 0) * 0.002, defaultYLogo - (logo.offsetY || 0) * 0.002, -0.6);
          dir = new THREE.Vector3(0, 0, 1);
        }
        hit = raycastSurface(origin, dir, zoneDef?.targetMesh || targetRoleLogo);
      }

      if (hit && hit.face) {
        try {
          const normal = decalNormal(hit, 0.06 * (zoneDef?.defaultScale || 1.0) * (logo.scale || 1.0));
          let worldUp = new THREE.Vector3(0, 1, 0);
          if (Math.abs(normal.dot(worldUp)) > 0.92) {
            worldUp = new THREE.Vector3(0, 0, -1);
          }
          const right = new THREE.Vector3().crossVectors(worldUp, normal).normalize();
          const up = new THREE.Vector3().crossVectors(normal, right).normalize();
          const rotMatrix = new THREE.Matrix4().makeBasis(right, up, normal);
          const q = new THREE.Quaternion().setFromRotationMatrix(rotMatrix);
          if (logo.rotation) {
            q.multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), THREE.MathUtils.degToRad(logo.rotation)));
          }
          const orient = new THREE.Euler().setFromQuaternion(q);

          const isHelmet = hit.object.name === 'Worker_helmet' || activeProduct?.silhouette === 'helmet';
          const baseScale = (zoneDef?.defaultScale || 1.0) * (logo.scale || 1.0);
          const depth = isHelmet ? 0.025 : (activeProduct?.smoothDecalNormals ? Math.max(0.06, Math.min(0.12, 0.15 * baseScale)) : Math.min(0.06, 0.12 * baseScale));
          const imgW = img.naturalWidth || img.width || 1;
          const imgH = img.naturalHeight || img.height || 1;
          const imgAspect = imgW / Math.max(1, imgH);
          const maxDim = 0.18 * baseScale;
          const decalW = imgAspect >= 1 ? maxDim : maxDim * imgAspect;
          const decalH = imgAspect >= 1 ? maxDim / imgAspect : maxDim;
          const size = new THREE.Vector3(decalW, decalH, depth);

          const decalGeo = this.createDecalGeometry(hit.object, hit.point, orient, size);
          const decalMat = new THREE.MeshStandardMaterial({
            map: logoTex,
            transparent: true,
            depthTest: true,
            depthWrite: false,
            polygonOffset: true,
            polygonOffsetFactor: -4,
            polygonOffsetUnits: -4,
            roughness: 0.9,
            metalness: 0
          });
          const decalMesh = new THREE.Mesh(decalGeo, decalMat);
          decalMesh.userData = { type: 'logo', id: logo.id, footprint: this.makeFootprint(hit.point, q, decalW, decalH, zoneDef) };
          this.decalGroup.add(decalMesh);
          addSelectionFrame(hit, orient, size, logo.id);
        } catch (e) {
          console.warn('Decal generation failed:', e);
        }
      }
    }

    // Project Texts onto 3D Mesh
    for (const textItem of state.texts || []) {
      if (!textItem.visible || !textItem.text?.trim()) continue;
      const textCanvas = document.createElement('canvas');
      textCanvas.width = 512;
      textCanvas.height = 256;
      const ctx = textCanvas.getContext('2d');
      ctx.clearRect(0, 0, 512, 256);
      ctx.font = `${textItem.fontWeight || 'bold'} ${textItem.fontSize || 54}px ${textItem.fontFamily || 'sans-serif'}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      if (textItem.strokeWidth) {
        ctx.strokeStyle = textItem.strokeColor || '#000000';
        ctx.lineWidth = textItem.strokeWidth * 2;
        ctx.lineJoin = 'round';
        ctx.miterLimit = 2;
        ctx.strokeText(textItem.text, 256, 128);
      }
      ctx.fillStyle = textItem.color || '#ffffff';
      ctx.fillText(textItem.text, 256, 128);

      const textTex = new THREE.CanvasTexture(textCanvas);
      textTex.colorSpace = THREE.SRGBColorSpace;

      const zoneDef = activeProduct?.zones?.[textItem.zone];
      let hit = null;

      if (zoneDef?.rayOrigin) {
        const { origin, dir } = this.zoneRay(zoneDef, textItem.offsetX, textItem.offsetY);
        hit = raycastSurface(origin, dir, zoneDef.targetMesh || zoneDef.role);
        hit = keepLastHit(textItem.id, hit);
      }

      if (!hit) {
        const isHelmetText = textItem.targetArticle === 'helmet' || textItem.zone?.includes('helmet') || textItem.zone === 'crown';
        const isTrousersText = textItem.targetArticle === 'trousers' || textItem.zone?.includes('trousers') || textItem.zone?.includes('thigh');
        const defaultYText = isHelmetText ? 0.74 : (isTrousersText ? -0.32 : 0.10);
        const targetRoleText = isHelmetText ? 'Worker_helmet' : (isTrousersText ? 'Worker_trousers' : 'Worker_fabric_primary');

        const isFront = !textItem.zone?.includes('back');
        const origin = new THREE.Vector3(
          (textItem.offsetX || 0) * 0.002,
          defaultYText - (textItem.offsetY || 0) * 0.002,
          isFront ? 0.6 : -0.6
        );
        const dir = new THREE.Vector3(0, 0, isFront ? -1 : 1);
        hit = raycastSurface(origin, dir, zoneDef?.targetMesh || targetRoleText);
      }

      if (hit && hit.face) {
        try {
          const normal = decalNormal(hit, 0.08 * (zoneDef?.defaultScale || 1.0));
          let worldUp = new THREE.Vector3(0, 1, 0);
          if (Math.abs(normal.dot(worldUp)) > 0.92) {
            worldUp = new THREE.Vector3(0, 0, -1);
          }
          const right = new THREE.Vector3().crossVectors(worldUp, normal).normalize();
          const up = new THREE.Vector3().crossVectors(normal, right).normalize();
          const rotMatrix = new THREE.Matrix4().makeBasis(right, up, normal);
          const q = new THREE.Quaternion().setFromRotationMatrix(rotMatrix);
          if (textItem.rotation) {
            q.multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), THREE.MathUtils.degToRad(textItem.rotation)));
          }
          const orient = new THREE.Euler().setFromQuaternion(q);

          const isHelmet = hit.object.name === 'Worker_helmet' || activeProduct?.silhouette === 'helmet';
          const baseScale = (zoneDef?.defaultScale || 1.0);
          const depth = isHelmet ? 0.025 : Math.min(activeProduct?.smoothDecalNormals ? 0.1 : 0.06, 0.12 * baseScale);
          const size = new THREE.Vector3(0.28 * baseScale, 0.14 * baseScale, depth);
          const decalGeo = this.createDecalGeometry(hit.object, hit.point, orient, size);
          const decalMat = new THREE.MeshStandardMaterial({
            map: textTex,
            transparent: true,
            depthTest: true,
            depthWrite: false,
            polygonOffset: true,
            polygonOffsetFactor: -4,
            polygonOffsetUnits: -4,
            roughness: 0.9,
            metalness: 0
          });
          const decalMesh = new THREE.Mesh(decalGeo, decalMat);
          decalMesh.userData = { type: 'text', id: textItem.id };
          this.decalGroup.add(decalMesh);
          // Fit the frame to the drawn glyphs, not the whole 512x256 text canvas
          const metrics = ctx.measureText(textItem.text);
          const stroke = (textItem.strokeWidth || 0) * 2;
          const fitW = Math.min(1, (metrics.width + stroke) / 512);
          const fitH = Math.min(1, ((textItem.fontSize || 54) * 1.05 + stroke) / 256);
          decalMesh.userData.footprint = this.makeFootprint(hit.point, q, size.x * fitW, size.y * fitH, zoneDef);
          addSelectionFrame(hit, orient, new THREE.Vector3(size.x * fitW, size.y * fitH, size.z), textItem.id);
        } catch (e) {
          console.warn('Text Decal generation failed:', e);
        }
      }
    }
    // reserved spots made before this pass started are now real decals
    if (this._reservedFootprints && !stateOverride) {
      this._reservedFootprints = this._reservedFootprints.filter(r => r.at > startedAt);
    }
    this.requestRender();
  }

  setupPointerEvents() {
    const domEl = this.renderer.domElement;

    const getPointerCoords = (e) => {
      const rect = domEl.getBoundingClientRect();
      const x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      const y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      return { x, y };
    };

    const getRaycastHit = (e) => {
      const meshes = this.isMultiMesh ? this.productMeshes : (this.shirtMesh ? [this.shirtMesh] : []);
      if (!meshes.length) return null;
      const { x, y } = getPointerCoords(e);
      this.pointer.set(x, y);
      this.raycaster.setFromCamera(this.pointer, this.camera);
      const intersects = this.raycaster.intersectObjects(meshes, false);
      return intersects.length > 0 ? intersects[0] : null;
    };

    let pointerDownPos = { x: 0, y: 0 };
    let pointerDownTime = 0;
    // Element under the pointer on pointerdown that is not selected yet:
    // a click selects it, a drag orbits the model as usual.
    let pendingSelect = null;
    // Pixels the pointer must travel before a pressed, selected element starts moving
    const MOVE_THRESHOLD = 4;

    const findElement = (state, type, id) => (type === 'text'
      ? state.texts?.find(t => t.id === id)
      : state.logos?.find(l => l.id === id));

    const startMove = (item, type, e, startUV = null) => {
      this.dragMode = 'move';
      this.moveArmed = true;
      this.draggedItem = item;
      this.draggedType = type;
      this.dragStartUV = startUV;
      this.dragStartZone = item.zone;
      this.dragStartOffset = { x: item.offsetX || 0, y: item.offsetY || 0 };
      this.dragGrabDelta = { x: 0, y: 0 };
      if (this.isMultiMesh) {
        // Keep the spot that was grabbed under the cursor instead of snapping the element's centre to it
        const meshHit = this.raycastProductMeshes(e);
        const target = meshHit ? this.computeDropTarget(meshHit, item.zone) : null;
        if (target && target.zone === item.zone && target.offsetX !== null) {
          this.dragGrabDelta = {
            x: target.offsetX - this.dragStartOffset.x,
            y: target.offsetY - this.dragStartOffset.y
          };
        }
      }
      this.controls.enabled = false;
      domEl.style.cursor = 'grabbing';
    };

    // Pointer Down
    domEl.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;

      pointerDownPos = { x: e.clientX, y: e.clientY };
      pointerDownTime = Date.now();
      pendingSelect = null;

      const state = this.getState();
      const selectedId = state.selectedItemId;
      const { x, y } = getPointerCoords(e);
      this.pointer.set(x, y);
      this.raycaster.setFromCamera(this.pointer, this.camera);

      // 0. Decals (3D models): select first, move only once selected
      const pickable = (this.decalGroup?.children || []).filter(o => o.userData?.id && o.userData.type !== 'selection');
      if (pickable.length > 0) {
        const decalHit = this.raycaster.intersectObjects(pickable, false)[0];
        const meta = decalHit?.object.userData;
        const item = meta ? findElement(state, meta.type, meta.id) : null;
        if (item) {
          if (item.id === selectedId) {
            const surfaceUV = this.isMultiMesh ? null : getRaycastHit(e)?.uv;
            startMove(item, meta.type, e, surfaceUV ? { u: surfaceUV.x, v: surfaceUV.y } : null);
          } else {
            pendingSelect = { type: meta.type, id: item.id };
          }
          return;
        }
      }

      // Texture-space elements only exist on the single-mesh garments
      if (this.isMultiMesh) return;

      const hit = getRaycastHit(e);
      if (!hit || !hit.uv) return;
      const uv = hit.uv;

      // 1. Corner handle of the currently selected item
      if (selectedId) {
        const selText = state.texts?.find(t => t.id === selectedId);
        const selLogo = state.logos?.find(l => l.id === selectedId);
        const activeItem = selText || selLogo;
        const activeType = selText ? 'text' : 'logo';

        if (activeItem) {
          const handle = this.textureEngine.findHandleAtUV(uv.x, uv.y, activeItem, activeType);
          if (handle) {
            this.dragMode = handle === 'rot' ? 'rotate' : 'scale';
            this.activeHandle = handle;
            this.draggedItem = activeItem;
            this.draggedType = activeType;
            this.dragStartUV = { u: uv.x, v: uv.y };
            this.dragStartFontSize = activeItem.fontSize || 54;
            this.dragStartScale = activeItem.scale || 1.0;
            this.dragStartRotation = activeItem.rotation || 0;

            const bounds = this.textureEngine.getItemUVBounds(activeItem, activeType);
            this.dragStartDistance = Math.hypot(uv.x - bounds.centerU, uv.y - bounds.centerV);

            this.controls.enabled = false;
            domEl.style.cursor = handle === 'rot' ? 'crosshair' : 'nwse-resize';
            return;
          }
        }
      }

      // 2. Text or logo in the garment texture: same select-then-move rule
      const hitText = this.textureEngine.findTextAtUV(uv.x, uv.y, state.texts);
      const hitLogo = hitText ? null : this.textureEngine.findLogoAtUV(uv.x, uv.y, state.logos);
      const hitItem = hitText || hitLogo;
      if (hitItem) {
        const type = hitText ? 'text' : 'logo';
        if (hitItem.id === selectedId) {
          startMove(hitItem, type, e, { u: uv.x, v: uv.y });
        } else {
          pendingSelect = { type, id: hitItem.id };
        }
      }
    });

    // Pointer Move
    domEl.addEventListener('pointermove', (e) => {
      // 1. Handling active dragging modes
      if (this.dragMode === 'move' && this.draggedItem) {
        if (this.moveArmed) {
          if (Math.hypot(e.clientX - pointerDownPos.x, e.clientY - pointerDownPos.y) < MOVE_THRESHOLD) return;
          this.moveArmed = false;
        }
        if (this.isMultiMesh) {
          const hit = this.raycastProductMeshes(e);
          if (hit && hit.face) {
            const target = this.computeDropTarget(hit, this.draggedItem.zone);
            const sameZone = target.zone === this.dragStartZone;
            this.draggedItem.zone = target.zone;
            if (target.offsetX !== null) {
              const grab = sameZone ? this.dragGrabDelta : { x: 0, y: 0 };
              this.draggedItem.offsetX = Math.max(-180, Math.min(180, target.offsetX - grab.x));
              this.draggedItem.offsetY = Math.max(-180, Math.min(180, target.offsetY - grab.y));
            }
            if (this.onItemDrag) {
              this.onItemDrag(this.draggedType, this.draggedItem.id, this.draggedItem.offsetX, this.draggedItem.offsetY, target.zone);
            }
            return;
          }
          // Pointer off the garment: keep the element at its last position on
          // the surface. Moving it blindly by the pointer delta pushed it past
          // the body edge, where its ray misses and the element vanished.
          return;
        }

        const hit = this.dragStartUV ? getRaycastHit(e) : null;
        if (hit && hit.uv) {
          const deltaU = hit.uv.x - this.dragStartUV.u;
          const deltaV = hit.uv.y - this.dragStartUV.v;

          const newOffsetX = Math.round(this.dragStartOffset.x + deltaU * 1000);
          const newOffsetY = Math.round(this.dragStartOffset.y + deltaV * 1000);

          this.draggedItem.offsetX = Math.max(-180, Math.min(180, newOffsetX));
          this.draggedItem.offsetY = Math.max(-180, Math.min(180, newOffsetY));

          if (this.onItemDrag) {
            this.onItemDrag(this.draggedType, this.draggedItem.id, this.draggedItem.offsetX, this.draggedItem.offsetY);
          }
        }
        return;
      }

      if (this.dragMode === 'scale' && this.draggedItem) {
        const hit = getRaycastHit(e);
        if (hit && hit.uv) {
          const bounds = this.textureEngine.getItemUVBounds(this.draggedItem, this.draggedType);
          const currentDist = Math.hypot(hit.uv.x - bounds.centerU, hit.uv.y - bounds.centerV);
          const scaleFactor = Math.max(0.2, currentDist / (this.dragStartDistance || 0.05));

          if (this.draggedType === 'text') {
            const newFontSize = Math.round(Math.max(20, Math.min(140, this.dragStartFontSize * scaleFactor)));
            this.draggedItem.fontSize = newFontSize;
            if (this.onItemScale) {
              this.onItemScale('text', this.draggedItem.id, newFontSize);
            }
          } else {
            const newScale = Number(Math.max(0.2, Math.min(2.5, this.dragStartScale * scaleFactor)).toFixed(2));
            this.draggedItem.scale = newScale;
            if (this.onItemScale) {
              this.onItemScale('logo', this.draggedItem.id, newScale);
            }
          }
        }
        return;
      }

      if (this.dragMode === 'rotate' && this.draggedItem) {
        const hit = getRaycastHit(e);
        if (hit && hit.uv) {
          const bounds = this.textureEngine.getItemUVBounds(this.draggedItem, this.draggedType);
          const angleRad = Math.atan2(hit.uv.x - bounds.centerU, -(hit.uv.y - bounds.centerV));
          let angleDeg = Math.round((angleRad * 180) / Math.PI);
          this.draggedItem.rotation = angleDeg;

          if (this.onItemRotate) {
            this.onItemRotate(this.draggedType, this.draggedItem.id, angleDeg);
          }
        }
        return;
      }

      // 2. Hover states and cursor icons
      if (this.isMultiMesh) {
        const pickable = (this.decalGroup?.children || []).filter(o => o.userData?.id && o.userData.type !== 'selection');
        if (pickable.length > 0) {
          const { x, y } = getPointerCoords(e);
          this.pointer.set(x, y);
          this.raycaster.setFromCamera(this.pointer, this.camera);
          const decalHit = this.raycaster.intersectObjects(pickable, false)[0];
          if (decalHit) {
            domEl.style.cursor = decalHit.object.userData.id === this.getState().selectedItemId ? 'grab' : 'pointer';
            return;
          }
        }
        domEl.style.cursor = 'default';
        return;
      }

      const hit = getRaycastHit(e);
      if (hit && hit.uv) {
        const state = this.getState();
        const selectedId = state.selectedItemId;

        // Check if hovering over handles of selected item
        if (selectedId) {
          const selText = state.texts?.find(t => t.id === selectedId);
          const selLogo = state.logos?.find(l => l.id === selectedId);
          const activeItem = selText || selLogo;
          const activeType = selText ? 'text' : 'logo';

          if (activeItem) {
            const handle = this.textureEngine.findHandleAtUV(hit.uv.x, hit.uv.y, activeItem, activeType);
            if (handle) {
              domEl.style.cursor = handle === 'rot' ? 'crosshair' : (handle === 'tl' || handle === 'br' ? 'nwse-resize' : 'nesw-resize');
              return;
            }
          }
        }

        // Check if hovering over text or logo
        const hitText = this.textureEngine.findTextAtUV(hit.uv.x, hit.uv.y, state.texts);
        const hitLogo = this.textureEngine.findLogoAtUV(hit.uv.x, hit.uv.y, state.logos);

        if (hitText || hitLogo) {
          domEl.style.cursor = (hitText || hitLogo).id === selectedId ? 'grab' : 'pointer';
          return;
        }
      }

      domEl.style.cursor = 'default';
    });

    // Pointer Up
    const endDrag = (e) => {
      const isQuickClick = e && e.clientX !== undefined && (Math.hypot(e.clientX - pointerDownPos.x, e.clientY - pointerDownPos.y) < 6) && (Date.now() - pointerDownTime < 400);
      const toSelect = pendingSelect;
      pendingSelect = null;

      if (this.dragMode !== 'idle') {
        const didMove = this.dragMode !== 'move' || !this.moveArmed;
        this.dragMode = 'idle';
        this.moveArmed = false;
        this.draggedItem = null;
        this.draggedType = null;
        this.controls.enabled = true;
        domEl.style.cursor = 'default';

        if (didMove && this.onItemDragEnd) {
          this.onItemDragEnd();
        }
        return;
      }

      // Click on an element that is not selected yet: select it
      if (toSelect) {
        if (isQuickClick && this.onItemSelect) {
          this.onItemSelect(toSelect.type, toSelect.id);
        }
        return;
      }

      // Click on the garment or the background while an element is selected: only deselect
      if (isQuickClick && this.getState().selectedItemId) {
        if (this.onDeselect) this.onDeselect();
        return;
      }

      // If it was a quick stationary click, handle part picking
      if (isQuickClick) {
        const hit = getRaycastHit(e);
        if (hit) {
          if (this.isMultiMesh && hit.object) {
            const objName = (hit.object.name || '').toLowerCase();
            const matName = (hit.object.material?.name || '').toLowerCase();
            const role = (hit.object.material?.userData?.sobralRole || '').toLowerCase();

            let clickedPart = 'primary';
            if (objName.includes('helmet') || matName.includes('helmet') || role.includes('helmet')) {
              clickedPart = 'helmet';
            } else if (objName.includes('trouser') || matName.includes('trouser') || role.includes('trouser')) {
              clickedPart = 'trousers';
            } else if (objName.includes('boot') || matName.includes('boot') || role.includes('boot') || objName.includes('shoe') || matName.includes('shoe')) {
              clickedPart = 'boots';
            } else if (role.includes('rib') || role.includes('collar') || role.includes('lining') || role.includes('zipper')) {
              clickedPart = 'collar';
            } else if (role.includes('secondary') || role.includes('hood') || role.includes('stretch') || role.includes('reinforcement')) {
              clickedPart = 'accent';
            } else {
              clickedPart = 'primary';
            }

            if (this.onPartClick) {
              this.onPartClick(clickedPart);
            }
          } else if (hit.uv) {
            const clickedPart = this.identifyGarmentPartAtUV(hit.uv.x, hit.uv.y);
            if (this.onPartClick) {
              this.onPartClick(clickedPart);
            }
          }
        }
      }
    };

    domEl.addEventListener('pointerup', (e) => endDrag(e));
    domEl.addEventListener('pointercancel', () => endDrag(null));
    domEl.addEventListener('pointerleave', () => endDrag(null));
  }

  // Hides the selection frame decals for a capture; returns a function that shows them again
  hideSelectionFrames() {
    const frames = (this.decalGroup?.children || []).filter(o => o.userData?.type === 'selection' && o.visible);
    frames.forEach(o => { o.visible = false; });
    return () => frames.forEach(o => { o.visible = true; });
  }

  raycastProductMeshes(e) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.set(
      ((e.clientX - rect.left) / rect.width) * 2 - 1,
      -((e.clientY - rect.top) / rect.height) * 2 + 1
    );
    this.raycaster.setFromCamera(this.pointer, this.camera);
    // Skin, hands and neutral garments (e.g. the hoodie sleeves under the
    // Schreiner vest) are not printable but still cover what is behind them:
    // over them the element stays put instead of landing on hidden fabric.
    // The inside of a garment seen through an opening (armhole, open collar)
    // is skipped: a print cannot sit there and its zone ray lands elsewhere.
    const dir = this.raycaster.ray.direction;
    const first = this.raycaster.intersectObjects(this.productMeshes || [], false).find(h => !h.face || h.face.normal.clone()
      .applyNormalMatrix(new THREE.Matrix3().getNormalMatrix(h.object.matrixWorld)).dot(dir) < 0);
    if (!first || first.object.name?.startsWith('Worker_neutral')) return null;
    return first;
  }

  // Zone and zone-relative offset (unclamped) for a surface hit on a multi-mesh model
  computeDropTarget(hit, currentZone) {
    // primitives of one printable garment surface (e.g. Schreiner vest panels)
    // count as their parent node (Worker_fabric_primary)
    const hitMeshName = hit.object.parent?.userData?.sobralDecalSurface ? hit.object.parent.name : hit.object.name;
    const hitPoint = hit.point;
    const normal = hit.face.normal.clone().applyNormalMatrix(
      new THREE.Matrix3().getNormalMatrix(hit.object.matrixWorld)
    ).normalize();

    let targetZone = currentZone;
    const zones = this.getState()?.activeProduct?.zones || {};

    // Stay in the current zone while the pointer is on its side of the model and within its offset range;
    // neighbouring zone centres are only a few cm apart, so nearest-centre matching would flip zones constantly.
    const current = zones[currentZone];
    if (current?.rayOrigin) {
      const { dir } = this.zoneFrame(current);
      const sameMesh = !current.targetMesh || current.targetMesh.toLowerCase() === (hitMeshName || '').toLowerCase();
      const { offsetX, offsetY } = this.zoneOffsetsAt(current, hitPoint);
      // within ~55 deg of the zone's ray: beyond that its ray grazes the surface
      if (sameMesh && normal.dot(dir) < -0.55 && Math.abs(offsetX) <= 180 && Math.abs(offsetY) <= 180) {
        return { zone: currentZone, offsetX, offsetY };
      }
    }

    if (hitMeshName === 'Worker_helmet') {
      if (normal.z < -0.4) targetZone = 'helmet_back';
      else if (hitPoint.x > 0.02) targetZone = 'helmet_left';
      else if (hitPoint.x < -0.02) targetZone = 'helmet_right';
      else targetZone = 'crown';
    } else if (hitMeshName === 'Worker_fabric_primary') {
      // scan figures are smaller than the mannequin: also go by the surface direction
      if (Math.abs(hitPoint.x) > 0.17 || Math.abs(normal.x) > Math.max(0.6, Math.abs(normal.z))) targetZone = (Math.abs(normal.x) > 0.6 ? normal.x > 0 : hitPoint.x > 0) ? 'sleeve_left' : 'sleeve_right';
      else if (normal.z < -0.4) targetZone = 'back_center';
      else targetZone = hitPoint.x > 0.04 ? 'chest_left' : (hitPoint.x < -0.04 ? 'chest_right' : 'chest_center');
    } else if (hitMeshName === 'Worker_trousers') {
      if (normal.z < -0.4) targetZone = 'trousers_back';
      else if (Math.abs(hitPoint.x) > 0.15) targetZone = hitPoint.x > 0 ? 'leg_left_side' : 'leg_right_side';
      else targetZone = hitPoint.x > 0 ? 'thigh_left' : 'thigh_right';
    }
    if (!zones[targetZone]) {
      // Universal zone detection: nearest zone of the product facing the hit surface
      let bestZone = null;
      let minDistance = Infinity;
      const meshName = (hitMeshName || '').toLowerCase();
      const onHitMesh = Object.entries(zones).filter(([, zDef]) => zDef.targetMesh?.toLowerCase() === meshName);
      for (const [zKey, zDef] of (onHitMesh.length ? onHitMesh : Object.entries(zones))) {
        if (!zDef.rayOrigin) continue;
        const { dir } = this.zoneFrame(zDef);
        // Ray direction should be roughly opposite to surface normal
        if (normal.dot(dir) > -0.3) continue;
        const o = this.zoneOffsetsAt(zDef, hitPoint);
        const dist = Math.hypot(o.offsetX, o.offsetY);
        if (dist < minDistance) {
          minDistance = dist;
          bestZone = zKey;
        }
      }
      if (bestZone) targetZone = bestZone;
    }

    const zoneDef = zones[targetZone];
    if (!zoneDef?.rayOrigin) return { zone: targetZone, offsetX: null, offsetY: null };
    return { zone: targetZone, ...this.zoneOffsetsAt(zoneDef, hitPoint) };
  }

  identifyGarmentPartAtUV(u, v) {
    // 1. Check Collar (around top center of front or back neckline)
    if ((v < 0.12 && Math.abs(u - 0.25) < 0.08) || (v < 0.12 && Math.abs(u - 0.75) < 0.08)) {
      return 'collar';
    }
    // 2. Check Contrast Shoulders (Front Left, Front Right, Back Left, Back Right)
    const isFrontShoulder = v >= 0.07 && v <= 0.25 && ((u >= 0.03 && u <= 0.20) || (u >= 0.30 && u <= 0.47));
    const isBackShoulder = v >= 0.07 && v <= 0.25 && ((u >= 0.53 && u <= 0.70) || (u >= 0.80 && u <= 0.97));
    if (isFrontShoulder || isBackShoulder) {
      return 'accent';
    }
    // 3. Default: Main Body
    return 'primary';
  }

  setTheme(theme) {
    this.currentTheme = theme;
    if (theme === 'light') {
      this.lights.ambient.intensity = 1.6;
      this.lights.key.intensity = 2.0;
      this.lights.fill.intensity = 1.3;
      this.lights.rim.intensity = 1.4;
    } else {
      this.lights.ambient.intensity = 1.3;
      this.lights.key.intensity = 2.4;
      this.lights.fill.intensity = 1.4;
      this.lights.rim.intensity = 2.0;
    }
    this.requestRender();
  }

  setCameraPreset(presetName) {
    const radius = 0.90;
    const targetY = 0.04;
    let targetPos = new THREE.Vector3();

    switch (presetName) {
      case 'front':
        targetPos.set(0, targetY, radius);
        break;
      case 'back':
        targetPos.set(0, targetY, -radius);
        break;
      case 'left':
        targetPos.set(-radius, targetY, 0);
        break;
      case 'right':
        targetPos.set(radius, targetY, 0);
        break;
      case 'perspective':
      default:
        targetPos.set(radius * 0.65, targetY + 0.2, radius * 0.75);
        break;
    }

    this.animateCameraTo(targetPos, new THREE.Vector3(0, targetY, 0));
  }

  animateCameraTo(targetPosition, targetLookAt, duration = 800) {
    this.isTransitioningCamera = true;
    const startPos = this.camera.position.clone();
    const startLook = this.controls.target.clone();
    const startTime = performance.now();

    const updateCam = (currentTime) => {
      const elapsed = currentTime - startTime;
      const progress = Math.min(elapsed / duration, 1.0);
      const ease = progress < 0.5 ? 2 * progress * progress : 1 - Math.pow(-2 * progress + 2, 2) / 2;

      this.camera.position.lerpVectors(startPos, targetPosition, ease);
      this.controls.target.lerpVectors(startLook, targetLookAt, ease);
      this.controls.update();
      this.requestRender();

      if (progress < 1.0) {
        requestAnimationFrame(updateCam);
      } else {
        this.isTransitioningCamera = false;
      }
    };

    requestAnimationFrame(updateCam);
  }

  toggleAutoRotate(state = null) {
    this.isAutoRotating = state !== null ? state : !this.isAutoRotating;
    this.controls.autoRotate = this.isAutoRotating;
    this.controls.autoRotateSpeed = 2.5;
    if (this.isAutoRotating) {
      this.requestRender();
    }
    return this.isAutoRotating;
  }

  onWindowResize() {
    if (!this.container || !this.renderer || !this.camera) return;
    const width = this.container.clientWidth;
    const height = this.container.clientHeight;
    if (!width || !height) return;

    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height);
    this.requestRender();
  }

  requestRender() {
    this._needsRender = true;
    if (!this._rafId && this.renderer) {
      this._rafId = requestAnimationFrame(this.animate);
    }
  }

  animate() {
    this._rafId = null;

    let active = this._needsRender || this.isAutoRotating || this.pendingReadyLoadId === this._loadId;
    this._needsRender = false;

    if (this.cameraTransition) {
      const now = performance.now();
      const t = Math.min((now - this.cameraTransition.start) / 450, 1.0);
      const e = t * t * (3 - 2 * t);
      this.camera.position.lerpVectors(this.cameraTransition.from, this.cameraTransition.to, e);
      this.controls.target.lerpVectors(this.cameraTransition.fromTarget, this.cameraTransition.toTarget, e);
      if (t >= 1.0) {
        this.cameraTransition = null;
      }
      active = true;
    }

    this._prevCamPos.copy(this.camera.position);
    this._prevCamQuat.copy(this.camera.quaternion);
    this._prevTarget.copy(this.controls.target);

    let controlsChanged = false;
    this._isUpdatingControls = true;
    try {
      controlsChanged = this.controls.update();
    } finally {
      this._isUpdatingControls = false;
    }

    // Measure actual pose delta so Three.js OrbitControls floating-point clamping
    // at minDistance/maxDistance does not spin an infinite rAF render loop.
    const controlsMoved = controlsChanged && (
      this._prevCamPos.distanceToSquared(this.camera.position) > 1e-10 ||
      8 * (1 - Math.abs(this._prevCamQuat.dot(this.camera.quaternion))) > 1e-10 ||
      this._prevTarget.distanceToSquared(this.controls.target) > 1e-10
    );
    if (controlsMoved) {
      active = true;
    }

    // Render motion at fewer pixels on high-density phones, then restore a
    // sharp still frame once OrbitControls' damping has stopped moving.
    if (this.restoreOrbitResolution && !controlsMoved && !this.cameraTransition && !this.isAutoRotating) {
      this.restoreOrbitResolution = false;
      if (this.renderer.getPixelRatio() !== this.displayPixelRatio) {
        this.renderer.setPixelRatio(this.displayPixelRatio);
        active = true;
      }
    }

    if (active) {
      this.renderer.render(this.scene, this.camera);
    }

    if (this.pendingReadyLoadId === this._loadId) {
      this.pendingReadyLoadId = null;
      this.isModelLoading = false;
      this.loadingIndicator.hide();
      this.container.dispatchEvent(new CustomEvent('model-ready'));
    }

    if (this._needsRender || this.cameraTransition || this.isAutoRotating || controlsMoved) {
      this._rafId = requestAnimationFrame(this.animate);
    }
  }

  computeModelFraming(presetName, aspect = 1.0, fillRatio = 0.84) {
    if (!this.shirtGroup) {
      return { center: new THREE.Vector3(0, 0.02, 0), distance: 1.75 };
    }

    this.scene.updateMatrixWorld(true);
    const box = new THREE.Box3();
    this.shirtGroup.traverse((child) => {
      if (child.isMesh && child.visible) {
        box.expandByObject(child);
      }
    });
    if (box.isEmpty()) {
      box.setFromObject(this.shirtGroup);
    }

    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());

    let projWidth = size.x;
    let projHeight = size.y;
    let projDepth = size.z;

    if (presetName === 'left' || presetName === 'right') {
      projWidth = size.z;
      projDepth = size.x;
    } else if (presetName === 'perspective' || !presetName) {
      projWidth = Math.hypot(size.x, size.z);
      projDepth = Math.hypot(size.x, size.z) * 0.5;
    }

    const vFov = THREE.MathUtils.degToRad(this.camera?.fov || 38);
    const hFov = 2 * Math.atan(Math.tan(vFov / 2) * Math.max(aspect, 0.1));

    const distV = (projHeight / (2 * fillRatio)) / Math.tan(vFov / 2);
    const distH = (projWidth / (2 * fillRatio)) / Math.tan(hFov / 2);
    const distance = Math.max(distV, distH, 0.35) + projDepth * 0.5;

    return { center, distance };
  }

  // Capture angle snapshot with full model framing (head/helmet to shoes) regardless of current zoom/orbit
  async captureAngle(presetName, width = 1200, height = 1200, isClean = true) {
    if (isClean && this.textureEngine) {
      await this.textureEngine.render(this.getState(), { hideSelection: true });
    }

    const savedPos = this.camera.position.clone();
    const savedTarget = this.controls.target.clone();
    const savedAspect = this.camera.aspect;
    const savedRatio = this.renderer.getPixelRatio();
    const savedSize = new THREE.Vector2();
    this.renderer.getSize(savedSize);
    const wasGizmoVisible = this.gizmoGroup?.visible;
    const restoreFrames = this.hideSelectionFrames();

    if (this.gizmoGroup) {
      this.gizmoGroup.visible = false;
    }

    const aspect = width / height;
    const { center, distance } = this.computeModelFraming(presetName, aspect, 0.84);

    switch (presetName) {
      case 'front':
        this.camera.position.set(center.x, center.y, center.z + distance);
        break;
      case 'back':
        this.camera.position.set(center.x, center.y, center.z - distance);
        break;
      case 'left':
        this.camera.position.set(center.x - distance, center.y, center.z);
        break;
      case 'right':
        this.camera.position.set(center.x + distance, center.y, center.z);
        break;
      case 'perspective':
      default:
        this.camera.position.set(center.x + distance * 0.55, center.y + distance * 0.12, center.z + distance * 0.82);
        break;
    }

    this.camera.aspect = aspect;
    this.camera.lookAt(center);
    this.camera.updateProjectionMatrix();
    this.camera.updateMatrixWorld(true);
    this.renderer.setPixelRatio(1);
    this.renderer.setSize(width, height, false);

    this.renderer.render(this.scene, this.camera);
    const dataUrl = this.renderer.domElement.toDataURL('image/png', 1.0);

    this.renderer.setPixelRatio(savedRatio);
    this.camera.position.copy(savedPos);
    this.controls.target.copy(savedTarget);
    this.camera.aspect = savedAspect;
    this.camera.updateProjectionMatrix();
    this.controls.update();
    this.renderer.setSize(savedSize.x, savedSize.y, false);
    if (this.gizmoGroup && wasGizmoVisible !== undefined) {
      this.gizmoGroup.visible = wasGizmoVisible;
    }
    restoreFrames();
    this.renderer.render(this.scene, this.camera);

    if (isClean && this.textureEngine) {
      await this.textureEngine.render(this.getState(), { hideSelection: false });
    }

    return dataUrl;
  }

  async captureComposite(width = 2400, height = 1350) {
    if (this.textureEngine) {
      await this.textureEngine.render(this.getState(), { hideSelection: true });
    }

    const frontUrl = await this.captureAngle('front', 1200, 1200, false);
    const backUrl = await this.captureAngle('back', 1200, 1200, false);

    if (this.textureEngine) {
      await this.textureEngine.render(this.getState(), { hideSelection: false });
    }

    const loadImage = (src) => new Promise((resolve) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.src = src;
    });

    const [frontImg, backImg] = await Promise.all([loadImage(frontUrl), loadImage(backUrl)]);

    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');

    const bgGrad = ctx.createLinearGradient(0, 0, width, height);
    bgGrad.addColorStop(0, '#121316');
    bgGrad.addColorStop(1, '#08080a');
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, width, height);

    ctx.fillStyle = '#ffffff';
    ctx.font = "bold 44px 'Space Grotesk', 'Montserrat', sans-serif";
    ctx.textAlign = 'center';
    ctx.fillText('SOBRAL DESIGN-ENTWURF', width / 2, 85);

    ctx.font = "600 20px 'Space Grotesk', 'Montserrat', sans-serif";
    ctx.fillStyle = '#ff4400';
    ctx.fillText('Unverbindliche Design-Vorschau', width / 2, 122);

    ctx.strokeStyle = 'rgba(255, 255, 255, 0.12)';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(120, 150);
    ctx.lineTo(width - 120, 150);
    ctx.stroke();

    const imgSize = 1060;
    const posY = 170;
    ctx.drawImage(frontImg, width * 0.25 - imgSize / 2, posY, imgSize, imgSize);
    ctx.drawImage(backImg, width * 0.75 - imgSize / 2, posY, imgSize, imgSize);

    ctx.fillStyle = '#ff4400';
    ctx.font = "bold 28px 'Space Grotesk', 'Montserrat', sans-serif";
    ctx.fillText((t('front_view') || 'VORDERSEITE (FRONT)').toUpperCase(), width * 0.25, posY + imgSize + 10);
    ctx.fillText((t('back_view') || 'RÜCKSEITE (BACK)').toUpperCase(), width * 0.75, posY + imgSize + 10);

    ctx.fillStyle = 'rgba(255, 255, 255, 0.4)';
    ctx.font = "bold 16px monospace";
    ctx.textAlign = 'right';
    ctx.fillText(`SOBRAL.CH • ENTWURF • ${new Date().toLocaleDateString()}`, width - 80, height - 30);

    return canvas.toDataURL('image/png', 1.0);
  }

  captureSnapshot(width = 1920, height = 1080) {
    const originalAspect = this.camera.aspect;
    const originalSize = new THREE.Vector2();
    this.renderer.getSize(originalSize);

    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height);

    const restoreFrames = this.hideSelectionFrames();
    this.renderer.render(this.scene, this.camera);
    const dataUrl = this.renderer.domElement.toDataURL('image/png', 1.0);
    restoreFrames();

    this.camera.aspect = originalAspect;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(originalSize.x, originalSize.y);
    this.renderer.render(this.scene, this.camera);

    return dataUrl;
  }

  setView(viewName, animate = true) {
    const isWorker = this.getState().activeProduct?.silhouette === 'worker';
    const dist = isWorker ? 1.75 : 1.55;
    const targetY = isWorker ? 0.0 : 0.05;
    const center = new THREE.Vector3(0, targetY, 0);

    let targetPos = new THREE.Vector3(0, targetY, dist);
    if (viewName === 'perspective') {
      // 3/4 Perspective angle (depth and volume across all products)
      const pElevation = isWorker ? 0.15 : 0.35;
      const pX = isWorker ? 0.5 : 0.64;
      const pZ = isWorker ? 0.85 : 0.78;
      targetPos.set(-dist * pX, targetY + dist * pElevation, dist * pZ);
    } else if (viewName === 'front') {
      targetPos.set(0, targetY, dist);
    } else if (viewName === 'back') {
      targetPos.set(0, targetY, -dist);
    } else if (viewName === 'left') {
      targetPos.set(-dist, targetY, 0);
    } else if (viewName === 'right') {
      targetPos.set(dist, targetY, 0);
    } else if (viewName === 'top') {
      targetPos.set(0, targetY + dist * 1.05, 0.001);
    }

    if (this.controls) {
      this.controls.enablePan = false;
      this.controls.minDistance = isWorker ? 0.58 : 0.48;
      this.controls.maxDistance = 3.5;
      this.controls.minPolarAngle = 0.08;
      this.controls.maxPolarAngle = Math.PI * 0.58;

      if (animate) {
        this.cameraTransition = {
          start: performance.now(),
          from: this.camera.position.clone(),
          to: targetPos,
          fromTarget: this.controls.target.clone(),
          toTarget: center
        };
      } else {
        this.cameraTransition = null;
        this.camera.position.copy(targetPos);
        this.controls.target.copy(center);
        this.controls.update();
      }
      this.requestRender();
    }
  }

  zoom(factor) {
    this.cameraTransition = null;
    if (this.camera && this.controls) {
      this.camera.position.sub(this.controls.target).multiplyScalar(factor).add(this.controls.target);
      this.controls.update();
      this.requestRender();
    }
  }

  toggleWireframe() {
    this.isWireframe = !this.isWireframe;
    this.setWireframe(this.isWireframe);
    return this.isWireframe;
  }

  setWireframe(enabled) {
    this.isWireframe = !!enabled;
    if (this.shirtGroup) {
      this.shirtGroup.traverse((o) => {
        if (o.isMesh && o.material) {
          const mats = Array.isArray(o.material) ? o.material : [o.material];
          mats.forEach(m => {
            m.wireframe = this.isWireframe;
          });
        }
      });
    }
    this.requestRender();
  }

  setComponentVisibility(opts = {}) {
    this.componentVisibility = { ...this.componentVisibility, ...opts };
    if (!this.shirtGroup) return;

    const { prints = true, straps = true, inside = true } = this.componentVisibility;
    const strapNames = ['ChinStrap', 'StrapHardware', 'ChinBuckle_Black', 'ChinBuckle_OrangeRelease'];
    const insideNames = ['ImpactLiner', 'AdjustableHeadband', 'ForeheadPadding', 'OccipitalPadding', 'SuspensionArms', 'RearAdjustmentDial', 'AccessoryReceiver30mm_A', 'AccessoryReceiver30mm_B'];

    this.shirtGroup.traverse((o) => {
      // Toggle pre-baked manufacturer prints
      if (o.name.startsWith('Print_')) {
        o.visible = prints;
      }
      // Toggle straps / harness
      if (strapNames.includes(o.name)) {
        o.visible = straps;
      }
      // Toggle internal liner / cushioning
      if (insideNames.includes(o.name)) {
        o.visible = inside;
      }
    });
    this.requestRender();
  }

  setBackground(bgType = 'dark') {
    this.currentBackground = bgType;
    try {
      localStorage.setItem('sobral_viewer_bg', bgType);
    } catch (e) {}

    const vp = this.container.closest('.viewport-area') || this.container;
    if (vp) {
      vp.dataset.background = bgType;
    }

    if (this.shadowMesh) {
      this.shadowMesh.visible = true;
      if (this.shadowMesh.material) {
        this.shadowMesh.material.opacity = (bgType === 'dark' ? 0.75 : 0.6);
      }
    }

    if (this.renderer && this.scene && this.camera) {
      this.renderer.render(this.scene, this.camera);
    }

    if (typeof this.onBackgroundChange === 'function') {
      this.onBackgroundChange(bgType);
    }
  }

  async captureCurrentView(filename = null) {
    const activeProd = this.getState()?.activeProduct;
    const prodName = (activeProd?.articleNumber ? `sobral-${activeProd.articleNumber}` : (activeProd?.name || 'sobral-produkt')).toLowerCase().replace(/[^a-z0-9]+/g, '-');
    const name = filename || `${prodName}-ansicht.png`;

    const wasGizmo = this.gizmoGroup?.visible;
    if (this.gizmoGroup) this.gizmoGroup.visible = false;

    const restoreFrames = this.hideSelectionFrames();
    this.renderer.render(this.scene, this.camera);
    restoreFrames();

    return new Promise((resolve) => {
      this.renderer.domElement.toBlob((blob) => {
        if (blob) {
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = name;
          a.click();
          setTimeout(() => URL.revokeObjectURL(url), 60000);
          resolve(true);
        } else {
          resolve(false);
        }
        if (wasGizmo && this.gizmoGroup) this.gizmoGroup.visible = true;
      }, 'image/png');
    });
  }

  async downloadActiveModelGlb() {
    const activeProd = this.getState()?.activeProduct;
    const prodName = (activeProd?.articleNumber ? `sobral-${activeProd.articleNumber}` : (activeProd?.id || 'produkt')).toLowerCase().replace(/[^a-z0-9]+/g, '-');
    const filename = `${prodName}.glb`;

    try {
      let blob = null;
      if (activeProd?.storageKey) {
        const stored = await ModelStorage.getModel(activeProd.storageKey);
        if (stored?.data) {
          blob = stored.data instanceof Blob ? stored.data : new Blob([stored.data], { type: 'model/gltf-binary' });
        }
      }

      if (!blob) {
        const url = activeProd?.modelUrl || '/shirt_baked.glb';
        const res = await fetch(url);
        if (!res.ok) throw new Error(`HTTP error ${res.status}`);
        blob = await res.blob();
      }

      const downloadUrl = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = downloadUrl;
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(downloadUrl), 60000);
      return true;
    } catch (err) {
      console.error('Error downloading GLB model:', err);
      alert('Fehler beim Herunterladen der GLB-Datei: ' + err.message);
      return false;
    }
  }

  resetView() {
    this.setView('perspective');
    if (this.isWireframe) {
      this.toggleWireframe();
    }
    if (this.componentVisibility) {
      this.setComponentVisibility({ prints: true, straps: true, inside: true });
    }
    this.setBackground('dark');
  }
}
