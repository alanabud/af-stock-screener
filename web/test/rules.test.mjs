// Firestore security rules: per-tenant isolation + roles. Runs against the local emulator only ($0, no project access).
import { initializeTestEnvironment, assertFails, assertSucceeds } from '@firebase/rules-unit-testing';
import { readFileSync } from 'node:fs';
import { doc, getDoc, setDoc, deleteDoc, collection, getDocs, updateDoc } from 'firebase/firestore';
import test, { before, after, beforeEach } from 'node:test';

let env;
const A = 'tenantA', B = 'tenantB';
before(async () => { env = await initializeTestEnvironment({ projectId: 'demo-af-screener', firestore: { rules: readFileSync(new URL('../../firestore.rules', import.meta.url), 'utf8'), host: '127.0.0.1', port: 8085 } }); });
after(async () => { await env.cleanup(); });
beforeEach(async () => {
  await env.clearFirestore();
  await env.withSecurityRulesDisabled(async c => {
    const db = c.firestore();
    await setDoc(doc(db, 'tenants', A), { name: 'A Co', ownerUid: 'alice', brand: null });
    await setDoc(doc(db, 'tenants', A, 'members', 'alice'), { uid: 'alice', role: 'owner', tenantId: A });
    await setDoc(doc(db, 'tenants', A, 'members', 'ana'), { uid: 'ana', role: 'analyst', tenantId: A });
    await setDoc(doc(db, 'tenants', A, 'members', 'vic'), { uid: 'vic', role: 'viewer', tenantId: A });
    await setDoc(doc(db, 'tenants', A, 'watchlists', 'default'), { tenantId: A, ciks: ['0000320193'] });
    await setDoc(doc(db, 'tenants', B), { name: 'B Co', ownerUid: 'bob', brand: null });
    await setDoc(doc(db, 'tenants', B, 'members', 'bob'), { uid: 'bob', role: 'owner', tenantId: B });
    await setDoc(doc(db, 'tenants', B, 'screens', 's1'), { tenantId: B, name: 'secret', qs: '' });
  });
});
const as = (uid, email, verified = true) => env.authenticatedContext(uid, email ? { email, email_verified: verified } : {}).firestore();

test('members read their own tenant data', async () => {
  await assertSucceeds(getDoc(doc(as('alice'), 'tenants', A, 'watchlists', 'default')));
  await assertSucceeds(getDoc(doc(as('vic'), 'tenants', A)));
});
test('cross-tenant reads are denied', async () => {
  await assertFails(getDoc(doc(as('alice'), 'tenants', B, 'screens', 's1')));
  await assertFails(getDocs(collection(as('alice'), 'tenants', B, 'screens')));
  await assertFails(getDoc(doc(as('bob'), 'tenants', A, 'watchlists', 'default')));
  await assertFails(getDocs(collection(as('bob'), 'tenants', A, 'members')));
});
test('cross-tenant writes are denied', async () => {
  await assertFails(setDoc(doc(as('alice'), 'tenants', B, 'screens', 'x'), { tenantId: B, name: 'x', qs: '' }));
  await assertFails(setDoc(doc(as('alice'), 'tenants', B, 'members', 'alice'), { uid: 'alice', role: 'owner', tenantId: B }));
});
test('unauthenticated access is denied', async () => {
  const db = env.unauthenticatedContext().firestore();
  await assertFails(getDoc(doc(db, 'tenants', A)));
  await assertFails(setDoc(doc(db, 'tenants', 'new'), { name: 'n', ownerUid: 'x' }));
});
test('tenantId stamp must match path', async () => {
  await assertFails(setDoc(doc(as('ana'), 'tenants', A, 'screens', 's'), { tenantId: B, name: 'x', qs: '' }));
  await assertSucceeds(setDoc(doc(as('ana'), 'tenants', A, 'screens', 's'), { tenantId: A, name: 'x', qs: '' }));
});
test('viewer can read but not write', async () => {
  await assertSucceeds(getDoc(doc(as('vic'), 'tenants', A, 'watchlists', 'default')));
  await assertFails(setDoc(doc(as('vic'), 'tenants', A, 'watchlists', 'default'), { tenantId: A, ciks: [] }));
});
test('only admins change branding; ownerUid is immutable', async () => {
  await assertFails(updateDoc(doc(as('ana'), 'tenants', A), { brand: { name: 'x', color: '#000000' } }));
  await assertSucceeds(updateDoc(doc(as('alice'), 'tenants', A), { brand: { name: 'x', color: '#000000' } }));
  await assertFails(updateDoc(doc(as('alice'), 'tenants', A), { ownerUid: 'mallory' }));
});
test('anyone signed in can create their own workspace, not someone else\u2019s', async () => {
  const db = as('carol');
  await assertSucceeds(setDoc(doc(db, 'tenants', 'C'), { name: 'C', ownerUid: 'carol', brand: null }));
  await assertSucceeds(setDoc(doc(db, 'tenants', 'C', 'members', 'carol'), { uid: 'carol', role: 'owner', tenantId: 'C' }));
  await assertFails(setDoc(doc(db, 'tenants', 'D'), { name: 'D', ownerUid: 'bob' }));
});
test('no self-promotion to owner of an existing tenant', async () => {
  await assertFails(setDoc(doc(as('mallory'), 'tenants', A, 'members', 'mallory'), { uid: 'mallory', role: 'owner', tenantId: A }));
  await assertFails(updateDoc(doc(as('ana'), 'tenants', A, 'members', 'ana'), { role: 'admin' }));
});
test('invitation flow: admin invites, verified invitee joins with exactly that role', async () => {
  await assertFails(setDoc(doc(as('ana'), 'invitations', 'dee@x.com_' + A), { email: 'dee@x.com', tenantId: A, role: 'analyst', invitedBy: 'ana' }));
  await assertSucceeds(setDoc(doc(as('alice'), 'invitations', 'dee@x.com_' + A), { email: 'dee@x.com', tenantId: A, role: 'analyst', invitedBy: 'alice' }));
  await assertFails(setDoc(doc(as('dee', 'dee@x.com'), 'tenants', A, 'members', 'dee'), { uid: 'dee', role: 'admin', tenantId: A }));
  await assertFails(setDoc(doc(as('dee', 'dee@x.com', false), 'tenants', A, 'members', 'dee'), { uid: 'dee', role: 'analyst', tenantId: A }));
  await assertFails(setDoc(doc(as('eve', 'eve@x.com'), 'tenants', A, 'members', 'eve'), { uid: 'eve', role: 'analyst', tenantId: A }));
  await assertSucceeds(setDoc(doc(as('dee', 'dee@x.com'), 'tenants', A, 'members', 'dee'), { uid: 'dee', role: 'analyst', tenantId: A }));
  await assertSucceeds(getDoc(doc(as('dee', 'dee@x.com'), 'tenants', A, 'watchlists', 'default')));
});
test('owner membership cannot be removed', async () => {
  await assertFails(deleteDoc(doc(as('alice'), 'tenants', A, 'members', 'alice')));
  await assertSucceeds(deleteDoc(doc(as('alice'), 'tenants', A, 'members', 'vic')));
});
test('users can only read their own profile', async () => {
  await assertSucceeds(setDoc(doc(as('alice'), 'users', 'alice'), { tenants: [A] }));
  await assertFails(getDoc(doc(as('bob'), 'users', 'alice')));
});
test('unknown collections are closed', async () => {
  await assertFails(setDoc(doc(as('alice'), 'anything', 'x'), { a: 1 }));
});
