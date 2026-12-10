#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
log="run-$(date +%Y%m%d-%H%M%S).out"
nohup ./run.sh "$@" >"$log" 2>&1 &
echo "Dashboard refresh PID $! · $PWD/$log"
tail -f "$log"
