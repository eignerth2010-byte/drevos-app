#!/usr/bin/env python3
"""Install the reviewed source next to this file; does not write PLC values."""
from pathlib import Path
import sys

source = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(source))
from drevos_maintenance.updater import main

raise SystemExit(main(["--source", str(source), *sys.argv[1:]]))
