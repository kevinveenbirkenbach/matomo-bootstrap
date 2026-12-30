import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / ".github/scripts/playwright-versions.sh"
IMAGE = "FROM mcr.microsoft.com/playwright/python:v{}-noble@sha256:0 AS base\n"


class PlaywrightVersionsTest(unittest.TestCase):
    def _run(self, package: str, image: str) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "requirements").mkdir()
            Path(folder, "requirements/runtime.txt").write_text(package)
            Path(folder, "Dockerfile").write_text(image)
            return subprocess.run(
                [str(SCRIPT)], cwd=folder, capture_output=True, text=True
            )

    def test_one_version_passes(self) -> None:
        run = self._run("playwright==9.8.7 \\\n", IMAGE.format("9.8.7"))
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_a_package_or_an_image_that_moved_alone_fails(self) -> None:
        moved = [
            ("playwright==9.9.0 \\\n", IMAGE.format("9.8.7")),
            ("playwright==9.8.7 \\\n", IMAGE.format("9.8.70")),
        ]
        for package, image in moved:
            with self.subTest(package=package, image=image):
                self.assertEqual(self._run(package, image).returncode, 1)

    def test_files_without_a_readable_version_fail(self) -> None:
        self.assertEqual(self._run("greenlet==1.0\n", "FROM scratch\n").returncode, 1)


if __name__ == "__main__":
    unittest.main()
