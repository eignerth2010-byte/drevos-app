#!/bin/sh
# Add app pairing to an existing verified gateway. No PLC writes.
set -eu
test -f /etc/drevos/gateway.json || { echo 'Install and verify the gateway first.' >&2; exit 1; }
task_source=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
exec python3 "$task_source/scripts/install-pi.py" --cloud "$@"
