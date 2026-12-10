#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
./run.sh "$@"
open covid19-normal.html usa-ca/county-output.html
