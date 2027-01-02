#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

REMOTE="${GUANLAN_RELEASE_REMOTE:-origin}"
BRANCH="${GUANLAN_RELEASE_BRANCH:-main}"
SKIP_GATE="${GUANLAN_RELEASE_SKIP_GATE:-0}"
SKIP_SYNC="${GUANLAN_RELEASE_SKIP_SYNC:-0}"
VERSION="$(sed -n 's/^version = "\([^"]*\)"/\1/p' pyproject.toml | head -1)"
REPO="${GUANLAN_GITHUB_REPO:-shenyangs/Guanlan}"

fail() {
  echo "publish-release failed: $*" >&2
  exit 1
}

[ -n "$VERSION" ] || fail "pyproject.toml version not found"

current_branch="$(git branch --show-current 2>/dev/null || true)"
[ "$current_branch" = "$BRANCH" ] || fail "expected branch $BRANCH, got ${current_branch:-detached}"

if [ "$SKIP_GATE" = "1" ]; then
  scripts/pre_release_status.sh "$VERSION"
else
  scripts/release_gate.sh
fi

git diff --quiet || fail "working tree has unstaged changes after release gate"
git diff --cached --quiet || fail "working tree has staged changes after release gate"

tag="v$VERSION"
if git rev-parse -q --verify "refs/tags/$tag" >/dev/null; then
  fail "local tag already exists: $tag"
fi
if git ls-remote --exit-code --tags "$REMOTE" "$tag" >/dev/null 2>&1; then
  fail "remote tag already exists: $tag"
fi

# Fail before a public push if we cannot identify the production site.
if [ "${GUANLAN_RELEASE_SOURCE_ONLY:-0}" = 1 ] || [ -n "${GUANLAN_RELEASE_SOURCE_SITE_URL:-}${GUANLAN_RELEASE_SITE_URLS:-}${GUANLAN_RELEASE_SITE_URL:-}" ]; then
  fail "source-only and custom website targets are unsupported"
fi
if [ "$SKIP_SYNC" != 1 ] && [ "${GUANLAN_RELEASE_SKIP_WEBSITE:-0}" != 1 ] && [ "${GUANLAN_RELEASE_DEPLOY_WEBSITE:-1}" = 1 ]; then
  [ "$BRANCH" = main ] || fail "website releases require main"
  scripts/deploy_website_ecs.sh --preflight --version "$VERSION"
fi
git push "$REMOTE" "HEAD:$BRANCH"
release_sha="$(git rev-parse HEAD)"
python3 scripts/wait_release_preflight.py \
  --repo "$REPO" \
  --sha "$release_sha" \
  --branch "$BRANCH"
git tag -a "$tag" -m "发布 Guanlan $tag"
git push "$REMOTE" "$tag"

if [ "$SKIP_SYNC" = "1" ]; then
  cat <<EOF
push/tag complete; release sync skipped
version=$VERSION
branch=$BRANCH
tag=$tag
release incomplete: GUANLAN_RELEASE_SKIP_SYNC=1
EOF
  exit 1
else
  scripts/post_release_sync.sh "$VERSION"
fi

cat <<EOF
publish-release ok
version=$VERSION
branch=$BRANCH
tag=$tag

Next checks:
  gh run list --workflow release-pypi.yml --limit 3
  python3 -m pip index versions guanlan
  brew update && brew info shenyangs/tap/guanlan
EOF
