import { api } from './api.js';
import { $, h, clear, user } from './util.js';
import { renderCases } from './views/cases.js';
import { renderImport } from './views/import.js';
import { renderWorkspace } from './views/workspace.js';

const main = $('#view');
let cleanup = null;

function shell() {
  const nameInput = h('input', { type: 'text', value: user.get(), placeholder: 'Your name', 'aria-label': 'Your name (recorded in the audit log)', onchange: (e) => user.set(e.target.value.trim()) });
  const conn = h('span', { class: 'conn', id: 'conn' }, h('span', { class: 'dot' }), h('span', {}, 'Backend'));
  $('#topbar').append(
    h('div', { class: 'brand' }, h('span', { class: 'logo', 'aria-hidden': 'true' }, '✚'), 'Cut Before You Cut'),
    h('nav', { class: 'nav', 'aria-label': 'Main' }, h('a', { href: '#/', 'data-nav': 'cases' }, 'Cases'), h('a', { href: '#/import', 'data-nav': 'import' }, 'Import scan')),
    h('span', { class: 'spacer' }),
    h('span', { class: 'pill', title: 'Outputs are not clinically validated' }, 'Research prototype, not for clinical use'),
    conn, h('label', { class: 'user-box' }, 'User', nameInput));
  const ping = async () => {
    try { await api.health(); conn.firstChild.className = 'dot ok'; conn.lastChild.textContent = 'Backend online'; }
    catch { conn.firstChild.className = 'dot bad'; conn.lastChild.textContent = 'Backend offline'; }
  };
  ping(); setInterval(ping, 5000);
}

async function route() {
  if (cleanup) { try { cleanup(); } catch { /* view already gone */ } cleanup = null; }
  const parts = location.hash.replace(/^#\/?/, '').split('/').filter(Boolean).map(decodeURIComponent);
  const view = parts[0] || 'cases';
  for (const a of document.querySelectorAll('.nav a')) a.setAttribute('aria-current', a.dataset.nav === (view === 'case' ? 'cases' : view) ? 'page' : 'false');
  main.className = '';
  document.title = view === 'case' ? `${parts[1]} - Cut Before You Cut` : view === 'import' ? 'Import scan - Cut Before You Cut' : 'Cases - Cut Before You Cut';
  clear(main);
  if (view === 'case' && parts[1]) { main.className = 'wide'; cleanup = await renderWorkspace(main, parts[1], parts[2]); }
  else if (view === 'import') await renderImport(main);
  else await renderCases(main);
}

shell();
window.addEventListener('hashchange', route);
route();
