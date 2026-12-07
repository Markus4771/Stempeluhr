#!/usr/bin/env bash
# Convenience entry point: use the same guarded backup/build/update path as install.sh.
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$SCRIPT_DIR/install.sh" update "$@"
