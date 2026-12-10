#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python_bin="${COVID19_PYTHON:-python3}"
if [[ -z "${COVID19_PYTHON:-}" && -x .venv/bin/python ]]; then
    python_bin=.venv/bin/python
fi
exec "$python_bin" -m dashboard.build "$@"
