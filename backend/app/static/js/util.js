// Small helpers shared by the portal views. No framework: plain DOM, with text always inserted as text (never HTML).

// Node.append(null) would insert the text "null". This page builds UI with conditional children everywhere
// (cond ? node : null), so make append/prepend skip null, undefined and false, like h() does.
for (const method of ['append', 'prepend']) {
  const native = Element.prototype[method];
  Element.prototype[method] = function (...nodes) { return native.apply(this, nodes.filter((n) => n !== null && n !== undefined && n !== false)); };
}

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

/** Tiny hyperscript: h('div', {class:'x', onclick: fn}, 'text', childNode, ...) */
export function h(tag, attrs = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') node.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(node.style, v);
    else if (k.startsWith('on') && typeof v === 'function') node.addEventListener(k.slice(2), v);
    else if (k === 'dataset') Object.assign(node.dataset, v);
    else if (v === true) node.setAttribute(k, '');
    else node.setAttribute(k, String(v));
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

export function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }

export const fmt = {
  ml: (v, d = 1) => (v === null || v === undefined ? '-' : `${Number(v).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d })} mL`),
  mm: (v, d = 1) => (v === null || v === undefined ? '-' : `${Number(v).toFixed(d)} mm`),
  pct: (v, d = 1) => (v === null || v === undefined ? '-' : `${(100 * Number(v)).toFixed(d)}%`),
  int: (v) => (v === null || v === undefined ? '-' : Number(v).toLocaleString()),
  when: (iso) => (iso ? iso.replace('T', ' ').replace('Z', ' UTC') : '-'),
};

const USER_KEY = 'cbyc.user';
export const user = {
  get() { try { return localStorage.getItem(USER_KEY) || ''; } catch { return ''; } },
  set(v) { try { localStorage.setItem(USER_KEY, v); } catch { /* storage may be blocked */ } },
  header() { return this.get().trim() || 'portal-user'; },
};

export function toast(message, kind = '') {
  let box = $('#toasts');
  if (!box) { box = h('div', { id: 'toasts', role: 'status', 'aria-live': 'polite' }); document.body.append(box); }
  const t = h('div', { class: `toast ${kind}` }, message);
  box.append(t);
  setTimeout(() => t.remove(), kind === 'bad' ? 7000 : 3500);
}

export function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

export const STRUCT_ORDER = { organ: 0, segment: 1, tumor: 2, vessel: 3, other: 4 };
export const TYPE_TITLES = { organ: 'Organs', segment: 'Liver segments', tumor: 'Tumours', vessel: 'Vessels', other: 'Other' };

export function reviewChip(status) {
  const map = { reviewed: ['ok', 'Reviewed'], in_review: ['warn', 'In review'], ai_unreviewed: ['danger', 'AI, unreviewed'], rejected: ['danger', 'Rejected'] };
  const [kind, text] = map[status] || ['', status || 'unknown'];
  return h('span', { class: `chip ${kind}` }, text);
}

export function qcChip(status) {
  if (!status) return h('span', { class: 'chip' }, 'QC not run');
  const map = { PASS: ['ok', 'QC pass'], REVIEW: ['warn', 'QC review'], FAIL: ['danger', 'QC fail'], INSUFFICIENT_DATA: ['', 'QC partial'] };
  const [kind, text] = map[status] || ['', status];
  return h('span', { class: `chip ${kind}` }, text);
}
