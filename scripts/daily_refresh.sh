#!/usr/bin/env bash
# Daily auto-update for af-stock-screener.web.app. Usage: scripts/daily_refresh.sh [--dry-run]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/logs" "$ROOT/state"
LOG="$ROOT/logs/daily-refresh-$(date +%F).log"
exec 9>"$ROOT/state/daily-refresh.lock"
if ! flock -n 9; then
  echo "$(date -Iseconds) ABORT: another daily_refresh run holds the lock" | tee -a "$LOG"; exit 75
fi
cd "$ROOT"
exec python3 scripts/daily_refresh.py "$@"
