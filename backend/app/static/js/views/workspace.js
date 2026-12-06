import { Viewer } from '../viewer.js';
import { api } from '../api.js';
import { Bridge } from '../bridge.js';
import { h, clear, fmt, reviewChip, qcChip, toast, STRUCT_ORDER, TYPE_TITLES } from '../util.js';

// removed-side direction in DICOM LPS ([L, P, S]); right = -L, anterior = -P
const PRESETS = { 'Right side': [-1, 0, 0], 'Left side': [1, 0, 0], Anterior: [0, -1, 0], Posterior: [0, 1, 0], Superior: [0, 0, 1], Inferior: [0, 0, -1] };
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const unit = (a) => { const l = Math.hypot(...a) || 1; return mul(a, 1 / l); };
function tilted(base, t1, t2) {
  const a = Math.abs(base[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0];
  const u = unit(cross(base, a)), v = cross(base, u), k = Math.PI / 180;
  return unit(add(add(base, mul(u, Math.tan(t1 * k))), mul(v, Math.tan(t2 * k))));
}

export async function renderWorkspace(root, caseId, versionParam) {
  clear(root); root.classList.add('wide');
  const S = { caseId, version: 0, manifest: null, vol: {}, pairs: [], cut: { enabled: false, preset: 'Right side', t1: 0, t2: 0, offset: 0, flip: false, custom: null },
    results: null, stale: true, selected: null, lod: 0, ready: false, remote: false, radarOn: false, radarMm: 10, tab: 'resection', plans: [], measure: null };
  let viewer = null, bridge = null, disposed = false;

  const loading = h('div', { class: 'loading' }, h('div', {}, h('div', { id: 'loadmsg' }, 'Loading twin...'), h('progress', { max: 1, value: 0 })));
  const stage = h('section', { class: 'stage' }, loading);
  const side = h('section', { class: 'side' });
  const right = h('section', { class: 'right' });
  root.append(h('div', { class: 'ws' }, side, stage, right));

  // ------------------------------------------------------------------ data
  let versions = [];
  try {
    versions = await api.versions(caseId);
    S.version = Number(versionParam) || versions[versions.length - 1].twin_version;
    [S.manifest, S.measurements] = await Promise.all([api.manifest(caseId, S.version), api.measurements(caseId, S.version).catch(() => null)]);
  } catch (e) {
    clear(root).append(h('main', {}, h('div', { class: 'banner danger' }, `Could not open ${caseId}: ${e.message}`), h('p', {}, h('a', { href: '#/' }, 'Back to cases'))));
    return () => {};
  }
  const labels = Object.fromEntries(S.manifest.structures.map((s) => [s.id, s.label]));
  const typeOf = Object.fromEntries(S.manifest.structures.map((s) => [s.id, s.type]));
  for (const m of S.measurements?.measurements || []) { if (m.kind === 'volume') S.vol[m.structures[0]] = m; else S.pairs.push(m); }
  const hasMasks = S.manifest.structures.every((s) => s.mask);

  const sync = h('div', { class: 'sync' }, h('span', { class: 'dot' }), h('span', {}, 'Connecting to shared workspace...'));
  const setSync = ({ ok, text }) => { sync.firstChild.className = `dot ${ok ? 'ok' : 'bad'}`; sync.lastChild.textContent = text; };

  // ------------------------------------------------------------------ left panel: case, layers, display
  const layersBox = h('div');
  const drawLayers = () => {
    clear(layersBox);
    const groups = {};
    for (const s of S.manifest.structures) (groups[s.type] ||= []).push(s);
    for (const type of Object.keys(groups).sort((a, b) => (STRUCT_ORDER[a] ?? 9) - (STRUCT_ORDER[b] ?? 9))) {
      const g = h('div', { class: 'layer-group' }, h('h4', {}, TYPE_TITLES[type] || type));
      for (const s of groups[type]) {
        const st = viewer?.getLayer(s.id) || { visible: type !== 'segment', opacity: type === 'organ' ? 0.35 : 1 };
        const [r, gg, b] = s.color_rgba.map((x) => Math.round(x * 255));
        const eye = h('button', { class: 'eye', 'aria-pressed': String(st.visible), title: 'Show or hide', 'aria-label': `Toggle ${s.label}`, onclick: () => {
          const v = eye.getAttribute('aria-pressed') !== 'true'; eye.setAttribute('aria-pressed', String(v)); viewer.setLayer(s.id, { visible: v }); pushLayer(s.id, { visible: v });
        } }, '◉');
        const slider = h('input', { type: 'range', min: 0, max: 100, value: Math.round(st.opacity * 100), 'aria-label': `${s.label} opacity`, oninput: () => {
          const o = slider.value / 100; viewer.setLayer(s.id, { opacity: o }); pushLayer(s.id, { opacity: o }); pct.textContent = `${slider.value}%`;
        } });
        const pct = h('span', { class: 'small muted', style: { width: '34px', textAlign: 'right' } }, `${Math.round(st.opacity * 100)}%`);
        g.append(h('div', { class: 'layer', dataset: { id: s.id } },
          h('span', { class: 'swatch', style: { background: `rgb(${r},${gg},${b})` } }),
          h('span', { class: `name ${S.selected === s.id ? 'selected' : ''}`, onclick: () => select(s.id), title: 'Select' }, s.label),
          eye,
          h('div', { class: 'sub' }, slider, pct, S.vol[s.id] ? h('span', { class: 'small muted', style: { whiteSpace: 'nowrap' } }, fmt.ml(S.vol[s.id].value, 0)) : null)));
      }
      layersBox.append(g);
    }
  };
  const pushLayer = (id, patch) => { if (!S.remote) bridge?.push({ layers: { [id]: patch } }); };
  const applyPreset = (name) => {
    for (const s of S.manifest.structures) {
      const show = name === 'all' ? s.type !== 'segment' : name === 'tumours' ? ['tumor', 'vessel'].includes(s.type) : name === 'segments' ? ['segment', 'tumor'].includes(s.type) : s.type === 'organ';
      const op = name === 'tumours' && s.type === 'organ' ? 0.25 : name === 'segments' && s.type === 'organ' ? 0.12 : (s.type === 'organ' ? 0.35 : 1);
      const vis = name === 'tumours' ? show || s.type === 'organ' : name === 'segments' ? show || s.type === 'organ' : show;
      viewer.setLayer(s.id, { visible: vis, opacity: op }); pushLayer(s.id, { visible: vis, opacity: op });
    }
    drawLayers();
  };

  const verSel = h('select', { 'aria-label': 'Twin version', onchange: () => { location.hash = `#/case/${encodeURIComponent(caseId)}/${verSel.value}`; } },
    ...versions.map((v) => h('option', { value: v.twin_version, selected: v.twin_version === S.version }, `v${v.twin_version}${v.has_masks ? '' : ' (view only)'}`)));
  const lodBtn = h('button', { class: 'btn sm', title: 'Use the reduced-detail meshes (standalone headsets)', onclick: async () => { S.lod = S.lod ? 0 : 1; lodBtn.classList.toggle('active', !!S.lod); await load(); } }, 'Headset detail');
  side.append(
    h('div', { class: 'case-head' }, h('h2', {}, caseId, h('span', { class: 'chip info' }, `Twin v${S.version}`)),
      h('div', { class: 'muted small', style: { marginTop: '2px' } }, `${S.manifest.source.modality || 'CT'} - ${S.manifest.source.dataset || 'source not recorded'}`),
      h('div', { style: { display: 'flex', gap: '6px', flexWrap: 'wrap', margin: '8px 0' } }, ...[...new Set(S.manifest.structures.map((s) => s.review_status))].map(reviewChip), h('span', { class: 'chip', id: 'qcchip' }, 'QC...')),
      h('div', { class: 'toolbar-row' }, verSel,
        h('button', { class: 'btn sm primary', onclick: async () => { try { await api.setActive(caseId, S.version); toast('Case set as active in XR', 'ok'); } catch (e) { toast(e.message, 'bad'); } } }, 'Open in XR')),
      h('div', { class: 'toolbar-row' }, h('a', { class: 'btn sm', href: api.reportUrl(caseId, S.version, 'pdf'), target: '_blank', rel: 'noopener' }, 'Report PDF'),
        h('a', { class: 'btn sm ghost', href: api.reportUrl(caseId, S.version, 'json'), target: '_blank', rel: 'noopener' }, 'JSON'), h('a', { class: 'btn sm ghost', href: '#/' }, 'All cases')),
      S.manifest.research_only ? h('div', { class: 'banner warn small', style: { marginTop: '8px' } }, 'Research prototype, not for clinical use.') : null),
    h('div', { class: 'side-block' }, h('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center' } }, h('h3', {}, 'Layers'),
      h('div', { class: 'seg' }, ...[['all', 'All'], ['tumours', 'Tumours'], ['segments', 'Segments'], ['organ', 'Organ']].map(([k, t]) => h('button', { onclick: () => applyPreset(k), title: `Preset: ${t}` }, t)))), layersBox),
    h('div', { class: 'side-block' }, h('h3', {}, 'Display'), h('div', { class: 'toolbar-row' }, lodBtn),
      h('p', { class: 'small muted', style: { margin: '4px 0 0' } }, 'Click a structure in the 3D view to read its details. Scroll to zoom, drag to rotate, right-drag to pan.')),
    h('div', { class: 'side-block' }, h('h3', {}, 'XR sync'), sync,
      h('p', { class: 'small muted', style: { margin: '4px 0 0' } }, 'Layers, the cutting plane, the selected structure and the active plan are shared with the XR app for this case.')));

  // ------------------------------------------------------------------ stage: viewer, toolbars, readout
  const readout = h('div', { class: 'readout', hidden: true });
  const rulerNote = h('span', { class: 'small', style: { alignSelf: 'center', background: 'var(--surface)', padding: '4px 8px', borderRadius: '6px', border: '1px solid var(--border)' }, hidden: true });
  const tool = (label, title, onclick, id) => h('button', { class: 'btn sm', title, id, onclick }, label);
  const views = h('div', { class: 'group', role: 'group', 'aria-label': 'View' }, ...[['A', 'anterior', 'Anterior view'], ['P', 'posterior', 'Posterior view'], ['R', 'right', 'Patient right'], ['L', 'left', 'Patient left'], ['S', 'superior', 'From above'], ['I', 'inferior', 'From below']]
    .map(([t, v, title]) => h('button', { class: 'btn sm', title, onclick: () => viewer.setView(v) }, t)), h('button', { class: 'btn sm', title: 'Reset view', onclick: () => viewer.setView('anterior') }, 'Reset'));
  const toolsGroup = h('div', { class: 'group', role: 'group', 'aria-label': 'Tools' },
    tool('Cut', 'Cutting plane', () => setCutEnabled(!S.cut.enabled), 'btn-cut'),
    tool('Ruler', 'Point-to-point ruler (preview, not authoritative)', (e) => { const on = !e.currentTarget.classList.contains('active'); e.currentTarget.classList.toggle('active', on); viewer.setRuler(on); rulerNote.hidden = !on; rulerNote.textContent = on ? 'Click two points on the anatomy' : ''; }, 'btn-ruler'),
    tool('Radar', 'Closest tumour-vessel distances from the backend', (e) => { S.radarOn = !S.radarOn; e.currentTarget.classList.toggle('active', S.radarOn); drawRadar(); }, 'btn-radar'));
  const utilGroup = h('div', { class: 'group' }, tool('Screenshot', 'Save a PNG of the view', async () => {
    const blob = await viewer.screenshot(); const a = h('a', { href: URL.createObjectURL(blob), download: `${caseId}_v${S.version}.png` }); a.click(); URL.revokeObjectURL(a.href);
  }), tool('Fullscreen', 'Fullscreen 3D view', () => viewer.fullscreen()));
  stage.append(h('div', { class: 'vtool top' }, views, toolsGroup, rulerNote, h('span', { style: { flex: 1 } }), utilGroup), readout);

  viewer = new Viewer(stage, {
    onSelect: (id) => select(id, true),
    onMeasure: (mm) => { S.measure = mm; rulerNote.textContent = mm == null ? (viewer.rulerOn ? 'Click two points on the anatomy' : '') : `${mm.toFixed(1)} mm (preview, not saved)`; drawMeasureReadout(); },
  });

  async function load() {
    loading.hidden = false;
    const keep = {}; for (const id of S.manifest.structures.map((s) => s.id)) { const l = viewer.getLayer(id); if (l) keep[id] = l; }
    await viewer.loadTwin(S.manifest, (rel) => api.glbUrl(caseId, S.version, rel), { lod: S.lod, onProgress: (n, total, info) => {
      loading.querySelector('progress').max = total; loading.querySelector('progress').value = n; loading.querySelector('#loadmsg').textContent = `Loading ${info.label} (${n}/${total})`;
    } });
    for (const [id, l] of Object.entries(keep)) viewer.setLayer(id, l);
    loading.hidden = true; S.ready = true; drawLayers(); drawRadar(); applyCut(false);
  }

  // ------------------------------------------------------------------ selection
  function select(id, fromViewer = false) {
    S.selected = id; if (!fromViewer) viewer.select(id); else viewer.select(id);
    for (const n of side.querySelectorAll('.layer .name')) n.classList.toggle('selected', n.closest('.layer').dataset.id === id);
    drawReadout();
    if (!S.remote) bridge?.push({ selected_structure: id || '' });
  }
  function drawReadout() {
    const id = S.selected;
    if (!id) { readout.hidden = true; return; }
    const info = S.manifest.structures.find((s) => s.id === id), v = S.vol[id];
    const related = S.pairs.filter((m) => m.structures.includes(id)).sort((a, b) => a.value - b.value).slice(0, 4);
    clear(readout).append(
      h('div', { style: { display: 'flex', justifyContent: 'space-between', gap: '8px' } }, h('h3', {}, info.label), h('button', { class: 'btn ghost sm icon', 'aria-label': 'Close', onclick: () => select(null) }, '✕')),
      h('div', { style: { margin: '2px 0 6px', display: 'flex', gap: '6px' } }, h('span', { class: 'chip' }, TYPE_TITLES[info.type]?.replace(/s$/, '') || info.type), reviewChip(info.review_status)),
      v ? h('div', { class: 'row' }, h('span', { class: 'muted' }, 'Volume'), h('b', {}, fmt.ml(v.value))) : null,
      h('div', { class: 'row' }, h('span', { class: 'muted' }, 'Triangles'), h('span', {}, fmt.int(S.lod && info.triangle_count_lod1 ? info.triangle_count_lod1 : info.triangle_count))),
      ...related.map((m) => { const other = m.structures.find((x) => x !== id); return h('div', { class: 'row' }, h('span', { class: 'muted' }, `To ${labels[other] || other}`), h('b', {}, m.value === 0 ? 'contact' : fmt.mm(m.value))); }),
      info.reviewer ? h('div', { class: 'small muted', style: { marginTop: '4px' } }, `Reviewer: ${info.reviewer}`) : null);
    readout.hidden = false;
  }
  function drawMeasureReadout() { const el = right.querySelector('#rulerval'); if (el) el.textContent = S.measure == null ? '-' : `${S.measure.toFixed(1)} mm (preview)`; }

  // ------------------------------------------------------------------ radar
  function drawRadar() {
    if (!S.ready) return;
    viewer.setRadar(S.radarOn ? S.pairs : null, { withinMm: S.radarMm });
    viewer.showRadar(S.radarOn);
  }

  // ------------------------------------------------------------------ cut plane
  const axisOf = () => S.cut.custom ? S.cut.custom.normal : tilted(PRESETS[S.cut.preset], S.cut.t1, S.cut.t2);
  const baseOf = () => S.cut.custom ? S.cut.custom.base : viewer.centreLps();
  function planeLps() {
    const axis = axisOf();
    return { point_lps_mm: add(baseOf(), mul(axis, S.cut.offset)), normal_lps: S.cut.flip ? mul(axis, -1) : axis };
  }
  function applyCut(push = true) {
    if (!S.ready) return;
    const p = planeLps();
    viewer.setCut({ enabled: S.cut.enabled, point: p.point_lps_mm, normal: p.normal_lps });
    document.getElementById('btn-cut')?.classList.toggle('active', S.cut.enabled);
    const ext = viewer.extentAlong(axisOf()), shift = dot(add(baseOf(), mul(viewer.centreLps(), -1)), axisOf());
    const off = right.querySelector('#cutoffset');
    if (off) { off.min = Math.floor(ext.lo - shift - 10); off.max = Math.ceil(ext.hi - shift + 10); off.value = S.cut.offset; right.querySelector('#cutoffsetv').textContent = `${S.cut.offset.toFixed(1)} mm`; }
    if (push && !S.remote) bridge?.push({ cut: { enabled: S.cut.enabled, plane: p } });
    markStale();
  }
  function setCutEnabled(on) { S.cut.enabled = on; if (on) { const t = right.querySelector('[data-tab="resection"]'); t?.click(); } applyCut(); }
  function markStale() { S.stale = true; right.querySelector('#resresult')?.classList.add('stale'); const n = right.querySelector('#stalenote'); if (n) n.hidden = !S.results; }

  // ------------------------------------------------------------------ right: tabs
  const panel = h('div', { class: 'tabpanel' });
  const TABS = [['resection', 'Resection'], ['measure', 'Measurements'], ['plans', 'Plans'], ['quality', 'Quality'], ['review', 'Review'], ['audit', 'Audit']];
  const tabbar = h('div', { class: 'tabs', role: 'tablist' }, ...TABS.map(([k, t]) => h('button', { role: 'tab', 'data-tab': k, 'aria-selected': String(k === S.tab), onclick: () => showTab(k) }, t)));
  right.append(tabbar, panel);
  function showTab(k) {
    S.tab = k; for (const b of tabbar.children) b.setAttribute('aria-selected', String(b.dataset.tab === k));
    clear(panel);
    ({ resection: tabResection, measure: tabMeasure, plans: tabPlans, quality: tabQuality, review: tabReview, audit: tabAudit })[k]();
  }

  // ---- resection
  function tabResection() {
    const c = S.cut;
    const presetBtns = h('div', { class: 'seg', style: { flexWrap: 'wrap' } }, ...Object.keys(PRESETS).map((k) => h('button', { class: !c.custom && c.preset === k ? 'active' : '', onclick: () => { c.preset = k; c.custom = null; c.t1 = c.t2 = 0; c.offset = 0; showTab('resection'); applyCut(); } }, k)));
    const tilt = (key, label) => h('div', {}, h('label', { class: 'field' }, label, h('span', { class: 'hint', id: `${key}v` }, `${c[key]}°`)),
      h('input', { type: 'range', min: -60, max: 60, value: c[key], disabled: !!c.custom, oninput: (e) => { c[key] = Number(e.target.value); c.custom = null; right.querySelector(`#${key}v`).textContent = `${c[key]}°`; applyCut(); } }));
    clear(panel).append(
      !hasMasks ? h('div', { class: 'banner warn' }, 'This twin has no voxel masks (view only), so volumes cannot be computed. Rebuild the case to enable resection.') : null,
      h('div', { class: 'toolbar-row' }, h('label', { style: { display: 'flex', gap: '8px', alignItems: 'center', fontWeight: 600 } },
        h('input', { type: 'checkbox', checked: c.enabled, onchange: (e) => setCutEnabled(e.target.checked) }), 'Cutting plane'),
        h('button', { class: 'btn sm', onclick: () => { c.flip = !c.flip; showTab('resection'); applyCut(); } }, `Removed side: ${c.flip ? 'flipped' : 'default'} ⇆`)),
      h('p', { class: 'small muted', style: { margin: '2px 0 8px' } }, 'The cut is a visual preview. Volumes come from the backend, computed on the reviewed masks.'),
      h('h4', {}, 'Remove which side'), presetBtns,
      c.custom ? h('div', { class: 'banner info small', style: { margin: '8px 0' } }, 'Plane set by another client (XR). Move it with the position slider, or pick a side to reset.') : null,
      tilt('t1', 'Tilt (up/down)'), tilt('t2', 'Tilt (sideways)'),
      h('label', { class: 'field' }, 'Position', h('span', { class: 'hint', id: 'cutoffsetv' }, `${c.offset.toFixed(1)} mm`)),
      h('input', { id: 'cutoffset', type: 'range', step: 0.5, min: -100, max: 100, value: c.offset, oninput: (e) => { c.offset = Number(e.target.value); applyCut(); } }),
      h('div', { class: 'toolbar-row', style: { marginTop: '14px' } },
        h('button', { class: 'btn primary', disabled: !hasMasks, id: 'btn-compute', onclick: compute }, 'Compute volumes'),
        h('input', { type: 'text', id: 'planname', placeholder: 'Plan name', 'aria-label': 'Plan name', style: { flex: 1, minWidth: '120px' } }),
        h('button', { class: 'btn', disabled: !hasMasks, onclick: savePlan }, 'Save plan')),
      h('div', { id: 'stalenote', class: 'banner warn small', hidden: true, style: { marginBottom: '8px' } }, 'The plane moved: the numbers below belong to the previous position.'),
      h('div', { id: 'resresult' }));
    if (S.ready) applyCut(false);
    if (S.results) {
      drawResult(S.results, S.resultsNote);
      if (S.stale) { right.querySelector('#resresult').classList.add('stale'); right.querySelector('#stalenote').hidden = false; }
    }
  }
  async function compute() {
    const btn = right.querySelector('#btn-compute'); btn.disabled = true; btn.textContent = 'Computing...';
    try {
      const t0 = performance.now(); const r = await api.evaluate(caseId, S.version, [planeLps()]);
      S.results = r.results; S.resultsNote = `Computed by the backend in ${r.compute_ms.toFixed(0)} ms`; S.stale = false;
      drawResult(S.results, S.resultsNote);
      right.querySelector('#stalenote').hidden = true; right.querySelector('#resresult')?.classList.remove('stale');
    } catch (e) { toast(`Compute failed: ${e.message}`, 'bad'); }
    finally { btn.disabled = false; btn.textContent = 'Compute volumes'; }
  }
  function drawResult(r, note) {
    const box = right.querySelector('#resresult'); if (!box) return; clear(box);
    const segs = r.segments || [];
    box.append(
      h('div', { class: 'kpis' }, h('div', { class: 'kpi' }, h('b', {}, fmt.ml(r.resected_volume_ml)), h('span', {}, 'Removed')),
        h('div', { class: 'kpi' }, h('b', {}, fmt.ml(r.remnant_volume_ml)), h('span', {}, `Remnant (${fmt.pct(r.remnant_fraction)})`))),
      h('div', { class: 'bar', style: { margin: '10px 0' }, title: 'Remnant fraction' }, h('i', { style: { width: `${100 * r.remnant_fraction}%` } })),
      r.tumours?.length ? h('div', {}, h('h4', {}, 'Tumours'), h('table', { class: 'tbl' }, h('tbody', {}, ...r.tumours.map((t) =>
        h('tr', {}, h('td', {}, labels[t.structure] || t.structure),
          h('td', {}, h('span', { class: `chip ${t.status === 'removed' ? 'info' : t.status === 'kept' ? '' : 'warn'}` }, t.status === 'split by cut' ? `split ${Math.floor(t.fraction_resected * 100)}%` : t.status)),
          h('td', { class: 'num' }, t.margin_to_cut_mm != null ? `${t.margin_to_cut_mm.toFixed(1)} mm from cut` : ''))))) ) : null,
      r.transected_vessels?.length ? h('p', { class: 'small' }, h('b', {}, 'Cut crosses: '), r.transected_vessels.map((v) => labels[v.structure] || v.structure).join(', ')) : null,
      segs.length ? h('div', {}, h('h4', {}, 'Liver segments'), ...segs.map((s) => h('div', { style: { margin: '5px 0' } },
        h('div', { style: { display: 'flex', justifyContent: 'space-between' }, class: 'small' }, h('span', {}, labels[s.structure] || s.structure), h('span', { class: 'muted' }, `${fmt.pct(s.fraction_resected, 0)} of ${fmt.ml(s.volume_ml, 0)}`)),
        h('div', { class: 'bar' }, h('i', { style: { width: `${100 * s.fraction_resected}%`, background: 'var(--accent)' } }))))) : null,
      ...(r.warnings || []).map((w) => h('div', { class: 'banner warn small', style: { marginTop: '6px' } }, w)),
      h('div', { class: 'small muted', style: { marginTop: '8px' } }, `${note || ''}. ${r.method} v${r.method_version}.`));
  }
  async function savePlan() {
    const name = (right.querySelector('#planname').value || '').trim() || `Plan ${S.plans.length + 1}`;
    try {
      const doc = await api.savePlan(caseId, S.version, name, [planeLps()]);
      S.results = doc.results; S.resultsNote = `Saved as "${doc.name}" (revision ${doc.revision}), ${doc.compute_ms.toFixed(0)} ms`; S.stale = false;
      drawResult(S.results, S.resultsNote); right.querySelector('#stalenote').hidden = true; right.querySelector('#resresult').classList.remove('stale');
      toast(`Saved "${doc.name}"`, 'ok'); bridge?.push({ active_plan: { plan_id: doc.plan_id, revision: doc.revision } });
      S.plans = [];
    } catch (e) { toast(`Save failed: ${e.message}`, 'bad'); }
  }

  // ---- measurements
  function tabMeasure() {
    const vols = Object.values(S.vol).sort((a, b) => (STRUCT_ORDER[typeOf[a.structures[0]]] ?? 9) - (STRUCT_ORDER[typeOf[b.structures[0]]] ?? 9));
    const dists = [...S.pairs].sort((a, b) => a.value - b.value);
    clear(panel).append(
      h('div', { class: 'banner info small' }, 'Authoritative values computed by the backend (voxel volumes; surface distances). The ruler is a preview only.'),
      h('div', { class: 'toolbar-row' }, h('label', { style: { display: 'flex', gap: '8px', alignItems: 'center', fontWeight: 600 } }, h('input', { type: 'checkbox', checked: S.radarOn, onchange: (e) => { S.radarOn = e.target.checked; document.getElementById('btn-radar')?.classList.toggle('active', S.radarOn); drawRadar(); } }), 'Show closest distances in 3D'),
        h('label', { class: 'small muted' }, 'within ', h('input', { type: 'text', value: S.radarMm, style: { width: '48px', display: 'inline-block', padding: '3px 6px' }, 'aria-label': 'Radar distance filter in millimetres', onchange: (e) => { S.radarMm = Math.max(0, Number(e.target.value) || 10); drawRadar(); } }), ' mm')),
      h('div', { class: 'small', style: { margin: '6px 0 10px' } }, h('b', {}, 'Ruler: '), h('span', { id: 'rulerval' }, S.measure == null ? '-' : `${S.measure.toFixed(1)} mm (preview)`)),
      h('h4', {}, 'Volumes'),
      h('table', { class: 'tbl' }, h('tbody', {}, ...vols.map((m) => h('tr', { class: 'clickable', onclick: () => select(m.structures[0]) }, h('td', {}, labels[m.structures[0]]), h('td', { class: 'num' }, fmt.ml(m.value)))))),
      h('h4', { style: { marginTop: '14px' } }, 'Closest distances'),
      dists.length ? h('table', { class: 'tbl' }, h('tbody', {}, ...dists.slice(0, 40).map((m) => h('tr', {}, h('td', {}, `${labels[m.structures[0]]} → ${labels[m.structures[1]]}`),
        h('td', { class: 'num' }, m.value === 0 ? h('span', { class: 'chip warn', title: (m.warnings || []).join(' ') }, m.kind === 'surface_margin' ? 'at surface' : 'contact') : fmt.mm(m.value)))))) : h('p', { class: 'muted' }, 'No distance measurements for this twin.'),
      S.pairs[0] ? h('p', { class: 'small muted' }, `Method: ${S.pairs[0].method} v${S.pairs[0].method_version}`) : null);
  }

  // ---- plans
  async function tabPlans() {
    clear(panel).append(h('div', { class: 'muted' }, 'Loading plans...'));
    try {
      const [list, cmp] = await Promise.all([api.plans(caseId, S.version), api.compare(caseId, S.version)]);
      S.plans = list; clear(panel);
      if (!list.length) { panel.append(h('div', { class: 'empty' }, 'No saved plans yet. Use the Resection tab to compute a cut and save it.')); return; }
      panel.append(h('h4', {}, 'Saved plans'), h('table', { class: 'tbl' }, h('thead', {}, h('tr', {}, ...['Plan', 'Rev', 'Remnant', ''].map((t) => h('th', {}, t)))),
        h('tbody', {}, ...list.map((p) => h('tr', {}, h('td', {}, p.name), h('td', {}, `r${p.revision}`), h('td', { class: 'num' }, fmt.pct(p.remnant_fraction)),
          h('td', {}, h('button', { class: 'btn sm', onclick: () => loadPlan(p.plan_id) }, 'Show')))))));
      const ids = cmp.tumour_ids;
      panel.append(h('h4', { style: { marginTop: '16px' } }, 'Side-by-side comparison'),
        h('div', { class: 'tablewrap' }, h('table', { class: 'tbl' }, h('thead', {}, h('tr', {}, h('th', {}, ''), ...cmp.rows.map((r) => h('th', {}, `${r.name} r${r.revision}`)))),
          h('tbody', {},
            h('tr', {}, h('td', {}, 'Removed'), ...cmp.rows.map((r) => h('td', { class: 'num' }, fmt.ml(r.resected_volume_ml, 0)))),
            h('tr', {}, h('td', {}, 'Remnant'), ...cmp.rows.map((r) => h('td', { class: 'num' }, `${fmt.ml(r.remnant_volume_ml, 0)} (${fmt.pct(r.remnant_fraction, 0)})`))),
            ...ids.map((t) => h('tr', {}, h('td', {}, cmp.labels[t] || t), ...cmp.rows.map((r) => { const c = r.tumours[t]; return h('td', {}, !c ? '-' : c.status === 'split by cut' ? h('span', { class: 'chip warn' }, `split ${Math.floor(c.fraction_resected * 100)}%`) : c.status === 'removed' ? h('span', { class: 'chip info' }, c.margin_to_cut_mm != null ? `removed ${c.margin_to_cut_mm.toFixed(1)} mm` : 'removed') : h('span', { class: 'chip' }, 'kept')); }))),
            h('tr', {}, h('td', {}, 'Cut crosses'), ...cmp.rows.map((r) => h('td', { class: 'small' }, r.transected_vessels.map((v) => cmp.labels[v] || v).join(', ') || '-')))))),
        h('p', { class: 'small muted' }, 'Latest revision of each plan, in order of creation. No preference is implied.'));
    } catch (e) { clear(panel).append(h('div', { class: 'banner danger' }, e.message)); }
  }
  async function loadPlan(planId, fromRemote = false) {
    try {
      const revs = await api.planRevisions(caseId, S.version, planId), p = revs[revs.length - 1], pl = p.planes[0];
      const n = unit(pl.normal_lps), c = viewer.centreLps();
      const off = dot(add(pl.point_lps_mm, mul(c, -1)), n);
      Object.assign(S.cut, { enabled: true, custom: { base: add(pl.point_lps_mm, mul(n, -off)), normal: n }, offset: off, flip: false, t1: 0, t2: 0 });
      applyCut(!fromRemote); S.results = p.results; S.resultsNote = `Saved plan "${p.name}", revision ${p.revision}`; S.stale = false;
      showTab('resection'); right.querySelector('#stalenote').hidden = true; right.querySelector('#resresult').classList.remove('stale');
      if (!fromRemote) bridge?.push({ active_plan: { plan_id: p.plan_id, revision: p.revision } });
    } catch (e) { toast(`Could not load plan: ${e.message}`, 'bad'); }
  }

  // ---- quality
  async function tabQuality() {
    clear(panel).append(h('div', { class: 'muted' }, 'Running quality checks (the first run on a case can take a few seconds)...'));
    try {
      const q = S.qc || (S.qc = await api.qc(caseId, S.version)); clear(panel);
      document.getElementById('qcchip')?.replaceWith(Object.assign(qcChip(q.overall_status), { id: 'qcchip' }));
      panel.append(h('div', { class: `banner ${q.overall_status === 'PASS' ? 'ok' : q.overall_status === 'FAIL' ? 'danger' : 'warn'}` },
        h('b', {}, `Overall: ${q.overall_status}. `), `${q.review_points} of ${q.max_points} provisional review points. ${q.notice}`));
      for (const c of q.categories) panel.append(h('details', { class: 'obs', open: c.status !== 'PASS' }, h('summary', {}, `${c.name[0].toUpperCase()}${c.name.slice(1)} `, h('span', { class: `chip ${c.status === 'PASS' ? 'ok' : c.status === 'FAIL' ? 'danger' : c.status === 'REVIEW' ? 'warn' : ''}` }, c.status), h('span', { class: 'small muted' }, ` ${c.review_points}/${c.weight}`)),
        h('div', { class: 'inner' }, h('ul', { class: 'flat' }, ...c.findings.map((f) => h('li', {}, f))), c.evidence.length ? h('div', { class: 'ev' }, c.evidence.join(' ')) : null)));
      if (q.label_consistency?.length) panel.append(h('h4', { style: { margin: '12px 0 6px' } }, 'Label consistency'), h('table', { class: 'tbl' }, h('thead', {}, h('tr', {}, ...['Structure', 'Inside liver', 'Pieces'].map((t) => h('th', {}, t)))),
        h('tbody', {}, ...q.label_consistency.map((r) => h('tr', {}, h('td', {}, labels[r.structure] || r.structure), h('td', {}, fmt.pct(r.fraction_inside_liver)), h('td', {}, r.components))))));
      panel.append(h('h4', { style: { margin: '12px 0 6px' } }, 'Not assessed'), h('ul', { class: 'flat small' }, ...q.not_assessed.map((t) => h('li', {}, t))));
    } catch (e) { clear(panel).append(h('div', { class: 'banner danger' }, e.message)); }
  }

  // ---- review
  async function tabReview() {
    clear(panel).append(h('div', { class: 'muted' }, 'Generating review...'));
    try {
      const r = await api.review(caseId, S.version); clear(panel);
      panel.append(h('div', { class: 'banner info' }, r.case_summary), h('p', { class: 'small muted' }, 'Generated by deterministic rules from stored values. No external AI service is used.'),
        h('h4', {}, 'Observations'), ...r.observations.map((o) => h('details', { class: 'obs' }, h('summary', {}, o.topic), h('div', { class: 'inner' }, o.observation, h('div', { class: 'ev' }, `Evidence: ${o.evidence}`), h('div', { class: 'ev' }, `Uncertainty: ${o.uncertainty}`)))),
        h('h4', { style: { margin: '12px 0 6px' } }, `Items to verify (${r.items_to_verify.length})`), r.items_to_verify.length ? h('ul', { class: 'flat' }, ...r.items_to_verify.map((i) => h('li', {}, i))) : h('p', { class: 'muted' }, 'Nothing flagged.'),
        h('h4', { style: { margin: '12px 0 6px' } }, 'Limitations'), h('ul', { class: 'flat small' }, ...r.limitations.map((l) => h('li', {}, l))));
    } catch (e) { clear(panel).append(h('div', { class: 'banner danger' }, e.message)); }
  }

  // ---- audit
  async function tabAudit() {
    clear(panel).append(h('div', { class: 'muted' }, 'Loading audit log...'));
    try {
      const a = await api.audit(caseId); clear(panel);
      panel.append(h('div', { class: `banner ${a.intact ? 'ok' : 'danger'}` }, `Integrity: ${a.check}`),
        a.entries.length ? h('div', { class: 'tablewrap' }, h('table', { class: 'tbl', style: { marginTop: '10px' } }, h('thead', {}, h('tr', {}, ...['#', 'When (UTC)', 'Who', 'Action', 'Twin'].map((t) => h('th', {}, t)))),
          h('tbody', {}, ...[...a.entries].reverse().map((e) => h('tr', {}, h('td', {}, e.seq), h('td', { class: 'small' }, fmt.when(e.at)), h('td', {}, e.actor), h('td', {}, e.action.replace(/_/g, ' ')), h('td', {}, e.twin_version ? `v${e.twin_version}` : '-')))))) : h('p', { class: 'muted' }, 'No audit entries yet.'));
    } catch (e) { clear(panel).append(h('div', { class: 'banner danger' }, e.message)); }
  }

  // ------------------------------------------------------------------ bridge from XR
  function applyRemote(st) {
    if (!S.ready && !st.initial) return;
    S.remote = true;
    try {
      if (st.twin_version && st.twin_version !== S.version && versions.some((v) => v.twin_version === st.twin_version)) { location.hash = `#/case/${encodeURIComponent(caseId)}/${st.twin_version}`; return; }
      for (const [id, l] of Object.entries(st.layers || {})) viewer.setLayer(id, l);
      if (Object.keys(st.layers || {}).length) drawLayers();
      if (st.selected_structure !== undefined && st.selected_structure !== S.selected) select(st.selected_structure || null);
      const pl = st.cut?.plane;
      if (pl) {
        const n = unit(pl.normal_lps), c = viewer.centreLps(), off = dot(add(pl.point_lps_mm, mul(c, -1)), n);
        Object.assign(S.cut, { enabled: !!st.cut.enabled, custom: { base: add(pl.point_lps_mm, mul(n, -off)), normal: n }, offset: off, flip: false, t1: 0, t2: 0 });
        applyCut(false); if (S.tab === 'resection') showTab('resection');
      } else if (st.cut && st.cut.enabled !== S.cut.enabled) { S.cut.enabled = !!st.cut.enabled; applyCut(false); }
      if (st.active_plan) loadPlan(st.active_plan.plan_id, true);
    } finally { S.remote = false; }
  }

  // ------------------------------------------------------------------ start
  drawLayers(); showTab('resection');
  bridge = new Bridge(caseId, { onStatus: setSync, onRemote: (st, o) => applyRemote({ ...st, initial: o.initial }) });
  try { await load(); } catch (e) { loading.textContent = `Could not load the 3D models: ${e.message}`; }
  if (!disposed) { await bridge.start(); api.qc(caseId, S.version).then((q) => { S.qc = q; document.getElementById('qcchip')?.replaceWith(Object.assign(qcChip(q.overall_status), { id: 'qcchip' })); }).catch(() => {}); }

  return () => { disposed = true; bridge?.stop(); viewer?.dispose(); root.classList.remove('wide'); };
}
