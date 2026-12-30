import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "venv.sh"


class VenvScriptTest(unittest.TestCase):
    def setUp(self) -> None:
        parent = tempfile.TemporaryDirectory()
        self.addCleanup(parent.cleanup)
        self.venv = Path(parent.name, "venv")
        self.bin = self.venv / "bin"

    def _run(self) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(SCRIPT), str(self.venv), sys.executable],
            capture_output=True,
            text=True,
        )

    def _assert_makes_it_work(self) -> None:
        run = self._run()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        for command in (["python", "-V"], ["python3", "-V"], ["pip", "--version"]):
            subprocess.run(
                [self.bin / command[0], command[1]], check=True, capture_output=True
            )

    def test_a_missing_environment_is_created(self) -> None:
        self._assert_makes_it_work()

    def test_lost_python_links_and_a_missing_pip_are_repaired(self) -> None:
        subprocess.run(
            [sys.executable, "-m", "venv", "--without-pip", self.venv], check=True
        )
        newest = f"python3.{sys.version_info.minor}"
        (self.bin / newest).unlink()
        (self.bin / newest).symlink_to(Path(sys.executable).resolve())
        for name in ("python", "python3"):
            (self.bin / name).unlink()
            (self.bin / name).symlink_to("python-that-is-gone")

        self._assert_makes_it_work()

    def test_an_environment_without_any_python_is_named(self) -> None:
        for folder in (self.venv, self.bin):
            with self.subTest(folder=folder.name):
                folder.mkdir()
                run = self._run()
                self.assertEqual(run.returncode, 2, run.stderr)
                self.assertIn("Could not repair", run.stdout)


if __name__ == "__main__":
    unittest.main()
