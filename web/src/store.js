/* Workspace store. Every piece of user data belongs to a tenant (workspace).
   - Local tenant "device": localStorage, used when signed out or when accounts are not enabled.
   - Cloud tenants: Firestore tenants/{tenantId}/..., loaded lazily from cloud.js only when /firebase-config.json exists. */
const KEY = t => `afs:v2:${t}`;
const listeners = new Set();
let cloudMod = null, cfg = null, wcfg = null;  // wcfg: Pro waitlist flag (default OFF; needs waitlist:true + a real Firebase project)
const st = { tenant: 'device', user: null, role: 'owner', tenants: [], brand: null, data: null, compare: [], last: [] };
const empty = () => ({ watch: [], screens: [], prefs: {} });
function readLocal(t) { try { const d = JSON.parse(localStorage.getItem(KEY(t)) || 'null'); return d && Array.isArray(d.watch) ? { ...empty(), ...d } : empty(); } catch { return empty(); } }
function writeLocal() { if (st.tenant === 'device') try { localStorage.setItem(KEY('device'), JSON.stringify(st.data)); } catch { /* storage full or disabled */ } }
const emit = () => listeners.forEach(f => f());
const okCik = c => /^\d{10}$/.test(c);

export const store = {
  async init() {
    st.data = readLocal('device');
    try { st.compare = JSON.parse(sessionStorage.getItem('afs:cmp') || '[]').filter(okCik).slice(0, 4); } catch { st.compare = []; }
    try { st.last = JSON.parse(sessionStorage.getItem('afs:last') || '[]'); } catch { st.last = []; }
    try {
      const r = await fetch('/firebase-config.json', { cache: 'no-cache' });
      if (r.ok && (r.headers.get('content-type') || '').includes('json')) { const c = await r.json(); if (c && c.apiKey && c.projectId) { wcfg = c.waitlist === true ? c : null; if (c.accounts !== false) cfg = c; } }
    } catch { /* offline or not configured */ }
    if (cfg) {
      cloudMod = await import('./cloud.js');
      await cloudMod.start(cfg, async (user, ctx) => {
        st.user = user;
        if (user && ctx) { Object.assign(st, { tenant: ctx.tenantId, role: ctx.role, tenants: ctx.tenants, brand: ctx.brand, data: { ...empty(), ...ctx.data } }); }
        else { Object.assign(st, { tenant: 'device', role: 'owner', tenants: [], brand: null, data: readLocal('device') }); }
        emit();
      });
    }
  },
  onChange(f) { listeners.add(f); },
  waitlistOn: () => !!wcfg,
  async joinWaitlist(email, source) { if (!wcfg) return 'off'; const m = await import('./waitlist.js'); return m.join(wcfg, email, source); },
  cloudAvailable: () => !!cfg, cloud: () => st.tenant !== 'device', user: () => st.user, role: () => st.role,
  tenantId: () => st.tenant, workspaces: () => st.tenants, brand: () => st.brand,
  workspaceName: () => st.tenant === 'device' ? 'this device' : (st.tenants.find(t => t.id === st.tenant)?.name || 'your workspace'),
  canWrite: () => st.tenant === 'device' || ['owner', 'admin', 'analyst'].includes(st.role),
  get(k) { return st.data.prefs[k]; },
  set(k, v) { st.data.prefs[k] = v; writeLocal(); cloudMod?.savePrefs(st.tenant, st.data.prefs); },
  watch: () => st.data.watch.slice(),
  inWatch: c => st.data.watch.includes(c),
  toggleWatch(c) {
    if (!okCik(c) || !store.canWrite()) return store.inWatch(c);
    const on = !st.data.watch.includes(c); st.data.watch = on ? [c, ...st.data.watch].slice(0, 500) : st.data.watch.filter(x => x !== c);
    writeLocal(); cloudMod?.saveWatch(st.tenant, st.data.watch); return on;
  },
  compare: () => st.compare.slice(), inCompare: c => st.compare.includes(c),
  setCompare(a) { st.compare = a.filter(okCik).slice(0, 4); sessionStorage.setItem('afs:cmp', JSON.stringify(st.compare)); },
  toggleCompare(c) {
    if (st.compare.includes(c)) { store.setCompare(st.compare.filter(x => x !== c)); return false; }
    if (st.compare.length >= 4) return 'full'; store.setCompare([...st.compare, c]); return true;
  },
  lastFilters: () => st.last, setLastFilters(f) { st.last = f.filter(x => x.min != null || x.max != null); try { sessionStorage.setItem('afs:last', JSON.stringify(st.last)); } catch { /* ignore */ } },
  async screens() { return st.data.screens.slice(); },
  screenCount: () => st.data.screens.length,
  async saveScreen(s) {
    const item = { id: (crypto.randomUUID?.() || String(Date.now())).slice(0, 36), name: String(s.name).slice(0, 60), qs: String(s.qs).slice(0, 2000), at: new Date().toISOString() };
    st.data.screens = [item, ...st.data.screens].slice(0, 100); writeLocal(); await cloudMod?.saveScreen(st.tenant, item); return item;
  },
  async deleteScreen(id) { st.data.screens = st.data.screens.filter(s => s.id !== id); writeLocal(); await cloudMod?.deleteScreen(st.tenant, id); },
  async signInGoogle() { return cloudMod.signInGoogle(); },
  async signInEmail(e, p) { return cloudMod.signInEmail(e, p); },
  async signUpEmail(e, p) { return cloudMod.signUpEmail(e, p); },
  async signOut() { return cloudMod?.signOut(); },
  async switchTenant(t) { return cloudMod.switchTenant(t); },
  async invite(email, role) { return cloudMod.invite(st.tenant, email, role); },
  async setBrand(b) { st.brand = b; await cloudMod.setBrand(st.tenant, b); emit(); },
  authError(e) {
    const c = e?.code || '';
    return ({ 'auth/invalid-credential': 'That email and password don’t match an account.', 'auth/wrong-password': 'That email and password don’t match an account.',
      'auth/user-not-found': 'No account uses that email. Create one instead.', 'auth/email-already-in-use': 'An account already uses that email. Sign in instead.',
      'auth/weak-password': 'Use a password of at least 8 characters.', 'auth/popup-closed-by-user': 'Google sign-in was closed before it finished.',
      'auth/network-request-failed': 'You appear to be offline. Try again when connected.', 'auth/too-many-requests': 'Too many attempts. Wait a minute and try again.',
      'permission-denied': 'Your role in this workspace doesn’t allow that.' })[c] || (e?.message && !c ? e.message : 'Something went wrong. Please try again.');
  },
};
