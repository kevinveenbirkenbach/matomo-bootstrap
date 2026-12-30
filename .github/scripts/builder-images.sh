#!/usr/bin/env bash
set -euo pipefail

STACK=.github/buildx/docker-compose.yml

BINFMT="$(docker compose -f "$STACK" config --images binfmt)"
BUILDKIT="$(docker compose -f "$STACK" config --images buildkit)"

printf 'binfmt=%s\nbuildkit=%s\n' "$BINFMT" "$BUILDKIT" >> "$GITHUB_OUTPUT"
