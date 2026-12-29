#!/usr/bin/env bash
set -euo pipefail

git fetch --tags --force

MERGED="$(git tag -l --merged origin/main)"
NEWEST="$(sed -nE '/^v[0-9]+\.[0-9]+\.[0-9]+$/p' <<<"$MERGED" | sort -V | tail -n1)"

if [ "$GITHUB_REF_NAME" = "$NEWEST" ] &&
  [ "$(git rev-parse "$NEWEST^{commit}")" = "$(git rev-parse "$GITHUB_SHA^{commit}")" ]; then
  echo "is_semver_tag=true" >> "$GITHUB_OUTPUT"
  echo "version_tag=$NEWEST" >> "$GITHUB_OUTPUT"
  echo "Release tag: $NEWEST"
else
  echo "is_semver_tag=false" >> "$GITHUB_OUTPUT"
  echo "version_tag=" >> "$GITHUB_OUTPUT"
  echo "No release: $GITHUB_REF_NAME is not the newest version tag on main, or it moved since the push."
fi
