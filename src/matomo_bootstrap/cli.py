import argparse


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Headless bootstrap tool for Matomo (installation + API token provisioning)"
    )

    p.add_argument("--base-url", help="Matomo base URL (or MATOMO_URL env)")
    p.add_argument("--admin-user", help="Admin login (or MATOMO_ADMIN_USER env)")
    p.add_argument(
        "--admin-password", help="Admin password (or MATOMO_ADMIN_PASSWORD env)"
    )
    p.add_argument("--admin-email", help="Admin email (or MATOMO_ADMIN_EMAIL env)")
    p.add_argument("--token-description", help="App token description")
    p.add_argument(
        "--timeout",
        type=int,
        help="Network timeout in seconds (or MATOMO_TIMEOUT env)",
    )
    p.add_argument("--debug", action="store_true", help="Enable debug logs on stderr")
    p.add_argument(
        "--matomo-container-name",
        help="Matomo container name (optional; also MATOMO_CONTAINER_NAME env)",
    )

    return p.parse_args()
