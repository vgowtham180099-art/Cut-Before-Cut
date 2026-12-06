// Portal <-> XR bridge client. Polls the shared workspace and pushes local changes; the backend ignores identical
// writes, so the two clients cannot echo each other forever.
import { api } from './api.js';

export class Bridge {
  constructor(caseId, { onRemote, onStatus } = {}) {
    this.caseId = caseId; this.onRemote = onRemote; this.onStatus = onStatus;
    this.rev = 0; this.pending = {}; this.timer = null; this.poller = null; this.stopped = false; this.last = null;
  }
  async start() {
    try {
      const st = await api.workspace(this.caseId);
      this.rev = st.revision; this.last = st; this._status(st);
      this.onRemote?.(st, { initial: true });
    } catch (e) { this.onStatus?.({ ok: false, text: 'Workspace not reachable' }); }
    this.poller = setInterval(() => this._poll(), 1500);
  }
  async _poll() {
    if (this.stopped) return;
    try {
      const st = await api.workspace(this.caseId, this.rev);
      if (st.changed) {
        this.rev = st.revision; this.last = st; this._status(st);
        if (st.updated_by && st.updated_by !== 'Portal') this.onRemote?.(st, { initial: false });
      }
    } catch { this.onStatus?.({ ok: false, text: 'Workspace not reachable' }); }
  }
  push(patch) {
    for (const [k, v] of Object.entries(patch)) {
      if (k === 'layers') this.pending.layers = { ...(this.pending.layers || {}), ...Object.fromEntries(Object.entries(v).map(([id, l]) => [id, { ...(this.pending.layers?.[id] || {}), ...l }])) };
      else if (k === 'cut') this.pending.cut = { ...(this.pending.cut || {}), ...v };
      else this.pending[k] = v;
    }
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this._flush(), 250);
  }
  async _flush() {
    const patch = this.pending; this.pending = {};
    if (!Object.keys(patch).length || this.stopped) return;
    try { const st = await api.putWorkspace(this.caseId, patch); this.rev = st.revision; this.last = st; this._status(st); }
    catch (e) { this.onStatus?.({ ok: false, text: `Sync failed: ${e.message}` }); }
  }
  _status(st) {
    const who = st.updated_by ? `last change by ${st.updated_by}${st.updated_at ? ` at ${st.updated_at.slice(11, 19)} UTC` : ''}` : 'no changes yet';
    this.onStatus?.({ ok: true, text: `Shared workspace r${st.revision}: ${who}` });
  }
  stop() { this.stopped = true; clearInterval(this.poller); clearTimeout(this.timer); }
}
