#!/usr/bin/env bash
set -euo pipefail

branch=update/flake-lock
title="chore(nix): update flake.lock"
workflow=entry-ci.yml
pulls="repos/${GITHUB_REPOSITORY}/pulls?head=${GITHUB_REPOSITORY_OWNER}:${branch}&state=all&per_page=1"

if git diff --quiet -- flake.lock; then
	echo "flake.lock is up to date."
	exit 0
fi

newest="$(gh api "${pulls}" --jq '.[] | "\(.state) \(.head.sha)"')"
read -r state proposed <<<"${newest}"
if [ -n "${proposed}" ]; then
	git fetch --quiet origin "${proposed}"
fi
if [ -n "${proposed}" ] && git diff --quiet "${proposed}" -- flake.lock; then
	echo "The newest pull request already proposes this flake.lock."
	checks="$(gh run list --workflow "${workflow}" --event workflow_dispatch --commit "${proposed}" --json databaseId --jq length)"
	if [ "${state}" = open ] && [ "${checks}" = 0 ]; then
		gh workflow run "${workflow}" --ref "${branch}"
	fi
	exit 0
fi

git config user.name "github-actions[bot]"
git config user.email "github-actions[bot]@users.noreply.github.com"
git switch --quiet --create "${branch}"
git commit --quiet --message "${title}" -- flake.lock
git push --quiet --force origin "${branch}"
if [ "${state}" != open ]; then
	gh pr create --head "${branch}" --title "${title}" --body "The daily run of \`nix flake update\` found newer inputs."
fi
gh workflow run "${workflow}" --ref "${branch}"
