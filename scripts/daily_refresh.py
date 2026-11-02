#!/usr/bin/env python3
"""Daily refresh: SEC EDGAR -> staged rebuild -> full tests -> (only on full pass) swap + deploy + live verify.

Live site and dist/ are untouched on any failure. One-line reason goes to logs/daily-refresh-<date>.log.
Credential: scoped deploy service account ~/.config/af-screener/deploy-sa.json via GOOGLE_APPLICATION_CREDENTIALS. Nothing is printed.
Deploys the v2 app (dist-v2, firebase.v2.json, non-cloud build) to hosting:screener on af-stock-screener only.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT, TARGET, URL = "af-stock-screener", "screener", "https://af-stock-screener.web.app"
EXPECT_PASS, EXPECT_SKIP_MAX = 140, 0   # gate: every test must run and pass (no skips, no failures); floor = current suite size
PY = os.environ.get("SCREENER_PY", "/workspace/qa-venv/bin/python")  # needs Playwright for the e2e gate
PUBLIC = "dist-v2"
LOGDIR = os.path.join(ROOT, "logs")
COPY_EXCLUDE = {"cache", "dist", "dist-v2", "out", "logs", "backups", "__pycache__", "state", ".git"}


class Abort(Exception):
    pass


def log(line: str) -> None:
    os.makedirs(LOGDIR, exist_ok=True)
    ts = datetime.datetime.now().astimezone()
    with open(os.path.join(LOGDIR, f"daily-refresh-{ts:%Y-%m-%d}.log"), "a", encoding="utf-8") as f:
        f.write(f"{ts.isoformat(timespec='seconds')} {line}\n")
    print(line)


def sh(cmd, cwd, env=None, timeout=1800):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def stage_repo(stage):
    for name in os.listdir(ROOT):
        if name in COPY_EXCLUDE or name.endswith((".tmp-build", ".old")):
            continue
        src, dst = os.path.join(ROOT, name), os.path.join(stage, name)
        (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, dst, **({"ignore": shutil.ignore_patterns("__pycache__")} if os.path.isdir(src) else {}))
    # share the HTTP cache (read/write is atomic in edgar.Client) so we stay well under SEC limits
    os.symlink(os.path.join(ROOT, "cache"), os.path.join(stage, "cache"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="do everything except swap/deploy")
    a = ap.parse_args(argv)
    mode = "DRY-RUN" if a.dry_run else "LIVE"
    stage = tempfile.mkdtemp(prefix="screener-stage-")
    try:
        log(f"START mode={mode} stage={stage}")
        stage_repo(stage)
        env = {**os.environ, "SCREENER_LOG_DIR": os.path.join(stage, "logs"), "SCREENER_STAGED": "1"}
        env.pop("SCREENER_OUTPUT_DIR", None)
        # 1. refresh from SEC EDGAR (UA + <=10 rps enforced in config.py/edgar.py)
        r = sh([sys.executable, "run.py", "screener"], stage, env)
        if r.returncode != 0:
            raise Abort(f"EDGAR refresh failed rc={r.returncode}: {(r.stderr or r.stdout).strip().splitlines()[-1:]}")
        m = re.search(r"screener: (\d+)/(\d+) ok", r.stdout)
        if not m or m.group(1) != m.group(2):
            raise Abort(f"EDGAR refresh incomplete: {m.group(0) if m else r.stdout.strip()[-200:]}")
        log(f"refresh ok: {m.group(0)}")
        # 1b. all-filer universe from SEC bulk archives (downloads companyfacts.zip + submissions.zip if >20h old)
        r = sh([sys.executable, "bulk.py", "out/u"], stage, env, timeout=3600)
        m2 = re.search(r"bulk: (\d+) screenable", r.stdout)
        if r.returncode != 0 or not m2 or int(m2.group(1)) < 3500:
            raise Abort(f"bulk build failed or too small: {(r.stderr or r.stdout).strip().splitlines()[-1:]}")
        log(f"bulk ok: {m2.group(0)}")
        # 2. atomic builds: legacy dist/ (tests still cover it) and the v2 app in dist-v2/ (writes firebase.v2.json)
        r = sh([sys.executable, "pwa/build_dist.py", "out/data.json"], stage, env)
        if r.returncode != 0:
            raise Abort(f"build failed: {(r.stderr or r.stdout).strip().splitlines()[-1:]}")
        r = sh([sys.executable, "pwa/build_v2.py", "out/u"], stage, env)
        if r.returncode != 0:
            raise Abort(f"v2 build failed: {(r.stderr or r.stdout).strip().splitlines()[-1:]}")
        # 3. full test suite against the staged data + dist
        r = sh([PY, "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-v"], stage, env)
        tail = r.stderr.strip().splitlines()
        ran = re.search(r"Ran (\d+) tests", r.stderr)
        skipped = re.search(r"skipped=(\d+)", r.stderr)
        n, sk = int(ran.group(1)) if ran else 0, int(skipped.group(1)) if skipped else 0
        bad = re.search(r"FAILED \(([^)]*)\)", r.stderr)
        if r.returncode != 0 or bad or sk != 0 or n < EXPECT_PASS or sk > EXPECT_SKIP_MAX:
            fails = [l for l in tail if l.startswith(("FAIL:", "ERROR:"))][:3]
            raise Abort(f"tests not full pass: ran={n} skipped={sk} {bad.group(0) if bad else ''} {fails}")
        log(f"tests ok: ran={n} passed={n - sk} skipped={sk}")
        new_hash = sha(os.path.join(stage, PUBLIC, "index.html"))
        log(f"staged index.html sha256={new_hash}")
        if a.dry_run:
            log("DRY-RUN: skipped swap into dist/ and firebase deploy; live site untouched")
            return 0
        # 4. swap staged out/, dist/, firebase.json into the repo atomically (rename)
        for d in ("dist", PUBLIC, "out"):
            live, old = os.path.join(ROOT, d), os.path.join(ROOT, d + ".old")
            shutil.rmtree(old, ignore_errors=True)
            shutil.copytree(os.path.join(stage, d), live + ".new")
            if os.path.isdir(live):
                os.rename(live, old)
            os.rename(live + ".new", live)
        shutil.copy2(os.path.join(stage, "firebase.v2.json"), os.path.join(ROOT, "firebase.v2.json.new"))  # v2 hosting config (deployed via --config)
        os.replace(os.path.join(ROOT, "firebase.v2.json.new"), os.path.join(ROOT, "firebase.v2.json"))
        # 5. deploy (credential: existing CLI login; output not echoed to avoid leaking anything)
        denv = dict(os.environ); sa = os.path.expanduser("~/.config/af-screener/deploy-sa.json")
        if not denv.get("GOOGLE_APPLICATION_CREDENTIALS") and os.path.isfile(sa):
            denv["GOOGLE_APPLICATION_CREDENTIALS"] = sa
        if json.load(open(os.path.join(ROOT, PUBLIC, "firebase-config.json"))).get("enabled"):
            raise Abort("refusing to deploy: dist-v2 is a --cloud build (Auth/Firestore not approved)")
        r = sh(["firebase", "deploy", "--only", f"hosting:{TARGET}", "--project", PROJECT, "--non-interactive", "--config", "firebase.v2.json"], ROOT, denv, timeout=900)
        if r.returncode != 0:
            raise Abort(f"firebase deploy failed rc={r.returncode} (live site keeps previous release; local dist/ is new)")
        # 6. verify live
        time.sleep(5)
        def get(path):
            req = urllib.request.Request(URL + path + f"?v={int(time.time())}", headers={"Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, resp.read()
        st, body = get("/")
        live_hash = hashlib.sha256(body).hexdigest()
        if st != 200 or live_hash != new_hash:
            raise Abort(f"live verify failed: / status={st} sha256={live_hash} expected={new_hash}")
        for path in ("/u/meta.json", "/u/index.json", "/u/c/0000320193.json"):
            st, _ = get(path)
            if st != 200:
                raise Abort(f"live verify failed: {path} status={st}")
        log(f"OK deployed and verified: / sha256={live_hash}, /u data 200")
        return 0
    except Abort as e:
        log(f"ABORT: {e}")
        return 1
    except Exception as e:  # noqa: BLE001
        log(f"ABORT: unexpected {type(e).__name__}: {str(e)[:200]}")
        return 1
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        for d in ("dist.old", PUBLIC + ".old", "out.old"):
            shutil.rmtree(os.path.join(ROOT, d), ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
