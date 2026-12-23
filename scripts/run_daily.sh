#!/usr/bin/env bash
# End-of-day snapshot. launchd runs this at 23:00 local. See scripts/install_schedule.sh.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
mkdir -p "$ROOT/data/logs"
LOG="$ROOT/data/logs/run-$(date +%Y-%m-%d).log"
LOCK="$ROOT/data/logs/daily.lockdir"

if [[ -f "$ROOT/.env" ]]; then
  set -a
  set +u
  # shellcheck disable=SC1091
  source "$ROOT/.env"
  set -u
  set +a
fi

if ! mkdir "$LOCK" 2>/dev/null; then
  echo "$(date '+%Y-%m-%d %H:%M:%S %Z') already running, skipped" >> "$LOG"
  exit 0
fi
trap 'rmdir "$LOCK"' EXIT

PY="$ROOT/.venv/bin/python"
if [[ ! -x "$PY" ]]; then
  PY="$(command -v python3 || command -v python)"
fi

{
  echo "===== $(date '+%Y-%m-%d %H:%M:%S %Z') pop off daily ====="
  "$PY" -m pop_off_queens run --refresh "$@"
  echo "===== $(date '+%Y-%m-%d %H:%M:%S %Z') done ====="
} >> "$LOG" 2>&1
