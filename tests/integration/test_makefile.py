import os
import subprocess
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _commands(environment: dict[str, str], *values: str) -> str:
    return subprocess.run(
        ["make", "--dry-run", "test-integration", "image-push", *values],
        cwd=ROOT,
        env={"PATH": os.environ["PATH"], **environment},
        check=True,
        capture_output=True,
        text=True,
    ).stdout


class MakefileValuesTest(unittest.TestCase):
    def test_without_a_value_the_defaults_count(self) -> None:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
        commands = _commands({})
        self.assertIn("python3 -m unittest", commands)
        self.assertIn(f"matomo-bootstrap:{project['version']}\n", commands)

    def test_the_environment_wins_over_the_defaults(self) -> None:
        commands = _commands({"PYTHON": "my-python", "IMAGE_VERSION": "9.9.9"})
        self.assertIn("my-python -m unittest", commands)
        self.assertIn("matomo-bootstrap:9.9.9\n", commands)

    def test_a_value_behind_the_target_wins_over_the_environment(self) -> None:
        commands = _commands({"IMAGE_NAME": "env/image"}, "IMAGE_NAME=line/image")
        self.assertIn("line/image:", commands)
        self.assertNotIn("env/image:", commands)


if __name__ == "__main__":
    unittest.main()
