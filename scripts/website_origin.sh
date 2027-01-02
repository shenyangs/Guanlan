#!/usr/bin/env bash
# Sent to the verified host by website_release.py. stdin carries the tagged tar.
set -euo pipefail
umask 022
cd /var/www/guanlan-site
exec 9<releases
flock -n 9 || { echo "another site update is active" >&2; exit 1; }
test -L current
previous="$(readlink -f current)"
test "$(dirname "$previous")" = "$PWD/releases"
test -s current/index.html
test -w releases && test -w . || exit 1
before="$(sha256sum current/index.html | cut -d' ' -f1)"
test "$before" = "$1" || { echo "origin differs from public baseline" >&2; exit 1; }

verify_hosts() {
  local host path expected response file
  for host in guanlan.xin www.guanlan.xin; do
    # Use this host's HTTPS virtual host, including SNI, without a public proxy.
    while read -r _ file; do
      expected="$( { cat "current/$file" && printf 200; } | sha256sum)" || return 1
      path="$file"
      if [ "$path" = index.html ]; then path=; fi
      response="$(curl -q -fsS --noproxy '*' --resolve "$host:443:127.0.0.1" \
        --max-time 10 --write-out '%{http_code}' "https://$host/$path" | sha256sum)" || return 1
      # Include the exact HTTP status in the hash, rejecting redirects and partial responses.
      test "$response" = "$expected" || { echo "origin mismatch: $host/$path" >&2; return 1; }
    done <<< "$1"
  done
}
verify_hosts "$before  index.html"
if [ "$2" = preflight ]; then
  echo "origin checked"
  exit 0
fi

version="$2"
manifest="$3"
verify_files() {
  (cd "$1" && sha256sum --check --status - <<< "$manifest")
}
if verify_files "$previous" 2>/dev/null; then
  cat >/dev/null
  verify_hosts "$manifest"
  echo "already active"
  exit 0
fi
release="$(mktemp -d "$PWD/releases/$(date -u +%Y%m%d%H%M%S)-v$version.XXXXXX")"
tar -xzf - --no-same-owner -C "$release"
find "$release" -type d -exec chmod 755 {} +
find "$release" -type f -exec chmod 644 {} +
verify_files "$release"
test "$(readlink -f current)" = "$previous"
test "$(sha256sum current/index.html | cut -d' ' -f1)" = "$before"

restore_previous() {
  if [ "$(readlink -f current)" = "$release" ]; then
    ln -s "$previous" "$release.back"
    mv -Tf "$release.back" current
    test "$(readlink -f current)" = "$previous" || return 1
    test "$(sha256sum current/index.html | cut -d' ' -f1)" = "$before" || return 1
    verify_hosts "$before  index.html" || return 1
    echo "restored previous website" >&2
  fi
}
trap restore_previous EXIT
trap 'exit 1' HUP INT TERM
ln -s "$release" "$release.link"
mv -Tf "$release.link" current
verify_hosts "$manifest"
test "$(readlink -f current)" = "$release"
verify_files "$release"
trap - EXIT HUP INT TERM
echo "origin switched and checked"
