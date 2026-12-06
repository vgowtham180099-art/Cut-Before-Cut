import { api } from '../api.js';
import { h, clear, fmt, reviewChip, qcChip, toast } from '../util.js';

export async function renderCases(root) {
  clear(root);
  const search = h('input', { type: 'search', placeholder: 'Search cases', 'aria-label': 'Search cases', style: { width: '240px' } });
  const grid = h('div', { class: 'grid cols-3' }, h('div', { class: 'empty' }, 'Loading cases...'));
  root.append(
    h('div', { class: 'page-head' },
      h('div', {}, h('h1', {}, 'Cases'), h('p', {}, 'Patient-specific liver twins. Open one to inspect, measure and rehearse a resection; the same case opens in the XR app.')),
      h('div', { class: 'toolbar-row' }, search, h('a', { class: 'btn primary', href: '#/import' }, 'Import scan'))),
    h('div', { class: 'banner warn', style: { marginBottom: '16px' } },
      h('b', {}, 'Research prototype, not for clinical use. '), 'Outputs have not been clinically validated and require review by qualified clinicians.'),
    grid);

  let cases = [];
  try { cases = await api.cases(); } catch (e) { clear(grid).append(h('div', { class: 'banner danger' }, `Could not load cases: ${e.message}`)); return; }

  const draw = () => {
    const q = search.value.trim().toLowerCase();
    const list = cases.filter((c) => !q || c.case_id.toLowerCase().includes(q) || (c.dataset || '').toLowerCase().includes(q));
    clear(grid);
    if (!list.length) { grid.append(h('div', { class: 'empty card', style: { gridColumn: '1 / -1' } }, cases.length ? 'No cases match your search.' : 'No cases yet. Import a scan to create the first twin.')); return; }
    for (const c of list) {
      const href = `#/case/${encodeURIComponent(c.case_id)}/${c.twin_version}`;
      grid.append(h('article', { class: 'card' },
        h('header', {}, h('div', {}, h('h3', {}, c.case_id), h('div', { class: 'muted small' }, c.dataset || 'source not recorded')),
          h('span', { class: 'chip info' }, `Twin v${c.twin_version}`)),
        h('div', { class: 'body' },
          h('div', { style: { display: 'flex', gap: '6px', flexWrap: 'wrap' } },
            ...c.review_status.map(reviewChip), qcChip(c.qc_status),
            c.has_masks ? null : h('span', { class: 'chip warn' }, 'View only')),
          h('div', { class: 'stat-row' },
            h('div', { class: 'stat' }, h('b', {}, c.structures), h('span', {}, 'structures')),
            h('div', { class: 'stat' }, h('b', {}, c.tumours), h('span', {}, 'tumours')),
            h('div', { class: 'stat' }, h('b', {}, c.segments || 0), h('span', {}, 'segments')),
            h('div', { class: 'stat' }, h('b', {}, c.plans), h('span', {}, 'plans'))),
          h('div', { class: 'toolbar-row', style: { marginTop: '14px' } },
            h('a', { class: 'btn primary sm', href }, 'Open workspace'),
            h('button', { class: 'btn sm', title: 'Make this case the one open in the XR app', onclick: async () => {
              try { await api.setActive(c.case_id, c.twin_version); toast(`${c.case_id} v${c.twin_version} is now the active case for XR`, 'ok'); }
              catch (e) { toast(`Could not set the active case: ${e.message}`, 'bad'); }
            } }, 'Open in XR'),
            h('a', { class: 'btn ghost sm', href: api.reportUrl(c.case_id, c.twin_version, 'pdf'), target: '_blank', rel: 'noopener' }, 'Report PDF')))));
    }
  };
  search.addEventListener('input', draw);
  draw();
}
