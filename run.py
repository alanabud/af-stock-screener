#!/usr/bin/env python3
"""Alam Fernandez Stock Screener entrypoint.

  python3 run.py refresh            # screener (data.json + dashboards) + digest; exit 1 only if every ticker failed
  python3 run.py screener
  python3 run.py digest [--days N] [--all] [--dry-run]
"""
from __future__ import annotations

import argparse
import sys
import time

import config
import digest
import logutil
import screener
from edgar import Client


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="run.py", description="Alam Fernandez Stock Screener")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("refresh")
    sub.add_parser("screener")
    u = sub.add_parser("universe")
    u.add_argument("--n", type=int, default=500)
    d = sub.add_parser("digest")
    d.add_argument("--days", type=int)
    d.add_argument("--all", action="store_true")
    d.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    try:
        s = config.load()
    except config.ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2
    log = logutil.setup(s.path(s.log_dir), s.log_level)
    client = Client(s)
    t0 = time.time()
    log.info("run start", extra=logutil.ctx(cmd=a.cmd, tickers=len(s.tickers)))
    ok = True
    if a.cmd in ("refresh", "screener"):
        c = screener.run(client, s)
        good = sum(r["status"] == "ok" for r in c["companies"])
        print(f"screener: {good}/{len(c['companies'])} ok -> {s.path(s.output_dir)}/dashboard.html, data.json")
        ok = good > 0
    if a.cmd == "universe":
        import universe
        meta = universe.build(client, s, s.path(s.output_dir) + "/universe", a.n)
        ok = meta["covered"] >= 0.9 * meta["attempted"]
    if a.cmd in ("refresh", "digest"):
        n, path = digest.run(client, s, getattr(a, "days", None), getattr(a, "all", False),
                             getattr(a, "dry_run", False))
        print(f"digest: {n} new filings -> {path}")
    log.info("run end", extra=logutil.ctx(cmd=a.cmd, ok=ok, secs=round(time.time() - t0, 2), **client.stats))
    print(f"http: {client.stats}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
