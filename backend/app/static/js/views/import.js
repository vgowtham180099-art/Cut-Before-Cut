import { api } from '../api.js';
import { h, clear, fmt, user, toast } from '../util.js';

const STAGES = ['queued', 'unpacking CT', 'unpacking masks', 'validating and building twin', 'done'];

function dropzone(name, title, hint, accept) {
  const input = h('input', { type: 'file', name, accept, required: true, class: 'sr-only', id: `f_${name}` });
  const fname = h('div', { class: 'fname muted' }, 'No file chosen');
  const box = h('label', { class: 'drop', for: `f_${name}` }, h('div', {}, h('b', {}, title)), h('div', { class: 'muted small' }, hint), fname, input);
  input.addEventListener('change', () => { fname.textContent = input.files[0] ? `${input.files[0].name} (${(input.files[0].size / 1048576).toFixed(1)} MB)` : 'No file chosen'; });
  for (const ev of ['dragenter', 'dragover']) box.addEventListener(ev, (e) => { e.preventDefault(); box.classList.add('over'); });
  for (const ev of ['dragleave', 'drop']) box.addEventListener(ev, (e) => { e.preventDefault(); box.classList.remove('over'); });
  box.addEventListener('drop', (e) => { if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; input.dispatchEvent(new Event('change')); } });
  return box;
}

export async function renderImport(root) {
  clear(root);
  const status = h('div', { class: 'small', style: { marginTop: '12px' } });
  const steps = h('div', { class: 'steps', hidden: true });
  const log = h('pre', { class: 'log', hidden: true });
  const bar = h('progress', { max: 100, value: 0, hidden: true });
  const submit = h('button', { class: 'btn primary', type: 'submit' }, 'Upload and build twin');
  const jobs = h('tbody');

  const form = h('form', { class: 'body' },
    h('label', { class: 'field' }, 'Case ID', h('span', { class: 'hint' }, 'letters, digits, _ or -; never a patient name')),
    h('input', { type: 'text', name: 'case_id', required: true, pattern: '[A-Za-z0-9_\\-]{1,48}', placeholder: 'e.g. ircadb_04_upload', autocomplete: 'off' }),
    h('div', { style: { height: '12px' } }),
    dropzone('ct', 'CT scan', '.zip of one DICOM series, or .nii / .nii.gz / .nrrd / .mha', '.zip,.nii,.gz,.nrrd,.mha'),
    h('div', { style: { height: '10px' } }),
    dropzone('masks', 'Structure masks', '.zip with liver.nii.gz, tumor_01.nii.gz, portal_vein..., liver_segment_1..8 or a 3D-IRCADb MASKS_DICOM folder. A liver mask is required.', '.zip'),
    h('label', { class: 'field' }, 'Mask review status'),
    h('select', { name: 'review_status' },
      h('option', { value: 'in_review', selected: true }, 'In review (not yet confirmed)'),
      h('option', { value: 'reviewed' }, 'Reviewed by a qualified reviewer'),
      h('option', { value: 'ai_unreviewed' }, 'AI-generated, unreviewed')),
    h('label', { class: 'field' }, 'Reviewer / uploader', h('span', { class: 'hint' }, 'recorded in the audit log')),
    h('input', { type: 'text', name: 'reviewer', value: user.get(), placeholder: 'your name or role' }),
    h('label', { class: 'field' }, 'Dataset / source', h('span', { class: 'hint' }, 'optional')),
    h('input', { type: 'text', name: 'dataset', placeholder: 'e.g. 3D-IRCADb-01' }),
    h('div', { style: { marginTop: '16px' } }, submit), bar, status, steps, log);

  root.append(
    h('div', { class: 'page-head' }, h('div', {}, h('h1', {}, 'Import a scan'),
      h('p', {}, 'Upload a CT and its structure masks. The twin builds in the background, is checked for quality, and then appears under Cases and in the XR app.'))),
    h('div', { class: 'banner warn', style: { marginBottom: '16px' } },
      h('b', {}, 'Use de-identified or public data only. '), 'This prototype has no login or access control. Raw uploads are deleted after the build; only their SHA-256 checksums are kept in the audit log.'),
    h('div', { class: 'grid cols-2' },
      h('section', { class: 'card' }, h('header', {}, h('h2', {}, 'New case')), form),
      h('section', { class: 'card' }, h('header', {}, h('h2', {}, 'Recent imports')),
        h('div', { class: 'tablewrap' }, h('table', { class: 'tbl' }, h('thead', {}, h('tr', {}, ...['Case', 'Status', 'Started (UTC)', 'Result'].map((t) => h('th', {}, t)))), jobs)))));

  const drawJobs = async () => {
    try {
      const rows = await api.imports();
      clear(jobs);
      if (!rows.length) jobs.append(h('tr', {}, h('td', { colspan: 4, class: 'muted' }, 'No imports yet.')));
      for (const j of rows) {
        const kind = j.status === 'done' ? 'ok' : j.status === 'failed' ? 'danger' : 'info';
        jobs.append(h('tr', {}, h('td', {}, j.case_id), h('td', {}, h('span', { class: `chip ${kind}` }, j.status === 'running' ? j.stage : j.status)),
          h('td', { class: 'small' }, fmt.when(j.created_at)),
          h('td', { class: 'small' }, j.result ? h('a', { href: `#/case/${encodeURIComponent(j.result.case_id)}/${j.result.twin_version}` }, `v${j.result.twin_version}, ${j.result.structures} structures`) : (j.error || ''))));
      }
    } catch { /* keep previous rows */ }
  };
  drawJobs();

  const poll = (jobId) => {
    const t = setInterval(async () => {
      if (!document.body.contains(form)) { clearInterval(t); return; }
      try {
        const j = await api.importJob(jobId);
        const idx = Math.max(0, STAGES.indexOf(j.stage));
        clear(steps).append(...STAGES.slice(0, 4).map((s, i) => h('span', { class: `step ${j.status === 'done' || i < idx ? 'done' : i === idx ? 'now' : ''}` }, s)));
        steps.hidden = false; log.hidden = false; log.textContent = j.log.join('\n'); log.scrollTop = log.scrollHeight;
        status.textContent = j.status === 'running' ? `Building: ${j.stage}...` : j.status === 'queued' ? 'Queued...' : '';
        if (j.status === 'done' || j.status === 'failed') {
          clearInterval(t); submit.disabled = false; drawJobs();
          if (j.status === 'done') {
            clear(status).append(h('span', { class: 'chip ok' }, 'Twin ready'), ' ', h('a', { href: `#/case/${encodeURIComponent(j.result.case_id)}/${j.result.twin_version}` }, `Open ${j.result.case_id} v${j.result.twin_version}`),
              j.warnings.length ? h('div', { class: 'banner warn', style: { marginTop: '8px' } }, `Warnings: ${j.warnings.join('; ')}`) : null);
          } else clear(status).append(h('div', { class: 'banner danger' }, `Import failed: ${j.error}`));
        }
      } catch { /* retry on next tick */ }
    }, 1500);
  };

  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const data = new FormData(form);
    if (data.get('reviewer')) user.set(String(data.get('reviewer')));
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/imports');
    xhr.setRequestHeader('X-CBYC-User', user.header());
    submit.disabled = true; bar.hidden = false; bar.value = 0; log.hidden = true; steps.hidden = true; status.textContent = 'Uploading...';
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) bar.value = (100 * e.loaded) / e.total; };
    xhr.onload = () => {
      bar.hidden = true;
      if (xhr.status === 202) { const job = JSON.parse(xhr.responseText); status.textContent = 'Uploaded. Building twin...'; drawJobs(); poll(job.job_id); }
      else {
        let msg = xhr.responseText; try { const d = JSON.parse(xhr.responseText).detail; msg = typeof d === 'string' ? d : JSON.stringify(d); } catch { /* raw text */ }
        clear(status).append(h('div', { class: 'banner danger' }, `Upload rejected: ${msg}`)); submit.disabled = false;
      }
    };
    xhr.onerror = () => { bar.hidden = true; clear(status).append(h('div', { class: 'banner danger' }, 'Upload failed: backend not reachable.')); submit.disabled = false; };
    xhr.send(data);
  });
}
