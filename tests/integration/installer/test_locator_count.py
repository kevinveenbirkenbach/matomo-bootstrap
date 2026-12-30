import unittest

from matomo_bootstrap.installers.web.clicks import click_next_with_wait
from matomo_bootstrap.installers.web.forms.superuser import (
    wait_for_superuser_login_field,
)
from matomo_bootstrap.installers.web.locators import count_locator


class _FlakyLocator:
    def __init__(self, outcomes):
        self._outcomes = list(outcomes)
        self.calls = 0

    def count(self) -> int:
        self.calls += 1
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return int(outcome)


class _Locator:
    def __init__(self, count_value: int):
        self._count_value = count_value

    def count(self) -> int:
        return self._count_value

    @property
    def first(self):
        return self

    def is_visible(self) -> bool:
        return self._count_value > 0


class _SuperuserPage:
    def __init__(self, *, reveals: str, reveal_after_wait_calls: int | None):
        self.url = "http://matomo/index.php?action=setupSuperUser&module=Installation"
        self.visible: set[str] = set()
        self._reveals = reveals
        self._reveal_after_wait_calls = reveal_after_wait_calls
        self._wait_calls = 0

    def locator(self, selector: str):
        return _Locator(int(selector in self.visible))

    def get_by_role(self, role: str, name: str):
        return _Locator(0)

    def get_by_text(self, *_args, **_kwargs):
        return _Locator(0)

    def title(self) -> str:
        return "setupSuperUser"

    def wait_for_load_state(self, *_args, **_kwargs):
        return None

    def wait_for_timeout(self, *_args, **_kwargs):
        self._wait_calls += 1
        if (
            self._reveal_after_wait_calls is not None
            and self._wait_calls >= self._reveal_after_wait_calls
        ):
            self.visible.add(self._reveals)


class TestWebInstallerLocatorCountIntegration(unittest.TestCase):
    def test_retries_transient_navigation_error(self) -> None:
        locator = _FlakyLocator(
            [
                RuntimeError(
                    "Locator.count: Execution context was destroyed, most likely because of a navigation"
                ),
                RuntimeError(
                    "Locator.count: Execution context was destroyed, most likely because of a navigation"
                ),
                1,
            ]
        )

        result = count_locator(locator, timeout_s=0.5, retry_interval_s=0.0)

        self.assertEqual(result, 1)
        self.assertEqual(locator.calls, 3)

    def test_raises_non_transient_error_without_retry(self) -> None:
        locator = _FlakyLocator([RuntimeError("Locator is not attached to DOM")])

        with self.assertRaises(RuntimeError):
            count_locator(locator, timeout_s=0.5, retry_interval_s=0.0)

        self.assertEqual(locator.calls, 1)

    def _assert_progress_when_revealed(self, selector: str) -> None:
        page = _SuperuserPage(reveals=selector, reveal_after_wait_calls=1)

        step = click_next_with_wait(page, timeout_s=1).step

        self.assertEqual(step, "Installation:setupSuperUser")
        self.assertIn(selector, page.visible)

    def test_click_next_wait_treats_login_form_as_progress(self) -> None:
        self._assert_progress_when_revealed("#login-0")

    def test_click_next_wait_treats_named_login_form_as_progress(self) -> None:
        self._assert_progress_when_revealed("input[name='login']")

    def test_click_next_wait_treats_superuser_form_container_as_progress(self) -> None:
        self._assert_progress_when_revealed("form#generalsetupform")

    def _assert_waits_for(self, selector: str) -> None:
        page = _SuperuserPage(reveals=selector, reveal_after_wait_calls=4)

        visible = wait_for_superuser_login_field(
            page,
            timeout_s=1.0,
            poll_interval_ms=1,
        )

        self.assertTrue(visible)
        self.assertIn(selector, page.visible)

    def test_wait_for_superuser_login_field_allows_delayed_form(self) -> None:
        self._assert_waits_for("#login-0")

    def test_wait_for_superuser_login_field_allows_delayed_form_container(self) -> None:
        self._assert_waits_for("form#generalsetupform")

    def test_wait_for_superuser_login_field_times_out_when_absent(self) -> None:
        page = _SuperuserPage(reveals="#login-0", reveal_after_wait_calls=None)

        visible = wait_for_superuser_login_field(
            page,
            timeout_s=0.01,
            poll_interval_ms=1,
        )

        self.assertFalse(visible)


if __name__ == "__main__":
    unittest.main()
