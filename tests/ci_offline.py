"""Offline CI gate (GitHub Actions): no SEC network, no secrets, no built artifacts, no emulator or browser.
Runs every test that only needs the repo itself; fails on any error, failure or skip.
The full gate (built universe, dist-v2, rollback build 6, Firestore rules emulator, Playwright e2e) runs on the build box."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
MODULES = ["test_design", "test_metrics", "test_hardening", "test_v2.Fundamentals", "test_v2.Rules", "test_v2.Compliance"]
NEEDS_ARTIFACTS = {"test_altman_zone_neutral_footnoted_never_ranked"}  # reads dist-v2/u/index.json


def flat(s):
    for t in s:
        yield from (flat(t) if isinstance(t, unittest.TestSuite) else [t])


if __name__ == "__main__":
    tests = [t for t in flat(unittest.defaultTestLoader.loadTestsFromNames(MODULES)) if t._testMethodName not in NEEDS_ARTIFACTS]
    r = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(tests))
    print(f"ci_offline: ran={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    sys.exit(0 if r.wasSuccessful() and not r.skipped and r.testsRun > 0 else 1)
