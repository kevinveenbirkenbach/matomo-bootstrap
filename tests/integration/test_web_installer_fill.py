import traceback
import unittest
from unittest.mock import patch

from matomo_bootstrap.installers import web

SECRET = "pa55-not-to-be-printed"


class _RejectingField:
    def click(self, **_kwargs) -> None:
        pass

    def fill(self, value: str) -> None:
        raise TimeoutError(f'Call log:\n  - fill("{value}")')


class TestFailingFill(unittest.TestCase):
    def _printed_error(self, fill) -> str:
        with patch.object(
            web, "_first_present_css_locator", return_value=(_RejectingField(), "css")
        ):
            try:
                fill(None, ["#password"], SECRET)
            except RuntimeError as exc:
                self.assertIsNone(exc.__context__)
                return "".join(
                    traceback.format_exception(type(exc), exc, exc.__traceback__)
                )
        self.fail("no error raised")

    def test_a_required_field_keeps_its_value_out_of_the_error(self) -> None:
        def required(page, selectors, value):
            web._fill_required_input(page, selectors, value, label="password")

        self.assertNotIn(SECRET, self._printed_error(required))

    def test_an_optional_field_keeps_its_value_out_of_the_error(self) -> None:
        self.assertNotIn(SECRET, self._printed_error(web._fill_optional_input))


if __name__ == "__main__":
    unittest.main()
