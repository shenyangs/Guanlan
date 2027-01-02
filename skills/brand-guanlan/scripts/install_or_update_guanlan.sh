#!/usr/bin/env bash
set -euo pipefail

mode=check
expected="${GUANLAN_EXPECTED_VERSION:-}"
smoke=auto
usage() {
  echo 'Usage: install_or_update_guanlan.sh [--expected X.Y.Z] [--smoke | --skip-smoke] [--mode uv|brew|pipx]'
  echo 'Default: inspect the current CLI only. Explicit --mode reinstalls it and runs online checks.'
}
while [ "$#" -gt 0 ]; do
  case "$1" in
    --mode|--expected)
      [ "$#" -ge 2 ] || { usage >&2; exit 2; }
      if [ "$1" = --mode ]; then mode="$2"; else expected="$2"; fi
      shift 2 ;;
    --smoke) smoke=yes; shift ;;
    --skip-smoke) smoke=no; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done
if [ -n "$expected" ] && ! [[ "$expected" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  usage >&2
  exit 2
fi
case "$mode" in
  check) ;;
  uv) uv tool install --force --upgrade --refresh --default-index https://pypi.org/simple guanlan ;;
  brew|homebrew) brew update && brew reinstall shenyangs/tap/guanlan || exit 1 ;;
  pipx) pipx install --force guanlan ;;
  *) usage >&2; exit 2 ;;
esac
hash -r 2>/dev/null || true
command -v guanlan || { echo 'Guanlan CLI not on PATH' >&2; exit 1; }
which -a guanlan || true
version="$(GUANLAN_UPDATE_CHECK=0 guanlan version)"
echo "$version"
actual="$(printf '%s\n' "$version" | sed -nE 's/^.*v([0-9]+\.[0-9]+\.[0-9]+).*$/\1/p')"
if [ -z "$actual" ] || { [ -n "$expected" ] && [ "$actual" != "$expected" ]; }; then
  echo "Check active executable and version (expected ${expected:-X.Y.Z})" >&2
  exit 1
fi
if [ "$smoke" = no ] || { [ "$mode" = check ] && [ "$smoke" = auto ]; }; then
  exit 0
fi
check() {
  printf 'Checking %s\n' "$1"
  guanlan "$@" >/dev/null
}
check capabilities
check doctor --install-check
check doctor --trace
check search "人工智能 政策" --profile china --limit 5 --trace
check read "https://example.com/" --backend direct --no-fallback-search --format json
check hotnews today --limit 5 --trends
echo 'All commands exited successfully. Review evidence quality separately.'
