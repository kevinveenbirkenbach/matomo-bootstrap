import contextlib
import io
import os
import stat
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from matomo_bootstrap.installers.web import failure, settings

STAMP = "20260102-030405"


class _Page:
    url = "http://matomo/index.php?module=Installation&action=systemCheck"

    def title(self) -> str:
        return "Installation"

    def content(self) -> str:
        return "<h1>Prüfung</h1>"

    def screenshot(self, *, full_page: bool) -> bytes:
        return b"picture of the whole page" if full_page else b"picture of a part"


class FailureFilesTest(unittest.TestCase):
    def setUp(self) -> None:
        parent = tempfile.TemporaryDirectory()
        self.addCleanup(parent.cleanup)
        self.folder = Path(parent.name, "debug")
        self.addCleanup(os.umask, os.umask(0))

    def _dump(self) -> str:
        printed = io.StringIO()
        with (
            unittest.mock.patch.object(
                settings, "INSTALLER_DEBUG_DIR", str(self.folder)
            ),
            unittest.mock.patch.object(failure.time, "strftime", return_value=STAMP),
            contextlib.redirect_stderr(printed),
        ):
            failure.dump_failure_artifacts(_Page(), reason="no next page")
        return printed.getvalue()

    def _content(self, suffix: str) -> bytes:
        return Path(self.folder, f"installer-failure-{STAMP}.{suffix}").read_bytes()

    def test_the_files_describe_the_page(self) -> None:
        self._dump()
        self.assertEqual(self._content("png"), b"picture of the whole page")
        self.assertEqual(self._content("html").decode(), "<h1>Prüfung</h1>")
        self.assertEqual(
            self._content("txt").decode(),
            "reason: no next page\n"
            "url: http://matomo/index.php?module=Installation&action=systemCheck\n"
            "title: Installation\n"
            "step_hint: Installation:systemCheck\n",
        )

    def test_only_the_owner_reads_folder_and_files(self) -> None:
        self._dump()
        shown = [self.folder, *self.folder.iterdir()]
        self.assertEqual(len(shown), 4)
        for path in shown:
            with self.subTest(path.name):
                others = stat.S_IRWXG | stat.S_IRWXO
                self.assertEqual(path.stat().st_mode & others, 0)

    def test_a_link_that_is_already_there_is_not_followed(self) -> None:
        self.folder.mkdir()
        target = self.folder.with_name("target")
        target.write_text("kept")
        Path(self.folder, f"installer-failure-{STAMP}.html").symlink_to(target)
        self.assertIn("Could not write HTML snapshot", self._dump())
        self.assertEqual(target.read_text(), "kept")


if __name__ == "__main__":
    unittest.main()
