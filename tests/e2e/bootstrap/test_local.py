import json
import os
import subprocess
import sys
import unittest
import urllib.request

from _environment import values

E2E = values("e2e.env")
MATOMO_URL = E2E["MATOMO_URL"]


class TestMatomoBootstrapE2E(unittest.TestCase):
    def test_bootstrap_creates_api_token(self) -> None:
        cmd = [
            sys.executable,
            "-m",
            "matomo_bootstrap",
            "--base-url",
            MATOMO_URL,
            "--admin-user",
            E2E["MATOMO_ADMIN_USER"],
            "--admin-password",
            E2E["MATOMO_ADMIN_PASSWORD"],
            "--admin-email",
            E2E["MATOMO_ADMIN_EMAIL"],
            "--token-description",
            "e2e-test-token",
        ]

        token = (
            subprocess.check_output(
                cmd,
                env={**os.environ, "PYTHONPATH": "src"},
            )
            .decode()
            .strip()
        )

        self.assertRegex(
            token, r"^[a-f0-9]{32,64}$", f"Expected token_auth, got: {token}"
        )

        api_url = (
            f"{MATOMO_URL}/index.php"
            f"?module=API&method=SitesManager.getSitesWithAtLeastViewAccess"
            f"&format=json&token_auth={token}"
        )
        with urllib.request.urlopen(api_url, timeout=10) as resp:
            data = json.loads(resp.read().decode())

        self.assertIsInstance(data, list)
