#!/bin/sh
set -eux

mkdir -p "$HOME" "$HOME/.cache" "$HOME/.config" "$HOME/.local/share"
git config --global --add safe.directory /work

playwright_app="$(nix eval --raw .#apps.x86_64-linux.matomo-bootstrap-playwright-install.program)"
bootstrap_app="$(nix eval --raw .#apps.x86_64-linux.matomo-bootstrap.program)"
if [ -e "$playwright_app" ]; then
	test -x "$playwright_app"
fi
if [ -e "$bootstrap_app" ]; then
	test -x "$bootstrap_app"
fi

nix run --no-write-lock-file -L .#matomo-bootstrap-playwright-install
nix run --no-write-lock-file -L .#matomo-bootstrap -- \
	--base-url "$MATOMO_URL" \
	--admin-user "$MATOMO_ADMIN_USER" \
	--admin-password "$MATOMO_ADMIN_PASSWORD" \
	--admin-email "$MATOMO_ADMIN_EMAIL" \
	--token-description e2e-test-token-nix
