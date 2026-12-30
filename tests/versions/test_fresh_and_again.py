import json
import os
import re
import subprocess
import sys
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

from matomo_bootstrap.installers.web.detection import is_installed

ROOT = Path(__file__).resolve().parents[2]
STACKS = {
    "6": ["docker-compose.yml"],
    "5": ["docker-compose.yml", "tests/versions/matomo5/docker-compose.yml"],
}
MAJOR = os.environ["MATOMO_MAJOR"]
PORT = os.environ["MATOMO_PORT"]
URL = f"http://127.0.0.1:{PORT}"
SITE = "Matomo version run"
INSTALLER_PAGE = re.compile(r'<body\b[^>]*\sid="installation"')
TOKEN = re.compile(r"[a-f0-9]{32,64}")


def _compose(*words: str) -> None:
    files = [word for stack in STACKS[MAJOR] for word in ("-f", stack)]
    subprocess.run(
        ["docker", "compose", "-p", f"matomo-version-{MAJOR}", *files, *words],
        cwd=ROOT,
        check=True,
    )


def _front_page() -> str:
    with urllib.request.urlopen(URL, timeout=60) as answer:
        return answer.read().decode()


def _bootstrap() -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "matomo_bootstrap"],
        env={
            **os.environ,
            "MATOMO_URL": URL,
            "MATOMO_SITE_NAME": SITE,
            "MATOMO_SITE_URL": URL,
        },
        capture_output=True,
        text=True,
    )


def _api(token: str, method: str) -> object:
    fields = {"module": "API", "method": method, "format": "json", "token_auth": token}
    with urllib.request.urlopen(
        f"{URL}/index.php", data=urllib.parse.urlencode(fields).encode(), timeout=60
    ) as answer:
        return json.loads(answer.read())


class FreshAndAgainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.addClassCleanup(_compose, "down", "--volumes")
        _compose("down", "--volumes")
        _compose("up", "--detach", "--wait", "db", "matomo")

    def _assert_token(self, run: subprocess.CompletedProcess) -> str:
        self.assertEqual(run.returncode, 0, run.stderr)
        token = run.stdout.removesuffix("\n")
        self.assertIsNotNone(TOKEN.fullmatch(token), "stdout is not one token")
        version = _api(token, "API.getMatomoVersion")["value"]
        self.assertEqual(version.split(".")[0], MAJOR)
        sites = _api(token, "SitesManager.getSitesWithAtLeastViewAccess")
        self.assertEqual([site["name"] for site in sites], [SITE])
        return token

    def test_a_fresh_matomo_is_installed_once_and_answers_both_tokens(self) -> None:
        self.assertRegex(_front_page(), INSTALLER_PAGE)
        self.assertFalse(is_installed(URL, request_timeout=60))

        fresh = _bootstrap()
        first = self._assert_token(fresh)
        self.assertIn("[install] Installation finished.", fresh.stderr)

        self.assertNotRegex(_front_page(), INSTALLER_PAGE)
        self.assertTrue(is_installed(URL, request_timeout=60))

        again = _bootstrap()
        second = self._assert_token(again)
        self.assertIn("Skipping installer.", again.stderr)
        self.assertNotIn("Running Matomo web installer", again.stderr)

        self.assertNotEqual(first, second)
        self._assert_token(fresh)
