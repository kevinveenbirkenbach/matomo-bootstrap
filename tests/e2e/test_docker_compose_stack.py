import ipaddress
import json
import os
import subprocess
import time
import unittest
import urllib.request
from string import Template
from typing import NamedTuple

from _environment import values

STACK = values("stack.env")


class _Stack(NamedTuple):
    files: tuple[str, ...]
    port: str
    wait_timeout_s: int
    attempts: int
    url: str

    def compose(self, *words: str) -> subprocess.CompletedProcess:
        files = [word for file in self.files for word in ("-f", file)]
        return subprocess.run(
            ["docker", "compose", *files, *words],
            env={**os.environ, "MATOMO_PORT": self.port},
            capture_output=True,
            text=True,
        )

    def config(self, *words: str) -> str:
        shown = self.compose("config", *words)
        shown.check_returncode()
        return shown.stdout


ROOT_STACK = _Stack(
    files=(STACK["MATOMO_STACK_COMPOSE_FILE"],),
    port=STACK["MATOMO_PORT"],
    wait_timeout_s=int(STACK["MATOMO_STACK_WAIT_TIMEOUT"]),
    attempts=2,
    url=Template(STACK["MATOMO_STACK_URL"]).substitute(STACK),
)
SLOW_STACK = _Stack(
    files=(*ROOT_STACK.files, STACK["MATOMO_STACK_SLOW_COMPOSE_FILE"]),
    port=STACK["MATOMO_SLOW_PORT"],
    wait_timeout_s=int(STACK["MATOMO_SLOW_STACK_WAIT_TIMEOUT"]),
    attempts=3,
    url=Template(STACK["MATOMO_SLOW_STACK_URL"]).substitute(STACK),
)
E2E_STACK = ROOT_STACK._replace(files=("tests/e2e/docker-compose.yml",))


def _output(run: subprocess.CompletedProcess) -> str:
    return f"rc={run.returncode}\nstdout:\n{run.stdout}\nstderr:\n{run.stderr}"


def _wait_for_http_any_status(url: str, timeout_s: int) -> None:
    deadline = time.time() + timeout_s
    last_exc: Exception | None = None

    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                resp.read(64)
            return
        except Exception as exc:
            last_exc = exc
            time.sleep(1)

    raise RuntimeError(f"Matomo did not become reachable at {url} ({last_exc})")


def _extract_service_block(compose_config: str, service_name: str) -> str:
    lines = compose_config.splitlines()
    marker = f"  {service_name}:"
    start = -1
    for idx, line in enumerate(lines):
        if line == marker:
            start = idx
            break
    if start < 0:
        raise AssertionError(
            f"service block not found in compose config: {service_name}"
        )

    end = len(lines)
    for idx in range(start + 1, len(lines)):
        line = lines[idx]
        if line.startswith("  ") and not line.startswith("    "):
            end = idx
            break

    return "\n".join(lines[start:end])


class TestRootDockerComposeStack(unittest.TestCase):
    def setUp(self) -> None:
        ROOT_STACK.compose("down", "-v")

    def tearDown(self) -> None:
        ROOT_STACK.compose("down", "-v")

    def _bootstrap(self, stack: _Stack) -> subprocess.CompletedProcess:
        runs: list[subprocess.CompletedProcess] = []
        for _ in range(stack.attempts):
            runs.append(stack.compose("run", "--rm", "bootstrap"))
            if runs[-1].returncode == 0:
                return runs[-1]
            time.sleep(5)

        matomo = stack.compose("logs", "--no-color", "--tail=250", "matomo")
        db = stack.compose("logs", "--no-color", "--tail=200", "db")
        attempts = "\n\n".join(
            f"[attempt {number}] {_output(run)}" for number, run in enumerate(runs, 1)
        )
        self.fail(
            "bootstrap container failed after retry.\n"
            f"{attempts}\n\n"
            f"[matomo logs]\n{matomo.stdout}\n{matomo.stderr}\n\n"
            f"[db logs]\n{db.stdout}\n{db.stderr}"
        )

    def _assert_stack_bootstraps_and_token_works(self, stack: _Stack) -> None:
        build = stack.compose("build", "bootstrap")
        self.assertEqual(build.returncode, 0, f"compose build failed\n{_output(build)}")
        up = stack.compose("up", "-d", "db", "matomo")
        self.assertEqual(up.returncode, 0, f"compose up failed\n{_output(up)}")
        _wait_for_http_any_status(stack.url + "/", stack.wait_timeout_s)

        boot = self._bootstrap(stack)
        token = boot.stdout.strip()
        self.assertRegex(
            token,
            r"^[a-f0-9]{32,64}$",
            f"Expected token_auth on stdout, got {_output(boot)}",
        )

        api_url = (
            f"{stack.url}/index.php"
            f"?module=API&method=SitesManager.getSitesWithAtLeastViewAccess"
            f"&format=json&token_auth={token}"
        )
        with urllib.request.urlopen(api_url, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))

        self.assertIsInstance(data, list)

    def test_root_docker_compose_yml_stack_bootstraps_and_token_works(self) -> None:
        self._assert_stack_bootstraps_and_token_works(ROOT_STACK)

    def test_root_docker_compose_yml_stack_bootstraps_under_resource_pressure(
        self,
    ) -> None:
        self._assert_stack_bootstraps_and_token_works(SLOW_STACK)


class TestRootDockerComposeDefinition(unittest.TestCase):
    def test_bootstrap_service_waits_for_healthy_matomo_and_has_readiness_knobs(
        self,
    ) -> None:
        cfg = ROOT_STACK.config()
        bootstrap_block = _extract_service_block(cfg, "bootstrap")

        self.assertIn("depends_on:", bootstrap_block)
        self.assertIn("matomo:", bootstrap_block)
        self.assertIn("condition: service_healthy", bootstrap_block)
        self.assertIn("MATOMO_INSTALLER_READY_TIMEOUT_S:", bootstrap_block)
        self.assertIn("MATOMO_INSTALLER_STEP_TIMEOUT_S:", bootstrap_block)
        self.assertIn("MATOMO_INSTALLER_STEP_DEADLINE_S:", bootstrap_block)
        self.assertIn("MATOMO_INSTALLER_TABLES_CREATION_TIMEOUT_S:", bootstrap_block)
        self.assertIn("MATOMO_INSTALLER_TABLES_ERASE_TIMEOUT_S:", bootstrap_block)

        matomo_block = _extract_service_block(cfg, "matomo")
        self.assertIn("healthcheck:", matomo_block)
        self.assertIn("curl -fsS http://127.0.0.1/ >/dev/null || exit 1", matomo_block)

    def _assert_matomo_published_on_loopback(self, stack: _Stack) -> None:
        services = json.loads(stack.config("--format", "json"))["services"]
        published = services["matomo"]["ports"]
        self.assertTrue(published, f"{stack.files}: matomo publishes no port")
        for mapping in published:
            message = (
                f"{stack.files}: the Matomo installer must not be reachable from "
                "other machines. Whoever submits its superuser form before bootstrap "
                f"does becomes superuser (mapping={mapping})."
            )
            self.assertEqual(mapping["published"], stack.port)
            self.assertIn("host_ip", mapping, message)
            address = ipaddress.ip_address(mapping["host_ip"])
            self.assertTrue(address.is_loopback, message)

    def test_matomo_installer_is_published_on_loopback_only(self) -> None:
        self._assert_matomo_published_on_loopback(ROOT_STACK)

    def test_e2e_matomo_installer_is_published_on_loopback_only(self) -> None:
        self._assert_matomo_published_on_loopback(E2E_STACK)

    def test_slow_override_sets_tight_resources_and_longer_timeouts(self) -> None:
        cfg = SLOW_STACK.config()

        matomo_block = _extract_service_block(cfg, "matomo")
        self.assertIn("cpus: 0.35", matomo_block)
        self.assertIn('mem_limit: "402653184"', matomo_block)
        self.assertIn("start_period: 2m0s", matomo_block)

        db_block = _extract_service_block(cfg, "db")
        self.assertIn("cpus: 0.35", db_block)
        self.assertIn('mem_limit: "335544320"', db_block)

        bootstrap_block = _extract_service_block(cfg, "bootstrap")
        self.assertIn("MATOMO_INSTALLER_STEP_TIMEOUT_S:", bootstrap_block)
        self.assertIn("MATOMO_INSTALLER_STEP_DEADLINE_S:", bootstrap_block)
        self.assertIn("MATOMO_INSTALLER_READY_TIMEOUT_S:", bootstrap_block)


if __name__ == "__main__":
    unittest.main()
