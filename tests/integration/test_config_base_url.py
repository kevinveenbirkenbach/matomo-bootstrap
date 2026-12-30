import argparse
import contextlib
import io
import traceback
import unittest
import unittest.mock

from matomo_bootstrap.config import config_from_env_and_args
from matomo_bootstrap.http import HttpClient
from matomo_bootstrap.installers.web import detection
from matomo_bootstrap.installers.web.detection import wait_http
from matomo_bootstrap.matomo_api import MatomoApi


def _config(url: str):
    return config_from_env_and_args(
        argparse.Namespace(
            base_url=url,
            admin_user="admin",
            admin_password="password",
            admin_email="admin@example.org",
        )
    )


class BaseUrlWithCredentialsTest(unittest.TestCase):
    def test_refused_without_echoing_the_password(self):
        for url in (
            "http://admin:s3cret@matomo",
            "admin:s3cret@matomo",
            "admin:s3cret@matomo/path",
            "admin:12/s3cret@matomo",
            "admin:pa://s3cret@matomo",
            "http://admin:s3cret/x@matomo",
            "http://admin:s3cret?x@matomo",
            "http://admin:/s3cret@matomo",
            "http://admin:#s3cret@matomo",
            "http://admin:s3cret%40matomo",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError) as caught:
                    _config(url)
                self.assertNotIn("s3cret", str(caught.exception))

    def test_messages_about_the_address_end_at_the_port(self):
        url = "http://team/admin:s3cret@matomo"
        printed = io.StringIO()
        with contextlib.redirect_stderr(printed):
            with self.assertRaises(RuntimeError) as caught:
                wait_http(_config(url).base_url, timeout=0, request_timeout=1)
        self.assertIn("http://team", printed.getvalue())
        self.assertNotIn("s3cret", printed.getvalue() + str(caught.exception))

    def test_an_address_the_client_refuses_is_not_quoted(self):
        url = _config("http://127.0.0.1:1/admin:s3cret@matomo bad").base_url
        calls = {
            "wait": lambda: wait_http(url, timeout=0.5, request_timeout=1),
            "installed": lambda: detection.is_installed(url, request_timeout=1),
            "ready": MatomoApi(client=HttpClient(url, timeout=20)).assert_ready,
        }
        for name, call in calls.items():
            with (
                self.subTest(name),
                unittest.mock.patch.object(detection, "INSTALLED_CHECK_PAUSE_S", 0),
            ):
                printed = io.StringIO()
                with contextlib.redirect_stderr(printed):
                    with self.assertRaises(RuntimeError) as caught:
                        call()
                shown = "".join(traceback.format_exception(caught.exception))
                self.assertNotIn("s3cret", printed.getvalue() + shown)

    def test_an_at_sign_after_the_host_names_no_user(self):
        for url in (
            "http://host/tenant@corp/matomo",
            "https://host:8443/tenant@corp",
            "http://[::1]:8080/a@b",
            "http://host?mail=a@b",
        ):
            with self.subTest(url=url):
                self.assertEqual(_config(url).base_url, url)


if __name__ == "__main__":
    unittest.main()
