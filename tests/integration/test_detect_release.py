import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / ".github/scripts/detect-release.sh"


class DetectReleaseTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.origin = self.root / "origin"
        self.checkout = self.root / "checkout"
        self.environment = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "test",
            "GIT_AUTHOR_EMAIL": "test@example.org",
            "GIT_COMMITTER_NAME": "test",
            "GIT_COMMITTER_EMAIL": "test@example.org",
        }
        self._git(self.root, "init", "-q", "-b", "main", str(self.origin))

    def _git(self, folder: Path, *words: str) -> str:
        return subprocess.run(
            ["git", *words],
            cwd=folder,
            env=self.environment,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def _commit(self, tag: str) -> None:
        self._git(self.origin, "commit", "-q", "--allow-empty", "-m", tag)
        self._git(self.origin, "tag", tag)

    def _side_branch(self, tag: str) -> None:
        self._git(self.origin, "switch", "-q", "-c", "side")
        self._commit(tag)
        self._git(self.origin, "switch", "-q", "main")

    def _run(self, pushed_tag: str) -> subprocess.CompletedProcess:
        self._git(self.root, "clone", "-q", str(self.origin), str(self.checkout))
        return self._run_in_checkout(pushed_tag)

    def _run_in_checkout(
        self, pushed_tag: str, pushed_commit: str = ""
    ) -> subprocess.CompletedProcess:
        pushed_commit = pushed_commit or self._git(
            self.checkout, "rev-parse", pushed_tag
        )
        output = self.root / "output"
        output.write_text("")
        result = subprocess.run(
            ["bash", str(SCRIPT)],
            cwd=self.checkout,
            env={
                **self.environment,
                "GITHUB_REF_NAME": pushed_tag,
                "GITHUB_SHA": pushed_commit,
                "GITHUB_OUTPUT": str(output),
            },
            capture_output=True,
            text=True,
            check=False,
        )
        result.outputs = output.read_text().splitlines()
        return result

    def _assert_released(self, pushed_tag: str) -> None:
        result = self._run(pushed_tag)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.outputs, ["is_semver_tag=true", f"version_tag={pushed_tag}"]
        )

    def _assert_not_released(self, pushed_tag: str) -> None:
        result = self._run(pushed_tag)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.outputs, ["is_semver_tag=false", "version_tag="])

    def test_the_newest_tag_on_main_is_released(self) -> None:
        self._commit("v1.9.0")
        self._commit("v1.10.0")
        self._assert_released("v1.10.0")

    def test_a_higher_tag_outside_main_does_not_stop_a_release(self) -> None:
        self._commit("v1.0.0")
        self._side_branch("v9.0.0")
        self._commit("v1.0.1")
        self._assert_released("v1.0.1")

    def test_a_tag_outside_main_is_not_released(self) -> None:
        self._commit("v1.0.0")
        self._side_branch("v9.0.0")
        self._assert_not_released("v9.0.0")

    def test_a_tag_moved_since_the_push_is_not_released(self) -> None:
        self._commit("v0.9.0")
        self._side_branch("v1.0.0")
        side = self._git(self.origin, "rev-parse", "v1.0.0")
        self._git(self.origin, "tag", "-f", "v1.0.0", "main")
        self._git(self.root, "clone", "-q", str(self.origin), str(self.checkout))
        result = self._run_in_checkout("v1.0.0", side)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.outputs, ["is_semver_tag=false", "version_tag="])

    def test_an_annotated_tag_is_released_by_its_tag_object(self) -> None:
        self._commit("v1.0.0")
        self._git(self.origin, "tag", "-f", "-a", "-m", "v1.0.0", "v1.0.0")
        self._assert_released("v1.0.0")

    def test_an_older_tag_is_not_released(self) -> None:
        self._commit("v1.0.0")
        self._commit("v1.0.1")
        self._assert_not_released("v1.0.0")

    def test_a_tag_that_is_no_version_is_not_released(self) -> None:
        self._commit("v1.0.0")
        self._commit("v2.0.0-rc1")
        self._assert_not_released("v2.0.0-rc1")

    def test_a_missing_main_fails_the_step(self) -> None:
        self._commit("v1.0.0")
        self._git(self.root, "clone", "-q", str(self.origin), str(self.checkout))
        self._git(self.checkout, "update-ref", "-d", "refs/remotes/origin/main")
        self._git(self.checkout, "config", "--unset-all", "remote.origin.fetch")
        result = self._run_in_checkout("v1.0.0")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.outputs, [])


if __name__ == "__main__":
    unittest.main()
