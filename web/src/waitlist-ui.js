/* Pro waitlist UI. Loaded only when the waitlist flag is ON (see store.waitlistOn). */
const $ = (s, r = document) => r.querySelector(s);
const EMAIL_RE = /^[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,185}\.[a-z]{2,24}$/;
export function formHTML(src) {
  return `<section class="panel pro" aria-labelledby="pro-h"><div class="pro-in">
   <div class="pro-copy"><span class="pro-k">Pro · early access</span><h2 id="pro-h">Screener Pro for teams</h2>
    <p>Shared workspaces, saved screens your whole team can open, custom metric columns and scheduled CSV exports. Same SEC-sourced fundamentals, same filing links.</p></div>
   <form class="pro-f" id="pro-f" novalidate data-src="${src}">
    <label for="pro-e">Work email</label>
    <div class="pro-row"><input class="in" id="pro-e" name="email" type="email" inputmode="email" autocomplete="email" maxlength="254" required aria-describedby="pro-msg pro-fine" placeholder="you@company.com">
     <button class="btn pri" type="submit" id="pro-b">Join the waitlist</button></div>
    <div class="hp" aria-hidden="true"><label for="pro-w">Leave this field empty</label><input id="pro-w" name="website" type="text" tabindex="-1" autocomplete="off"></div>
    <p class="pro-msg" id="pro-msg" role="status" aria-live="polite"></p>
    <p class="pro-fine" id="pro-fine">We use your email only to send one launch email when Pro opens, then delete it. No marketing lists, no sharing. <a href="#/legal/privacy">Privacy Notice</a></p>
   </form></div></section>`;
}
const submit = store => async e => {
  const f = e.target; if (f.id !== 'pro-f') return; e.preventDefault();
  const inp = $('#pro-e', f), msg = $('#pro-msg', f), btn = $('#pro-b', f), v = inp.value.trim().toLowerCase();
  const say = (t, cls) => { msg.textContent = t; msg.className = 'pro-msg ' + (cls || ''); };
  if ($('#pro-w', f).value) { f.outerHTML = proDone(); return; }            // honeypot: silently accept, write nothing
  if (!EMAIL_RE.test(v) || v.length > 254) { inp.setAttribute('aria-invalid', 'true'); say('Enter a valid email address, like name@company.com.', 'err'); inp.focus(); return; }
  inp.removeAttribute('aria-invalid');
  const last = +sessionStorage.getItem('afs:wl-at') || 0; if (Date.now() - last < 15000) { say('Please wait a few seconds and try again.', 'err'); return; }
  btn.disabled = true; btn.textContent = 'Joining…'; say('');
  sessionStorage.setItem('afs:wl-at', String(Date.now()));
  const r = await store.joinWaitlist(v, f.dataset.src);
  if (r === 'ok' || r === 'exists') { const box = f.closest('.pro'); f.outerHTML = proDone(); box.querySelector('.pro-done')?.focus(); return; }
  btn.disabled = false; btn.textContent = 'Join the waitlist'; sessionStorage.removeItem('afs:wl-at');
  say(navigator.onLine ? 'Something went wrong. Please try again.' : 'You’re offline. Reconnect and try again.', 'err');
};
const proDone = () => `<div class="pro-done" tabindex="-1" role="status"><b>You’re on the list.</b> We’ll send one launch email when Pro opens.</div>`;

let bound = false;
export function mount(slot, store) {
  slot.outerHTML = formHTML(slot.dataset.src === 'home' ? 'home' : 'other');
  if (!bound) { bound = true; document.addEventListener('submit', submit(store)); }
}
