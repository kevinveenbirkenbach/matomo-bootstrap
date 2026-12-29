import contextlib
import io
import unittest
import unittest.mock

from matomo_bootstrap.installers import web


class _Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def time(self) -> float:
        return self.now


class _Nothing:
    def count(self) -> int:
        return 0


class _HangingButton:
    def __init__(self, page: "_HangingPage") -> None:
        self._page = page

    @property
    def first(self) -> "_HangingButton":
        return self

    def count(self) -> int:
        return 1

    def is_visible(self) -> bool:
        return True

    def click(self, *, timeout: float, trial: bool = False) -> None:
        self._page.timeouts.append(timeout)
        if trial:
            self._page.clock.now += self._page.seconds_until_clickable
            return
        if timeout / 1000 >= self._page.answer_after_s:
            self._page.clock.now += self._page.answer_after_s
            self._page.url = "http://matomo/index.php?action=databaseSetup"
            return
        self._page.clock.now += timeout / 1000
        raise TimeoutError("the next page has not answered")


class _HangingPage:
    url = "http://matomo/index.php?action=systemCheck"

    def __init__(self, clock: _Clock, seconds_until_clickable: float) -> None:
        self.clock = clock
        self.seconds_until_clickable = seconds_until_clickable
        self.answer_after_s = float("inf")
        self.timeouts: list[float] = []

    def get_by_role(self, *_args: object, **_kwargs: object) -> _HangingButton:
        return _HangingButton(self)

    def locator(self, *_args: object) -> _Nothing:
        return _Nothing()

    def wait_for_load_state(self, *_args: object, **_kwargs: object) -> None:
        return

    def wait_for_timeout(self, milliseconds: float) -> None:
        self.clock.now += milliseconds / 1000


class ClickTimeTest(unittest.TestCase):
    def _fail_after(self, *, step_s: float, clickable_after_s: float) -> _HangingPage:
        clock = _Clock()
        page = _HangingPage(clock, clickable_after_s)
        with (
            unittest.mock.patch.object(web, "time", clock),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaisesRegex(RuntimeError, "No next page after"),
        ):
            web._click_next_with_wait(page, timeout_s=step_s)
        self.assertLessEqual(clock.now - 1_000.0, step_s + 0.5)
        return page

    def test_a_click_ends_with_the_step_time(self) -> None:
        self._fail_after(step_s=5, clickable_after_s=0)

    def test_the_click_gets_what_the_check_before_it_left(self) -> None:
        page = self._fail_after(step_s=5, clickable_after_s=1.5)
        self.assertAlmostEqual(page.timeouts[1], 3_500, delta=1)

    def test_the_default_step_time_waits_for_a_page_after_forty_seconds(self) -> None:
        clock = _Clock()
        page = _HangingPage(clock, 0)
        page.answer_after_s = 40
        with (
            unittest.mock.patch.object(web, "time", clock),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            progress = web._click_next_with_wait(
                page, timeout_s=web.INSTALLER_STEP_TIMEOUT_S
            )
        self.assertEqual(progress.step, ":databaseSetup")

    def test_a_used_up_step_never_clicks_without_a_limit(self) -> None:
        page = self._fail_after(step_s=1, clickable_after_s=1.2)
        self.assertAlmostEqual(page.timeouts[0], 1_000, delta=1)
        self.assertTrue(all(timeout > 0 for timeout in page.timeouts))


if __name__ == "__main__":
    unittest.main()
