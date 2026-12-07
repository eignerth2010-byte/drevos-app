#!/bin/sh
# Reviewed local source. Preserve existing settings and pairing.
set -eu
task_source=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
exec python3 "$task_source/scripts/install-pi.py" "$@"
