"""Pro waitlist: flag OFF by default (nothing rendered, nothing loaded); flag ON verified end-to-end on the LOCAL Firestore emulator."""
import json
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.environ.get("SCREENER_JAVA_HOME", "/workspace/jre")
PY = os.environ.get("SCREENER_PY", "/workspace/qa-venv/bin/python")


class WaitlistFlag(unittest.TestCase):
    def test_default_off_in_shipped_build(self):
        path = os.path.join(ROOT, "dist-v2", "firebase-config.json")
        if not os.path.isfile(path):
            self.skipTest("dist-v2 not built")
        cfg = json.load(open(path))
        self.assertNotEqual(cfg.get("waitlist"), True); self.assertEqual(cfg, {"enabled": False})

    def test_flag_requires_real_project_and_explicit_true(self):
        s = open(os.path.join(ROOT, "web", "src", "store.js")).read()
        self.assertIn("if (c && c.apiKey && c.projectId) { wcfg = c.waitlist === true ? c : null;", s)
        self.assertIn("waitlistOn: () => !!wcfg", s)
        self.assertIn("if (!wcfg) return 'off'", s)

    def test_off_renders_no_form_markup(self):
        s = open(os.path.join(ROOT, "web", "src", "app.js")).read()
        self.assertIn("${store.waitlistOn() ? proHTML('home') : ''}", s)
        self.assertEqual(s.count("proHTML("), 2)  # definition + the single flag-gated call
        self.assertNotIn("pro-f", open(os.path.join(ROOT, "web", "src", "index.html")).read())

    def test_waitlist_chunk_lazy_and_not_precached(self):
        chunks = os.path.join(ROOT, "dist-v2", "chunks")
        if not os.path.isdir(chunks):
            self.skipTest("dist-v2 not built")
        ch = os.listdir(chunks)
        self.assertTrue(any(c.startswith("waitlist-") for c in ch))
        sw = open(os.path.join(ROOT, "dist-v2", "sw.js")).read(); self.assertNotIn("waitlist-", sw)

    def test_no_price_or_payment_copy(self):
        s = open(os.path.join(ROOT, "web", "src", "waitlist-ui.js")).read()
        block = s[s.index("function formHTML"):s.index("const proDone")]
        for w in (r"\$\d", r"\bprice", r"\bpay", r"checkout", r"subscribe", r"per month", r"/mo\b", r"\bfree trial", r"alert", r"signal"):
            self.assertIsNone(re.search(w, block, re.I), w)

    def test_rules_waitlist_create_only(self):
        r = open(os.path.join(ROOT, "firestore.rules")).read()
        blk = r[r.index("match /waitlist/{id}"):]; blk = blk[:blk.index("}\n")]
        self.assertIn("allow read, update, delete: if false;", blk)
        self.assertIn("request.resource.data.createdAt == request.time", blk)
        self.assertIn("hashing.sha256(request.resource.data.email).toHexString().lower() == id", blk)
        self.assertIn("keys().hasOnly(['email', 'createdAt', 'source'])", blk)


def _missing_waitlist_emu_prereq():
    if not shutil.which("firebase"):
        return "firebase CLI missing"
    if not os.path.isfile(os.path.join(JAVA, "bin", "java")):
        return "Java missing"
    if not os.path.isdir(os.path.join(ROOT, "dist-v2")):
        return "dist-v2 not built"
    if not (os.path.isfile(PY) or shutil.which(PY)):
        return f"SCREENER_PY not found: {PY}"
    return None


class WaitlistEmulatorE2E(unittest.TestCase):
    def setUp(self):
        reason = _missing_waitlist_emu_prereq()
        if reason:
            self.skipTest(reason)

    def test_flag_on_against_emulator(self):
        env = {**os.environ, "PATH": os.path.join(JAVA, "bin") + os.pathsep + os.environ["PATH"]}
        shots = os.environ.get("WAITLIST_SHOTS", "")
        r = subprocess.run(["firebase", "emulators:exec", "--only", "firestore", "--project", "demo-af-screener", "--config", "firebase.v2.json",
                            f"{PY} tools/waitlist_emu_check.py {shots}".strip()], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
        m = re.search(r"WAITLIST_RESULT (\{.*\})", r.stdout)
        self.assertTrue(m, (r.stdout + r.stderr)[-1500:])
        R = json.loads(m.group(1))
        for name in ("desktop", "mobile"):
            x = R[name]
            self.assertEqual(x["label"], "Work email"); self.assertTrue(x["honeypot_hidden"]); self.assertEqual(x["hp_tabindex"], "-1")
            self.assertEqual(x["invalid"][0], "true"); self.assertIn("valid email", x["invalid"][1]); self.assertEqual(x["invalid"][2], "pro-e")
            self.assertTrue(x["success"]["written"]); self.assertEqual(x["success"]["fields"], ["createdAt", "email", "source"])
            self.assertEqual(x["success"]["email"], f"ana.{name}@example.com"); self.assertEqual(x["success"]["focused"], "pro-done")
            self.assertEqual(x["duplicate"], [True, 1]); self.assertEqual(x["errors"], [])
        self.assertEqual(R["desktop"]["honeypot"], [True, 0])
