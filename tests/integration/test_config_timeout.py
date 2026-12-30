import argparse
import os
import unittest
from unittest.mock import patch

from matomo_bootstrap.config import config_from_env_and_args

GIVEN = {
    "base_url": "http://matomo",
    "admin_user": "admin",
    "admin_password": "password",
    "admin_email": "admin@example.org",
}


def _timeout(environment: dict[str, str], **options) -> int:
    with patch.dict(os.environ, environment, clear=True):
        args = argparse.Namespace(**GIVEN, **options)
        return config_from_env_and_args(args).timeout


class TimeoutTest(unittest.TestCase):
    def test_the_option_wins_over_the_environment(self) -> None:
        self.assertEqual(_timeout({"MATOMO_TIMEOUT": "41"}, timeout=42), 42)
        self.assertEqual(_timeout({"MATOMO_TIMEOUT": "41"}, timeout=None), 41)

    def test_an_empty_variable_counts_as_not_set(self) -> None:
        self.assertEqual(_timeout({"MATOMO_TIMEOUT": ""}), _timeout({}))

    def test_a_value_that_is_no_number_is_named_with_its_variable(self) -> None:
        with self.assertRaisesRegex(ValueError, "MATOMO_TIMEOUT.*'soon'"):
            _timeout({"MATOMO_TIMEOUT": "soon"})


if __name__ == "__main__":
    unittest.main()
