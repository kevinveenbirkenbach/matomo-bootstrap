from __future__ import annotations

NEXT_BUTTONS = (
    ("link", "Next »"),
    ("button", "Next »"),
    ("link", "Next"),
    ("button", "Next"),
    ("link", "Continue"),
    ("button", "Continue"),
    ("link", "Proceed"),
    ("button", "Proceed"),
    ("link", "Start Installation"),
    ("button", "Start Installation"),
    ("link", "Weiter"),
    ("button", "Weiter"),
    ("link", "Fortfahren"),
    ("button", "Fortfahren"),
)
CONTINUE_TO_MATOMO_BUTTONS = (
    ("button", "Continue to Matomo »"),
    ("button", "Continue to Matomo"),
    ("link", "Continue to Matomo »"),
    ("link", "Continue to Matomo"),
)
ERASE_TABLES_BUTTONS = (
    ("link", "Delete the detected tables »"),
    ("button", "Delete the detected tables »"),
    ("link", "Delete the detected tables"),
    ("button", "Delete the detected tables"),
)
ERASE_TABLES_CSS = "#eraseAllTables"

SUPERUSER_LOGIN = (
    "#login-0",
    "#login",
    "input[name='login']",
    "form#generalsetupform input[name='login']",
)
SUPERUSER_FORM = (
    "form#generalsetupform",
    "form[action*='setupSuperUser']",
    "form[action*='action=setupSuperUser']",
)
SUPERUSER_PASSWORD = (
    "#password-0",
    "#password",
    "input[name='password']",
    "form#generalsetupform input[name='password']",
)
SUPERUSER_PASSWORD_REPEAT = (
    "#password_bis-0",
    "#password_bis",
    "input[name='password_bis']",
    "form#generalsetupform input[name='password_bis']",
)
SUPERUSER_EMAIL = (
    "#email-0",
    "#email",
    "input[name='email']",
    "form#generalsetupform input[name='email']",
)
SUPERUSER_SUBMIT = (
    "#submit-0",
    "#submit",
    "form#generalsetupform button[type='submit']",
    "form#generalsetupform input[type='submit']",
)

WEBSITE_NAME = (
    "#siteName-0",
    "#siteName",
    "input[name='siteName']",
    "form#websitesetupform input[name='siteName']",
)
WEBSITE_URL = (
    "#url-0",
    "#url",
    "input[name='url']",
    "form#websitesetupform input[name='url']",
)

WARNINGS = (
    ".warning",
    ".alert.alert-danger",
    ".alert.alert-warning",
    ".notification",
    ".message_container",
    "#notificationContainer",
    ".system-check-error",
    ".system-check-warning",
    ".form-errors",
    ".error",
    ".errorMessage",
    ".invalid-feedback",
    ".help-block.error",
    ".ui-state-error",
    ".alert-danger",
    ".alert-warning",
    "[role='alert']",
)
INVALID_FIELDS = "[aria-invalid='true']"
