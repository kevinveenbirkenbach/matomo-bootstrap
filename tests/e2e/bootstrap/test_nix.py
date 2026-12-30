import re
import subprocess
import unittest

from _environment import values

E2E = values("e2e.env")
PASSED_ON = (
    "MATOMO_URL",
    "MATOMO_ADMIN_USER",
    "MATOMO_ADMIN_PASSWORD",
    "MATOMO_ADMIN_EMAIL",
)
TOKEN_RE = re.compile(r"^[a-f0-9]{32,64}$")


class TestMatomoBootstrapE2ENix(unittest.TestCase):
    def test_bootstrap_creates_api_token_via_nix(self) -> None:
        passed_on = [
            word for name in PASSED_ON for word in ("--env", f"{name}={E2E[name]}")
        ]
        cmd = [
            "docker",
            "compose",
            "--env-file",
            "stack/default.env",
            "-f",
            "tests/e2e/docker-compose.yml",
            "run",
            "--rm",
            "--no-deps",
            "-T",
            *passed_on,
            "nix",
            "sh",
            "-l",
            "tests/e2e/bootstrap/nix.sh",
        ]

        result = subprocess.run(
            cmd,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if result.returncode != 0:
            self.fail(
                "nix bootstrap command failed\n"
                f"exit={result.returncode}\n"
                f"stdout:\n{result.stdout}\n"
                f"stderr:\n{result.stderr}"
            )

        stdout_lines = [
            line.strip() for line in result.stdout.splitlines() if line.strip()
        ]
        token = stdout_lines[-1] if stdout_lines else ""
        self.assertRegex(
            token,
            TOKEN_RE,
            f"Expected token on last stdout line, got stdout={result.stdout!r}",
        )


if __name__ == "__main__":
    unittest.main()
