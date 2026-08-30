#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "== Guanlan release gate =="
echo "1/15 pre-release status"
scripts/pre_release_status.sh

echo "2/15 ruff"
uv run ruff check $(git ls-files '*.py')

echo "3/15 pytest"
uv run pytest -q

echo "4/15 v1 compatibility guard"
uv run python scripts/v1_compatibility_guard.py

echo "5/15 foundational guard"
uv run guanlan quality foundational

echo "6/15 coverage guard"
uv run guanlan quality coverage

echo "7/15 regression guard"
uv run guanlan quality regression

echo "8/15 robustness guard"
uv run guanlan quality robustness

echo "9/15 backend fixture guard"
uv run guanlan quality backend-fixtures

echo "10/15 benchmark"
uv run guanlan eval benchmark

echo "11/15 performance guard"
uv run guanlan quality performance

echo "12/15 eval suite"
uv run guanlan eval suite run chinese-web-v1

echo "13/15 deterministic reliability baseline"
uv run python scripts/reliability_guard.py

echo "14/15 build"
uv build

echo "15/15 install smoke + version"
scripts/release_smoke.sh
uv run guanlan version

echo "Guanlan release gate passed."
