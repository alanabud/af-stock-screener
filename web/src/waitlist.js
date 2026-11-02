/* Pro waitlist writer. Loaded lazily ONLY when firebase-config.json has waitlist:true plus a real project.
   Write-only: doc id = sha256(lower(email)); rules allow create only (see firestore.rules /waitlist). */
import { initializeApp, getApps } from 'firebase/app';
import { getFirestore, connectFirestoreEmulator, doc, setDoc, serverTimestamp } from 'firebase/firestore';

let db;
function fs(cfg) {
  if (db) return db;
  const app = getApps().find(a => a.name === 'waitlist') || initializeApp(cfg, 'waitlist');
  db = getFirestore(app);
  if (cfg.emulator) { const [h, p] = String(cfg.emulator).split(':'); connectFirestoreEmulator(db, h, +p); }
  return db;
}
async function sha256hex(s) {
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s));
  return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
}
export async function join(cfg, email, source) {
  const e = email.trim().toLowerCase();
  try { await setDoc(doc(fs(cfg), 'waitlist', await sha256hex(e)), { email: e, createdAt: serverTimestamp(), source }); return 'ok'; }
  catch (err) { return err?.code === 'permission-denied' ? 'exists' : 'error'; }
}
