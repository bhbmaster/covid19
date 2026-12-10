#!/usr/bin/env python3
"""Update the regional chart and its shared data release."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dashboard.build import main

if __name__ == "__main__":
    main()
