import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github/scripts/builder-images.sh"
PINNED = r"^\S+:\S+@sha256:[0-9a-f]{64}$"


class BuilderImagesTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name) / "output"
        self.output.touch()

    def _run(self, working_folder: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(SCRIPT)],
            cwd=working_folder,
            env={**os.environ, "GITHUB_OUTPUT": str(self.output)},
            check=False,
            capture_output=True,
            text=True,
        )

    def test_both_images_are_handed_on_with_their_digest(self) -> None:
        result = self._run(ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)
        outputs = dict(
            line.split("=", 1) for line in self.output.read_text().splitlines()
        )
        self.assertEqual(sorted(outputs), ["binfmt", "buildkit"])
        for name, image in outputs.items():
            with self.subTest(name=name):
                self.assertIn(f"/{name}:", image)
                self.assertRegex(image, PINNED)

    def test_an_unreadable_stack_fails_the_step(self) -> None:
        result = self._run(self.output.parent)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.output.read_text(), "")
