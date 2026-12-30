import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[2] / ".github/scripts/propose-flake-lock.sh"
BRANCH = "update/flake-lock"


class ProposeFlakeLockTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.clone = self.root / "clone"
        self.calls = self.root / "calls"
        self.newest = self.root / "newest"
        self.newest.touch()
        self.env = {
            **os.environ,
            "PATH": f"{HERE}{os.pathsep}{os.environ['PATH']}",
            "GH_CALLS": str(self.calls),
            "GH_NEWEST": str(self.newest),
            "GH_RUNS": "0",
            "GITHUB_REPOSITORY": "owner/project",
            "GITHUB_REPOSITORY_OWNER": "owner",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        self._git("init", "--quiet", "--bare", "remote", cwd=self.root)
        self._git("clone", "--quiet", "remote", "clone", cwd=self.root)
        self._git("config", "user.name", "Test")
        self._git("config", "user.email", "test@example.org")
        self._git("switch", "--quiet", "--create", "main")
        self._write("old")
        self._git("add", "flake.lock")
        self._git("commit", "--quiet", "--message", "first")
        self._git("push", "--quiet", "origin", "main")

    def _git(self, *words: str, cwd: Path | None = None) -> str:
        return subprocess.run(
            ["git", *words],
            cwd=cwd or self.clone,
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def _write(self, content: str) -> None:
        (self.clone / "flake.lock").write_text(content)

    def _propose(self, content: str) -> list[str]:
        """Returns: what the script asked gh for this flake.lock on main."""
        self._git("switch", "--quiet", "main")
        branches = self._git("branch", "--list", BRANCH)
        if branches:
            self._git("branch", "--quiet", "--delete", "--force", BRANCH)
        self._write(content)
        self.calls.write_text("")
        subprocess.run(
            [str(SCRIPT)],
            cwd=self.clone,
            env=self.env,
            check=True,
            capture_output=True,
        )
        return self.calls.read_text().splitlines()

    def _proposed(self) -> str:
        return self._git("show", f"{BRANCH}:flake.lock", cwd=self.root / "remote")

    def _newest_is(self, state: str) -> None:
        head = self._git("rev-parse", BRANCH, cwd=self.root / "remote")
        self.newest.write_text(f"{state} {head}\n")

    def test_an_unchanged_lock_proposes_nothing(self) -> None:
        self.assertEqual(self._propose("old"), [])
        self.assertEqual(self._git("ls-remote", "origin", BRANCH), "")

    def test_a_new_lock_gets_a_pull_request_and_its_checks(self) -> None:
        calls = self._propose("new")
        self.assertEqual(calls, ["api pulls", "pr create", "workflow run"])
        self.assertEqual(self._proposed(), "new")

    def test_the_same_lock_is_proposed_only_once(self) -> None:
        self._propose("new")
        self.env["GH_RUNS"] = "1"
        for state in ("open", "closed"):
            with self.subTest(state=state):
                self._newest_is(state)
                self.assertEqual(self._propose("new"), ["api pulls", "run list"])

    def test_checks_that_never_started_are_started_for_an_open_pull_request(
        self,
    ) -> None:
        self._propose("new")
        self._newest_is("open")
        self.assertEqual(
            self._propose("new"), ["api pulls", "run list", "workflow run"]
        )
        self._newest_is("closed")
        self.assertEqual(self._propose("new"), ["api pulls", "run list"])

    def test_a_proposal_that_cannot_be_read_stops_the_run(self) -> None:
        self.newest.write_text(f"closed {'1' * 40}\n")
        with self.assertRaises(subprocess.CalledProcessError):
            self._propose("new")
        self.assertEqual(self.calls.read_text().splitlines(), ["api pulls"])
        self.assertEqual(self._git("ls-remote", "origin", BRANCH), "")

    def test_a_newer_lock_renews_the_open_pull_request(self) -> None:
        self._propose("new")
        self._newest_is("open")
        self.assertEqual(self._propose("newer"), ["api pulls", "workflow run"])
        self.assertEqual(self._proposed(), "newer")


if __name__ == "__main__":
    unittest.main()
