// 3D twin viewer (Three.js). Scene units are millimetres in the patient frame: x = -L (patient right), y = S, z = P.
// That is exactly the GLB export frame of ADR 0001 scaled to mm, so no per-vertex conversion is needed, and
// LPS <-> scene conversions are the two one-liners below. Looking from -z (anterior) puts the patient's left on the
// viewer's right, the usual radiological convention.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

export const lpsToScene = (p) => new THREE.Vector3(-p[0], p[2], p[1]);           // [L, P, S] mm -> scene
export const sceneToLps = (v) => [-v.x, v.z, v.y];
export const dirLpsToScene = lpsToScene;                                           // directions use the same axes

const DRAW_ORDER = { organ: 0, segment: 1, vessel: 2, tumor: 3, other: 4 };
const VIEWS = {
  anterior: { dir: [0, 0, -1], up: [0, 1, 0] }, posterior: { dir: [0, 0, 1], up: [0, 1, 0] },
  right: { dir: [1, 0, 0], up: [0, 1, 0] }, left: { dir: [-1, 0, 0], up: [0, 1, 0] },
  superior: { dir: [0, 1, 0], up: [0, 0, -1] }, inferior: { dir: [0, -1, 0], up: [0, 0, 1] },
};

function makeLabelSprite(text, color = '#0b5cab', bg = 'rgba(255,255,255,0.92)') {
  const c = document.createElement('canvas');
  const ctx = c.getContext('2d');
  ctx.font = '600 28px Inter, Segoe UI, sans-serif';
  const w = Math.ceil(ctx.measureText(text).width) + 24;
  c.width = w; c.height = 44;
  ctx.font = '600 28px Inter, Segoe UI, sans-serif';
  ctx.fillStyle = bg; ctx.strokeStyle = color; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.roundRect(2, 2, w - 4, 40, 10); ctx.fill(); ctx.stroke();
  ctx.fillStyle = color; ctx.textBaseline = 'middle'; ctx.fillText(text, 12, 23);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const spr = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true, sizeAttenuation: false }));
  spr.scale.set((w / 44) * 0.034, 0.034, 1);
  spr.renderOrder = 5000;
  return spr;
}

export class Viewer {
  constructor(container, hooks = {}) {
    this.container = container;
    this.hooks = hooks;
    this.structs = new Map();
    this.clipPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    this.cut = { enabled: false, built: false, caps: [] };
    this.rulerOn = false; this.rulerPts = []; this.rulerObjs = new THREE.Group();
    this.radar = new THREE.Group();
    this.dirty = true;
    this.selected = null;

    this.renderer = new THREE.WebGLRenderer({ antialias: true, stencil: true, preserveDrawingBuffer: true, alpha: false });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.localClippingEnabled = true;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.setClearColor(0xe9eef5, 1);
    container.append(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(32, 1, 5, 6000);
    this.camera.position.set(0, 80, -520);
    this.scene.add(this.camera);
    // lights ride with the camera so the shading stays consistent while orbiting
    this.camera.add(new THREE.HemisphereLight(0xffffff, 0xb8c4d4, 0.85));
    const key = new THREE.DirectionalLight(0xffffff, 1.35); key.position.set(-0.6, 0.9, 1.0); this.camera.add(key); this.camera.add(key.target);
    const fill = new THREE.DirectionalLight(0xdfe9f7, 0.55); fill.position.set(0.9, -0.2, 0.6); this.camera.add(fill); this.camera.add(fill.target);
    const rim = new THREE.DirectionalLight(0xffffff, 0.5); rim.position.set(0.2, 0.7, -1.0); this.camera.add(rim); this.camera.add(rim.target);

    this.root = new THREE.Group(); this.root.scale.setScalar(1000);   // GLB metres -> mm
    this.scene.add(this.root, this.radar, this.rulerObjs);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true; this.controls.dampingFactor = 0.12; this.controls.zoomSpeed = 0.9;
    this.controls.addEventListener('change', () => { this.dirty = true; });

    this.labels = {};
    for (const [k, txt] of Object.entries({ R: 'R', L: 'L', A: 'A', P: 'P', S: 'S', I: 'I' })) {
      const d = document.createElement('div'); d.className = 'axislabel'; d.textContent = txt; d.title = { R: 'Patient right', L: 'Patient left', A: 'Anterior (front)', P: 'Posterior (back)', S: 'Superior (head)', I: 'Inferior (feet)' }[k];
      container.append(d); this.labels[k] = d;
    }

    this.raycaster = new THREE.Raycaster();
    const el = this.renderer.domElement;
    let down = null;
    el.addEventListener('pointerdown', (e) => { down = { x: e.clientX, y: e.clientY, t: performance.now() }; });
    el.addEventListener('pointerup', (e) => {
      if (down && Math.hypot(e.clientX - down.x, e.clientY - down.y) < 4 && performance.now() - down.t < 500) this._click(e);
      down = null;
    });
    this.ro = new ResizeObserver(() => this._resize()); this.ro.observe(container);
    this._resize();
    this._loop = this._loop.bind(this); this._raf = requestAnimationFrame(this._loop);
  }

  // ------------------------------------------------------------------ loading
  async loadTwin(manifest, urlFor, { lod = 0, onProgress } = {}) {
    this.clearTwin();
    const loader = new GLTFLoader();
    const infos = [...manifest.structures].sort((a, b) => (DRAW_ORDER[a.type] ?? 9) - (DRAW_ORDER[b.type] ?? 9));
    let done = 0;
    for (const info of infos) {
      const rel = lod === 1 && info.mesh_lod1 ? info.mesh_lod1 : info.mesh;
      const gltf = await loader.loadAsync(urlFor(rel));
      const group = new THREE.Group(); group.name = info.id;
      const [r, g, b, a] = info.color_rgba || [0.8, 0.8, 0.8, 1];
      const color = new THREE.Color(r, g, b);
      gltf.scene.traverse((o) => {
        if (!o.isMesh) return;
        o.geometry.computeBoundingSphere();
        if (!o.geometry.attributes.normal) o.geometry.computeVertexNormals();
        o.material.dispose?.();
        o.material = this._material(info, color, a);
        o.userData.structId = info.id;
        o.renderOrder = 1000 + (DRAW_ORDER[info.type] ?? 9);
      });
      group.add(gltf.scene);
      const defaultVisible = info.type !== 'segment';
      this.structs.set(info.id, { info, group, color, baseAlpha: a, visible: defaultVisible, opacity: info.type === 'organ' ? Math.min(a, 0.35) : 1 });
      this.root.add(group);
      this._applyLayer(info.id);
      onProgress?.(++done, infos.length, info);
    }
    this._frame();
    this.setView('anterior');
    this.dirty = true;
  }

  _material(info, color, alpha) {
    const m = new THREE.MeshStandardMaterial({
      color, roughness: info.type === 'vessel' ? 0.38 : 0.5, metalness: 0.04,
      emissive: info.type === 'tumor' ? color.clone().multiplyScalar(0.18) : new THREE.Color(0x000000),
      side: THREE.FrontSide, clippingPlanes: null,
    });
    return m;
  }

  clearTwin() {
    for (const s of this.structs.values()) { s.group.traverse((o) => { if (o.isMesh) { o.geometry.dispose(); o.material.dispose(); } }); this.root.remove(s.group); }
    this.structs.clear(); this._destroyCaps(); this.clearRuler(); this.setRadar(null);
  }

  // ------------------------------------------------------------------ layers
  setLayer(id, patch) {
    const s = this.structs.get(id); if (!s) return;
    if (patch.visible !== undefined) s.visible = !!patch.visible;
    if (patch.opacity !== undefined) s.opacity = Math.max(0, Math.min(1, patch.opacity));
    this._applyLayer(id);
  }
  getLayer(id) { const s = this.structs.get(id); return s ? { visible: s.visible, opacity: s.opacity } : null; }
  _applyLayer(id) {
    const s = this.structs.get(id);
    s.group.visible = s.visible && s.opacity > 0.001;
    const translucent = s.opacity < 0.995;
    s.group.traverse((o) => {
      if (!o.isMesh || !o.userData.structId) return;
      o.material.transparent = translucent; o.material.opacity = s.opacity; o.material.depthWrite = !translucent;
      o.material.needsUpdate = true;
    });
    for (const cap of this.cut.caps) if (cap.id === id) cap.root.visible = s.visible && this.cut.enabled && s.opacity > 0.001;
    this.dirty = true;
  }
  select(id) {
    if (this.selected && this.structs.has(this.selected)) {
      const s = this.structs.get(this.selected);
      s.group.traverse((o) => { if (o.isMesh && o.userData.structId) o.material.emissive.copy(s.info.type === 'tumor' ? s.color.clone().multiplyScalar(0.18) : new THREE.Color(0)); });
    }
    this.selected = id && this.structs.has(id) ? id : null;
    if (this.selected) {
      const s = this.structs.get(this.selected);
      s.group.traverse((o) => { if (o.isMesh && o.userData.structId) o.material.emissive.set(0x1d6fd6).multiplyScalar(0.45); });
    }
    this.dirty = true;
  }

  // ------------------------------------------------------------------ cutting plane with solid caps
  /** point/normal in DICOM LPS mm; the normal points to the side that is removed. */
  setCut({ enabled, point, normal }) {
    this.cut.enabled = !!enabled;
    if (point && normal) {
      const n = dirLpsToScene(normal).normalize(), p = lpsToScene(point);
      // three keeps the side where distance >= 0, so negate the removed-side normal
      this.clipPlane.setFromNormalAndCoplanarPoint(n.clone().negate(), p);
      this.cut.point = p; this.cut.normal = n;
    }
    for (const s of this.structs.values()) {
      s.group.traverse((o) => { if (o.isMesh && o.userData.structId) { o.material.clippingPlanes = this.cut.enabled ? [this.clipPlane] : null; o.material.needsUpdate = true; } });
    }
    if (this.cut.enabled && !this.cut.built) this._buildCaps();
    for (const cap of this.cut.caps) { const s = this.structs.get(cap.id); cap.root.visible = this.cut.enabled && !!s && s.visible && s.opacity > 0.001; }
    this._syncCaps();
    this.dirty = true;
  }

  _buildCaps() {
    const order = [...this.structs.values()].sort((a, b) => (DRAW_ORDER[a.info.type] ?? 9) - (DRAW_ORDER[b.info.type] ?? 9));
    const capGeom = new THREE.PlaneGeometry(1500, 1500);
    order.forEach((s, i) => {
      const root = new THREE.Group();
      s.group.traverse((mesh) => {
        if (!mesh.isMesh || !mesh.userData.structId) return;
        const base = { depthWrite: false, depthTest: false, colorWrite: false, stencilWrite: true, stencilFunc: THREE.AlwaysStencilFunc, clippingPlanes: [this.clipPlane] };
        const back = new THREE.MeshBasicMaterial({ ...base, side: THREE.BackSide, stencilFail: THREE.IncrementWrapStencilOp, stencilZFail: THREE.IncrementWrapStencilOp, stencilZPass: THREE.IncrementWrapStencilOp });
        const front = new THREE.MeshBasicMaterial({ ...base, side: THREE.FrontSide, stencilFail: THREE.DecrementWrapStencilOp, stencilZFail: THREE.DecrementWrapStencilOp, stencilZPass: THREE.DecrementWrapStencilOp });
        for (const mat of [back, front]) {
          const m = new THREE.Mesh(mesh.geometry, mat); m.renderOrder = 1 + i; m.matrixAutoUpdate = false; m.matrix.copy(mesh.matrix);
          root.add(m);
        }
      });
      const capMat = new THREE.MeshStandardMaterial({
        color: s.info.type === 'organ' || s.info.type === 'segment' ? s.color.clone().lerp(new THREE.Color(0xffffff), 0.35) : s.color.clone().lerp(new THREE.Color(0xffffff), 0.1),
        roughness: 0.85, metalness: 0, side: THREE.FrontSide,
        stencilWrite: true, stencilRef: 0, stencilFunc: THREE.NotEqualStencilFunc,
        stencilFail: THREE.ReplaceStencilOp, stencilZFail: THREE.ReplaceStencilOp, stencilZPass: THREE.ReplaceStencilOp,
      });
      const cap = new THREE.Mesh(capGeom, capMat);
      cap.renderOrder = 1 + i + 0.1;
      cap.onAfterRender = (r) => r.clearStencil();
      root.add(cap);
      this.root.add(root);                      // inside root so mesh-space matrices (mm scale) line up
      this.cut.caps.push({ id: s.info.id, root, cap });
    });
    this.cut.built = true;
  }

  _syncCaps() {
    if (!this.cut.built || !this.cut.point) return;
    const p = this.cut.point, n = this.cut.normal;
    // caps live under `root` (scale 1000, metres inside); express the plane in that local space
    const inv = new THREE.Matrix4().copy(this.root.matrixWorld).invert();
    const lp = p.clone().applyMatrix4(inv);
    for (const c of this.cut.caps) {
      c.cap.position.copy(lp);
      c.cap.lookAt(p.x + n.x, p.y + n.y, p.z + n.z);       // world-space target: face the removed side
      c.cap.scale.setScalar(1 / 1000);
    }
  }
  _destroyCaps() {
    for (const c of this.cut.caps) { this.root.remove(c.root); c.root.traverse((o) => { if (o.isMesh) o.material.dispose(); }); }
    this.cut.caps = []; this.cut.built = false;
  }

  /** Extent (mm) of all structures along an LPS direction, relative to the liver centre. */
  extentAlong(dirLps) {
    const d = dirLpsToScene(dirLps).normalize(), box = this.bounds(); if (!box) return { centre: 0, half: 100 };
    let lo = Infinity, hi = -Infinity;
    for (const x of [box.min.x, box.max.x]) for (const y of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z]) {
      const t = new THREE.Vector3(x, y, z).sub(this.centre()).dot(d); lo = Math.min(lo, t); hi = Math.max(hi, t);
    }
    return { lo, hi };
  }
  bounds() {
    const org = [...this.structs.values()].filter((s) => s.info.type === 'organ');
    const list = org.length ? org : [...this.structs.values()];
    const box = new THREE.Box3();
    for (const s of list) { s.group.updateWorldMatrix(true, true); box.union(new THREE.Box3().setFromObject(s.group)); }
    return box.isEmpty() ? null : box;
  }
  centre() { const b = this.bounds(); return b ? b.getCenter(new THREE.Vector3()) : new THREE.Vector3(); }
  centreLps() { return sceneToLps(this.centre()); }

  // ------------------------------------------------------------------ risk radar (backend closest points)
  setRadar(pairs, { labels = {}, withinMm = 10 } = {}) {
    for (const o of this.radar.children.slice()) { this.radar.remove(o); o.geometry?.dispose?.(); o.material?.map?.dispose?.(); o.material?.dispose?.(); }
    if (pairs) {
      for (const m of pairs) {
        if (!m.closest_points_lps_mm || m.value > withinMm) continue;
        const a = lpsToScene(m.closest_points_lps_mm[0]), b = lpsToScene(m.closest_points_lps_mm[1]);
        const contact = m.value <= 0 || (m.warnings && m.warnings.length);
        const col = contact ? 0xd9711c : 0x0e8f8a;
        if (contact) {
          const dot = new THREE.Mesh(new THREE.SphereGeometry(1.8, 14, 10), new THREE.MeshBasicMaterial({ color: col, depthTest: false }));
          dot.position.copy(a); dot.renderOrder = 4000; this.radar.add(dot);
        } else {
          const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([a, b]), new THREE.LineBasicMaterial({ color: col, depthTest: false }));
          line.renderOrder = 4000; this.radar.add(line);
          for (const q of [a, b]) { const d = new THREE.Mesh(new THREE.SphereGeometry(0.9, 10, 8), new THREE.MeshBasicMaterial({ color: col, depthTest: false })); d.position.copy(q); d.renderOrder = 4000; this.radar.add(d); }
          const spr = makeLabelSprite(`${m.value.toFixed(1)} mm`, '#0b6e69'); spr.position.copy(a.clone().add(b).multiplyScalar(0.5)); this.radar.add(spr);
        }
      }
    }
    this.dirty = true;
  }
  showRadar(on) { this.radar.visible = !!on; this.dirty = true; }

  // ------------------------------------------------------------------ ruler and picking
  setRuler(on) { this.rulerOn = !!on; if (!on) this.clearRuler(); this.renderer.domElement.style.cursor = on ? 'crosshair' : ''; }
  clearRuler() {
    this.rulerPts = [];
    for (const o of this.rulerObjs.children.slice()) { this.rulerObjs.remove(o); o.geometry?.dispose?.(); o.material?.map?.dispose?.(); o.material?.dispose?.(); }
    this.hooks.onMeasure?.(null); this.dirty = true;
  }
  _pick(e) {
    const r = this.renderer.domElement.getBoundingClientRect();
    this.raycaster.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), this.camera);
    const meshes = [];
    for (const s of this.structs.values()) if (s.group.visible) s.group.traverse((o) => { if (o.isMesh && o.userData.structId) meshes.push(o); });
    const hits = this.raycaster.intersectObjects(meshes, false)
      .filter((h) => !this.cut.enabled || this.clipPlane.distanceToPoint(h.point) >= 0);
    return hits[0] || null;
  }
  _click(e) {
    const hit = this._pick(e);
    if (this.rulerOn) {
      if (!hit) return;
      if (this.rulerPts.length >= 2) this.clearRuler();
      this.rulerPts.push(hit.point.clone());
      const dot = new THREE.Mesh(new THREE.SphereGeometry(1.3, 12, 8), new THREE.MeshBasicMaterial({ color: 0xc2185b, depthTest: false })); dot.position.copy(hit.point); dot.renderOrder = 4500; this.rulerObjs.add(dot);
      if (this.rulerPts.length === 2) {
        const [a, b] = this.rulerPts; const mm = a.distanceTo(b);   // scene units are patient mm
        const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([a, b]), new THREE.LineBasicMaterial({ color: 0xc2185b, depthTest: false })); line.renderOrder = 4500; this.rulerObjs.add(line);
        const spr = makeLabelSprite(`${mm.toFixed(1)} mm (preview)`, '#a01048'); spr.position.copy(a.clone().add(b).multiplyScalar(0.5)); this.rulerObjs.add(spr);
        this.hooks.onMeasure?.(mm);
      }
      this.dirty = true; return;
    }
    const id = hit ? hit.object.userData.structId : null;
    this.select(id); this.hooks.onSelect?.(id, hit);
  }

  // ------------------------------------------------------------------ camera
  _frame() {
    const b = this.bounds(); if (!b) return;
    const sphere = b.getBoundingSphere(new THREE.Sphere());
    this.home = { target: sphere.center.clone(), radius: sphere.radius };
    this.camera.near = Math.max(1, sphere.radius / 50); this.camera.far = sphere.radius * 40; this.camera.updateProjectionMatrix();
    this.controls.minDistance = sphere.radius * 0.4; this.controls.maxDistance = sphere.radius * 12;
  }
  setView(name) {
    const v = VIEWS[name] || VIEWS.anterior; if (!this.home) return;
    const fov = THREE.MathUtils.degToRad(this.camera.fov);
    const dist = (this.home.radius / Math.sin(fov / 2)) * 1.05;
    this.camera.up.set(...v.up);
    this.camera.position.copy(this.home.target).addScaledVector(new THREE.Vector3(...v.dir), dist);
    this.controls.target.copy(this.home.target); this.controls.update(); this.dirty = true;
  }
  fullscreen() { (this.container.requestFullscreen || this.container.webkitRequestFullscreen)?.call(this.container); }
  screenshot() { this.renderer.render(this.scene, this.camera); return new Promise((res) => this.renderer.domElement.toBlob(res, 'image/png')); }

  // ------------------------------------------------------------------ loop
  _resize() {
    const w = this.container.clientWidth || 600, h = this.container.clientHeight || 400;
    this.renderer.setSize(w, h, false); this.renderer.domElement.style.width = '100%'; this.renderer.domElement.style.height = '100%';
    this.camera.aspect = w / h; this.camera.updateProjectionMatrix(); this.dirty = true;
  }
  _updateLabels() {
    const box = this.bounds(); if (!box) { for (const l of Object.values(this.labels)) l.style.display = 'none'; return; }
    const c = box.getCenter(new THREE.Vector3()), e = box.getSize(new THREE.Vector3()).multiplyScalar(0.5 * 1.18);
    const pts = { R: [e.x, 0, 0], L: [-e.x, 0, 0], A: [0, 0, -e.z], P: [0, 0, e.z], S: [0, e.y, 0], I: [0, -e.y, 0] };
    const w = this.renderer.domElement.clientWidth, h = this.renderer.domElement.clientHeight;
    const view = this.camera.getWorldDirection(new THREE.Vector3());
    const axis = { R: [1, 0, 0], L: [-1, 0, 0], A: [0, 0, -1], P: [0, 0, 1], S: [0, 1, 0], I: [0, -1, 0] };
    for (const [k, off] of Object.entries(pts)) {
      const v = c.clone().add(new THREE.Vector3(...off)).project(this.camera), el = this.labels[k];
      // an axis pointing along the viewing direction projects onto the centre and stacks with its opposite: hide it
      const alongView = Math.abs(view.dot(new THREE.Vector3(...axis[k]))) > 0.8;
      const vis = !alongView && v.z < 1 && Math.abs(v.x) < 1.05 && Math.abs(v.y) < 1.05;
      el.style.display = vis ? '' : 'none';
      el.style.left = `${(v.x * 0.5 + 0.5) * w}px`; el.style.top = `${(-v.y * 0.5 + 0.5) * h}px`;
    }
  }
  _loop() {
    this._raf = requestAnimationFrame(this._loop);
    const moved = this.controls.update();
    if (this.dirty || moved) {
      this.root.updateWorldMatrix(true, true); this._syncCaps();
      this.renderer.render(this.scene, this.camera); this._updateLabels(); this.dirty = false;
    }
  }
  dispose() { cancelAnimationFrame(this._raf); this.ro.disconnect(); this.clearTwin(); this.renderer.dispose(); this.renderer.domElement.remove(); for (const l of Object.values(this.labels)) l.remove(); }
}
