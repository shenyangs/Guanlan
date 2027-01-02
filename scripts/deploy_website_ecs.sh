#!/usr/bin/env bash
# Historical entrypoint. No default IP, positional SSH overrides or cloud fallback.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 scripts/website_release.py "$@"
