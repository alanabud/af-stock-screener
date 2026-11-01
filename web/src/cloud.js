/* Cloud workspace adapter (Firebase Auth + Firestore). Loaded only when /firebase-config.json is deployed.
   Data model (security rules in firestore.rules enforce per-tenant isolation):
     tenants/{tenantId}                      {name, ownerUid, brand, createdAt}
     tenants/{tenantId}/members/{uid}        {uid, email, role: owner|admin|analyst|viewer, tenantId}
     tenants/{tenantId}/watchlists/default   {tenantId, ciks[], updatedBy, updatedAt}
     tenants/{tenantId}/screens/{id}         {tenantId, name, qs, createdBy, at}
     tenants/{tenantId}/settings/prefs       {tenantId, prefs}
     users/{uid}                             {tenants: [tenantId...], current}
     invitations/{email_tenantId}            {email, tenantId, tenantName, role, invitedBy} */
import { initializeApp } from 'firebase/app';
import { getAuth, onAuthStateChanged, GoogleAuthProvider, signInWithPopup, signInWithEmailAndPassword, createUserWithEmailAndPassword, signOut as fbSignOut } from 'firebase/auth';
import { getFirestore, doc, getDoc, getDocs, setDoc, deleteDoc, collection, query, where, serverTimestamp, arrayUnion } from 'firebase/firestore';

let auth, db, cb, cur = null;
export async function start(cfg, onUser) {
  const app = initializeApp(cfg); auth = getAuth(app); db = getFirestore(app); cb = onUser;
  await new Promise(res => { let first = true; onAuthStateChanged(auth, async u => { try { await load(u); } finally { if (first) { first = false; res(); } } }); });
}
async function load(u, want) {
  if (!u) { cur = null; cb(null, null); return; }
  const uref = doc(db, 'users', u.uid);
  let prof = (await getDoc(uref)).data() || { tenants: [] };
  // accept pending invitations (verified email only; rules re-check)
  if (u.email && u.emailVerified) {
    const inv = await getDocs(query(collection(db, 'invitations'), where('email', '==', u.email.toLowerCase())));
    for (const d of inv.docs) {
      const v = d.data();
      await setDoc(doc(db, 'tenants', v.tenantId, 'members', u.uid), { uid: u.uid, email: u.email.toLowerCase(), role: v.role, tenantId: v.tenantId });
      await deleteDoc(d.ref);
      prof.tenants = [...new Set([...(prof.tenants || []), v.tenantId])];
    }
  }
  if (!prof.tenants?.length) { // first sign-in: create the user's own workspace
    const tid = crypto.randomUUID().replace(/-/g, '').slice(0, 20);
    await setDoc(doc(db, 'tenants', tid), { name: `${(u.displayName || u.email || 'My').split(/[@\s]/)[0]}'s workspace`, ownerUid: u.uid, brand: null, createdAt: serverTimestamp() });
    await setDoc(doc(db, 'tenants', tid, 'members', u.uid), { uid: u.uid, email: (u.email || '').toLowerCase(), role: 'owner', tenantId: tid });
    prof = { tenants: [tid], current: tid };
  }
  const tid = want && prof.tenants.includes(want) ? want : (prof.tenants.includes(prof.current) ? prof.current : prof.tenants[0]);
  await setDoc(uref, { tenants: prof.tenants, current: tid }, { merge: true });
  const tenants = (await Promise.all(prof.tenants.map(async t => { try { const s = await getDoc(doc(db, 'tenants', t)); return s.exists() ? { id: t, name: s.data().name, brand: s.data().brand } : null; } catch { return null; } }))).filter(Boolean);
  const [mem, wl, scr, prefs] = await Promise.all([getDoc(doc(db, 'tenants', tid, 'members', u.uid)), getDoc(doc(db, 'tenants', tid, 'watchlists', 'default')),
    getDocs(collection(db, 'tenants', tid, 'screens')), getDoc(doc(db, 'tenants', tid, 'settings', 'prefs'))]);
  cur = { uid: u.uid, tid };
  cb(u, { tenantId: tid, role: mem.data()?.role || 'viewer', tenants, brand: tenants.find(t => t.id === tid)?.brand || null,
    data: { watch: wl.data()?.ciks || [], screens: scr.docs.map(d => d.data()).sort((a, b) => (b.at || '').localeCompare(a.at || '')), prefs: prefs.data()?.prefs || {} } });
}
const T = t => { if (!cur || t !== cur.tid) throw Object.assign(new Error('workspace changed'), { code: 'permission-denied' }); return t; };
export const saveWatch = (t, ciks) => cur && setDoc(doc(db, 'tenants', T(t), 'watchlists', 'default'), { tenantId: t, ciks, updatedBy: cur.uid, updatedAt: serverTimestamp() }).catch(() => {});
export const savePrefs = (t, prefs) => cur && setDoc(doc(db, 'tenants', T(t), 'settings', 'prefs'), { tenantId: t, prefs }).catch(() => {});
export const saveScreen = (t, s) => cur && setDoc(doc(db, 'tenants', T(t), 'screens', s.id), { tenantId: t, ...s, createdBy: cur.uid });
export const deleteScreen = (t, id) => cur && deleteDoc(doc(db, 'tenants', T(t), 'screens', id));
export async function invite(t, email, role) {
  email = String(email).trim().toLowerCase(); if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) throw new Error('Enter a valid email address.');
  const name = (await getDoc(doc(db, 'tenants', T(t)))).data()?.name || '';
  await setDoc(doc(db, 'invitations', `${email}_${t}`), { email, tenantId: t, tenantName: name, role, invitedBy: cur.uid });
}
export const setBrand = (t, brand) => setDoc(doc(db, 'tenants', T(t)), { brand: { name: String(brand.name || '').slice(0, 40), color: /^#[0-9a-f]{6}$/i.test(brand.color) ? brand.color : '#00C805' } }, { merge: true });
export async function switchTenant(t) { await load(auth.currentUser, t); }
export const signInGoogle = () => signInWithPopup(auth, new GoogleAuthProvider());
export const signInEmail = (e, p) => signInWithEmailAndPassword(auth, e, p);
export const signUpEmail = (e, p) => createUserWithEmailAndPassword(auth, e, p);
export const signOut = () => fbSignOut(auth);
export { arrayUnion };
