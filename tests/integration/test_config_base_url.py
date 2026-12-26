import argparse
import unittest

from matomo_bootstrap.config import config_from_env_and_args


class BaseUrlWithCredentialsTest(unittest.TestCase):
    def test_refused_without_echoing_the_password(self):
        for url in ("http://admin:s3cret@matomo", "admin:s3cret@matomo"):
            args = argparse.Namespace(
                base_url=url,
                admin_user="admin",
                admin_password="password",
                admin_email="admin@example.org",
            )
            with self.subTest(url=url):
                with self.assertRaises(ValueError) as caught:
                    config_from_env_and_args(args)
                self.assertNotIn("s3cret", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
