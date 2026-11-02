"""Runs the Firestore security-rules suite (web/test/rules.test.mjs) on the local emulator. $0; touches no project."""
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.environ.get("SCREENER_JAVA_HOME", "/workspace/jre")


@unittest.skipUnless(shutil.which("firebase") and os.path.isfile(os.path.join(JAVA, "bin", "java")), "firebase CLI or Java missing")
class RulesEmulator(unittest.TestCase):
    def test_tenant_isolation_rules(self):
        env = {**os.environ, "PATH": os.path.join(JAVA, "bin") + os.pathsep + os.environ["PATH"]}
        r = subprocess.run(["firebase", "emulators:exec", "--only", "firestore", "--project", "demo-af-screener", "--config", "firebase.v2.json",
                            "cd web && node --test test/rules.test.mjs"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
        out = r.stdout + r.stderr
        self.assertRegex(out, r"(?m)^\S* ?fail 0$", out[-1500:])  # node TAP ("# fail 0") or spec ("ℹ fail 0") reporter
        self.assertRegex(out, r"(?m)^\S* ?pass 1[6-9]$")
