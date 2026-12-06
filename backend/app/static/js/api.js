import { user } from './util.js';

async function request(method, path, body) {
  const opts = { method, headers: { 'X-CBYC-User': user.header() } };
  if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  const res = await fetch(path, opts);
  if (!res.ok) {
    let detail = res.statusText;
    try { const j = await res.json(); detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail); } catch { /* not json */ }
    const err = new Error(`${res.status}: ${detail}`);
    err.status = res.status;
    throw err;
  }
  return res.status === 204 ? null : res.json();
}

const enc = encodeURIComponent;
export const api = {
  health: () => request('GET', '/health'),
  cases: () => request('GET', '/cases/summary'),
  manifest: (c, v) => request('GET', `/cases/${enc(c)}/twins/${v}/manifest`),
  measurements: (c, v) => request('GET', `/cases/${enc(c)}/twins/${v}/files/measurements.json`),
  versions: (c) => request('GET', `/cases/${enc(c)}/twins`),
  qc: (c, v) => request('GET', `/cases/${enc(c)}/twins/${v}/qc`),
  review: (c, v) => request('GET', `/cases/${enc(c)}/twins/${v}/review`),
  evaluate: (c, v, planes) => request('POST', `/cases/${enc(c)}/twins/${v}/evaluate`, { planes }),
  savePlan: (c, v, name, planes, notes) => request('POST', `/cases/${enc(c)}/twins/${v}/plans`, { name, planes, notes: notes || undefined, author: user.header() }),
  plans: (c, v) => request('GET', `/cases/${enc(c)}/twins/${v}/plans`),
  planRevisions: (c, v, id) => request('GET', `/cases/${enc(c)}/twins/${v}/plans/${enc(id)}`),
  compare: (c, v) => request('GET', `/cases/${enc(c)}/twins/${v}/compare`),
  audit: (c) => request('GET', `/cases/${enc(c)}/audit`),
  workspace: (c, since) => request('GET', `/cases/${enc(c)}/workspace${since !== undefined ? `?since=${since}` : ''}`),
  putWorkspace: (c, patch) => request('PUT', `/cases/${enc(c)}/workspace`, { client: 'Portal', ...patch }),
  active: (since) => request('GET', `/active-case${since !== undefined ? `?since=${since}` : ''}`),
  setActive: (c, v) => request('PUT', '/active-case', { case_id: c, twin_version: v, client: 'Portal' }),
  imports: () => request('GET', '/imports'),
  importJob: (id) => request('GET', `/imports/${id}`),
  glbUrl: (c, v, rel) => `/cases/${enc(c)}/twins/${v}/files/${rel}`,
  reportUrl: (c, v, fmtName) => `/cases/${enc(c)}/twins/${v}/report.${fmtName}`,
};
