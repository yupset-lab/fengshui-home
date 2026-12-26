// Three.js viewer for Studio3D. Loads one or more GLBs and places each part
// with the project transform (Blender metres/degrees -> three.js Y-up).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const UP = new THREE.Vector3(0, 1, 0);

export class ModelViewer {
  constructor(container, opts = {}) {
    this.container = container;
    this.container.__modelViewer = this;
    this.opts = opts;
    this.disposed = false;
    this.models = [];
    this.box = null;
    this.loadToken = 0;
    this.resizeObserver = null;
    this.lastFit = 1;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(opts.background ?? 0x1c2128);
    this.scene = scene;

    this.camera = new THREE.PerspectiveCamera(42, 1, 0.02, 500);
    this.camera.position.set(4, 3.2, 5);

    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.06;
    renderer.domElement.className = 'viewer-canvas';
    renderer.domElement.setAttribute('aria-label', '3D 模型查看器');
    container.appendChild(renderer.domElement);
    this.renderer = renderer;

    // Soft studio lighting so exported PBR materials read well without baked lights.
    scene.add(new THREE.HemisphereLight(0xffffff, 0x77736c, 1.55));
    scene.add(new THREE.AmbientLight(0xffffff, 0.35));
    const key = new THREE.DirectionalLight(0xfff7ec, 2.2);
    key.position.set(5, 9, 6);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0xdfeaff, 0.75);
    fill.position.set(-6, 4, -5);
    scene.add(fill);
    const rim = new THREE.DirectionalLight(0xffffff, 0.55);
    rim.position.set(0, 3, -8);
    scene.add(rim);

    this.modelRoot = new THREE.Group();
    this.modelRoot.name = 'Studio3D models';
    scene.add(this.modelRoot);

    this.grid = new THREE.GridHelper(12, 24, 0x6b8099, 0x394654);
    this.grid.material.transparent = true;
    this.grid.material.opacity = 0.42;
    this.grid.material.depthWrite = false;
    this.grid.position.y = -0.004;
    scene.add(this.grid);

    this.axes = new THREE.AxesHelper(0.45);
    this.axes.position.y = 0.002;
    scene.add(this.axes);

    const controls = new OrbitControls(this.camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.085;
    controls.screenSpacePanning = true;
    controls.minDistance = 0.15;
    controls.maxDistance = 180;
    controls.maxPolarAngle = Math.PI * 0.56;
    controls.target.set(0, 1.2, 0);
    controls.update();
    this.controls = controls;

    this.loader = new GLTFLoader();

    this._onContextLost = (ev) => {
      ev.preventDefault();
      if (opts.onError) opts.onError(new Error('WebGL 上下文丢失，请刷新页面。'));
    };
    renderer.domElement.addEventListener('webglcontextlost', this._onContextLost, false);

    const resize = () => this.resize();
    if (window.ResizeObserver) {
      this.resizeObserver = new ResizeObserver(resize);
      this.resizeObserver.observe(container);
    }
    window.addEventListener('resize', resize);
    this._onResize = resize;

    this.resize();
    this._animate = () => {
      if (this.disposed) return;
      this._raf = requestAnimationFrame(this._animate);
      this.controls.update();
      this.renderer.render(this.scene, this.camera);
    };
    this._raf = requestAnimationFrame(this._animate);
  }

  resize() {
    if (this.disposed) return;
    const w = Math.max(1, this.container.clientWidth);
    const h = Math.max(1, this.container.clientHeight);
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  disposeObject(obj) {
    // Walls use cloned materials while other meshes share the glTF originals.
    // Collect first so shared geometries/textures/materials are disposed once.
    const mats = new Set();
    const geos = new Set();
    const texs = new Set();
    obj.traverse((child) => {
      if (child.geometry) geos.add(child.geometry);
      const list = child.material ? (Array.isArray(child.material) ? child.material : [child.material]) : [];
      for (const mat of list) {
        if (!mat) continue;
        mats.add(mat);
        for (const key of Object.keys(mat)) {
          const val = mat[key];
          if (val && val.isTexture) texs.add(val);
        }
      }
    });
    for (const t of texs) t.dispose();
    for (const g of geos) g.dispose();
    for (const m of mats) m.dispose();
  }

  clearModels() {
    for (const group of this.models) {
      this.modelRoot.remove(group);
      this.disposeObject(group);
    }
    this.models = [];
    this.box = null;
  }

  /**
   * Load models. Each model: {url, name?, x?, y?, z?, yaw?} using Blender
   * metres/degrees (z up, yaw around +Z). Three.js uses (x, z, -y) and yaw
   * around +Y, so the same transform carries over directly.
   */
  async loadModels(models, { fit = true } = {}) {
    const token = ++this.loadToken;
    this.clearModels();
    if (!models || !models.length) {
      this.renderer.render(this.scene, this.camera);
      return [];
    }
    const errors = [];
    const groups = [];
    for (let i = 0; i < models.length; i++) {
      const m = models[i];
      try {
        const gltf = await this.loader.loadAsync(m.url);
        if (token !== this.loadToken || this.disposed) {
          this.disposeObject(gltf.scene);
          return errors;
        }
        const group = new THREE.Group();
        group.name = m.name || m.url;
        group.position.set(Number(m.x) || 0, Number(m.z) || 0, -(Number(m.y) || 0));
        group.rotation.y = THREE.MathUtils.degToRad(Number(m.yaw) || 0);
        // blender-anything's kit.shell builds wall quads whose normals point
        // outward (floors/ceilings/furniture point inward/outward as expected).
        // If glTF's default double-sided materials are shown as-is, a room is an
        // opaque box from outside. To get a dollhouse cutaway:
        //   - wall meshes -> BackSide (near walls vanish from outside, interior
        //     faces show; the same wall is still visible from inside the room)
        //   - everything else -> FrontSide (floors visible from above, ceilings
        //     hidden from above, boxes render normally)
        // Walls are detected by name ("Wall ...", "wall_*", "墙"), which is the
        // naming convention required in the modelling workspace.
        if (this.cutaway !== false) {
          const wallRe = /wall|墙/i;
          // Optional exterior scenery (sky backdrop / skyline blocks) is outside
          // the house and blocks the cutaway view from above; hide it by name.
          // GLTFLoader replaces spaces in node names with underscores
          // ("Sky backdrop" -> "Sky_backdrop"), so allow space/_/- separators.
          const exteriorRe = /^(sky(?:$|[_\s-])|skybox|sky[_\s-]?backdrop|distant[_\s-]?building|skyline|cityscape|天空|远景|楼群|窗外)/i;
          gltf.scene.traverse((child) => {
            if (!child.isMesh) return;
            if (exteriorRe.test((child.name || '').trim())) {
              child.visible = false;
              return;
            }
            const wallLike = wallRe.test(child.name || '') || wallRe.test(child.parent?.name || '');
            const srcMats = Array.isArray(child.material) ? child.material : [child.material];
            const outMats = [];
            for (const mat of srcMats) {
              if (!mat) { outMats.push(mat); continue; }
              if (wallLike) {
                const cloned = mat.clone();
                cloned.side = THREE.BackSide;
                cloned.needsUpdate = true;
                outMats.push(cloned);
              } else {
                mat.side = THREE.FrontSide;
                mat.needsUpdate = true;
                outMats.push(mat);
              }
            }
            child.material = Array.isArray(child.material) ? outMats : outMats[0];
          });
        }
        group.add(gltf.scene);
        groups.push({ group, model: m });
      } catch (err) {
        errors.push({ model: m, message: err && err.message ? err.message : String(err) });
      }
    }
    if (token !== this.loadToken || this.disposed) {
      for (const g of groups) this.disposeObject(g.group);
      return errors;
    }
    for (const g of groups) {
      this.modelRoot.add(g.group);
      this.models.push(g.group);
    }
    this.box = this.computeVisibleBox();
    if (this.box.isEmpty()) {
      this.box = null;
      return errors;
    }
    this.updateGrid();
    if (fit) this.fit();
    else if (!this.lastFitHandled) this.fit();
    this.lastFitHandled = true;
    return errors;
  }

  /** Bounding box of rendered meshes only (three's Box3.setFromObject also
   * counts hidden exterior scenery, which would zoom the cutaway out too far). */
  computeVisibleBox() {
    this.modelRoot.updateMatrixWorld(true);
    const box = new THREE.Box3();
    const tmp = new THREE.Box3();
    this.modelRoot.traverse((obj) => {
      if (!obj.isMesh || !obj.visible) return;
      for (let p = obj.parent; p && p !== this.modelRoot; p = p.parent) {
        if (!p.visible) return;
      }
      if (!obj.geometry.boundingBox) obj.geometry.computeBoundingBox();
      if (!obj.geometry.boundingBox) return;
      tmp.copy(obj.geometry.boundingBox).applyMatrix4(obj.matrixWorld);
      box.union(tmp);
    });
    return box;
  }

  updateGrid() {
    if (!this.box) return;
    const size = new THREE.Vector3();
    const center = new THREE.Vector3();
    this.box.getSize(size);
    this.box.getCenter(center);
    const span = Math.max(size.x, size.z, 6);
    const gridSize = Math.ceil(span * 1.6 / 2) * 2;
    const divisions = Math.max(8, Math.min(120, Math.round(gridSize / 0.5)));
    this.scene.remove(this.grid);
    this.grid.geometry.dispose();
    this.grid.material.dispose();
    this.grid = new THREE.GridHelper(gridSize, divisions, 0x6b8099, 0x394654);
    this.grid.material.transparent = true;
    this.grid.material.opacity = 0.42;
    this.grid.material.depthWrite = false;
    this.grid.position.set(Math.round(center.x), -0.004, Math.round(center.z));
    this.scene.add(this.grid);
    this.axes.position.set(0, 0.002, 0);
  }

  fit() {
    if (!this.box) return;
    const size = new THREE.Vector3();
    const center = new THREE.Vector3();
    this.box.getSize(size);
    this.box.getCenter(center);
    const radius = Math.max(size.length() / 2, 0.4);
    this.lastFit = radius;
    this.camera.near = Math.max(radius / 400, 0.01);
    this.camera.far = Math.max(radius * 120, 200);
    this.camera.updateProjectionMatrix();
    this.controls.minDistance = Math.max(radius * 0.04, 0.05);
    this.controls.maxDistance = radius * 25;
    // Look down at the model from a balcony-like angle so a dollhouse cutaway
    // shows floors, furniture and the far walls rather than a wall of boxes.
    const dir = new THREE.Vector3(0.85, 1.08, 1.22).normalize();
    this.camera.position.copy(center).addScaledVector(dir, radius * 2.55);
    this.controls.target.copy(center);
    this.controls.update();
  }

  resetView() {
    if (this.box) this.fit();
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    cancelAnimationFrame(this._raf);
    if (this.resizeObserver) this.resizeObserver.disconnect();
    window.removeEventListener('resize', this._onResize);
    this.renderer.domElement.removeEventListener('webglcontextlost', this._onContextLost);
    this.clearModels();
    if (this.grid) {
      this.scene.remove(this.grid);
      this.grid.geometry.dispose();
      this.grid.material.dispose();
    }
    this.controls.dispose();
    this.renderer.dispose();
    if (this.renderer.domElement.parentNode === this.container) this.container.removeChild(this.renderer.domElement);
  }
}

export { UP };
