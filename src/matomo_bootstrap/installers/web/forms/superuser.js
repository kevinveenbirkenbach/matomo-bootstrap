([user, password, email]) => {
  const form =
    document.querySelector("form#generalsetupform") ||
    document.querySelector("form[action*='setupSuperUser']") ||
    document.querySelector("form[action*='action=setupSuperUser']");
  if (!form) return false;

  const pick = (selectors) => {
    for (const selector of selectors) {
      const candidate = form.querySelector(selector);
      if (candidate) return candidate;
    }
    return null;
  };

  const loginInput = pick([
    "input[name='login']",
    "input#login",
    "input[id^='login-']",
    "input[name*='login']",
    "input[name*='user']",
    "input[type='text']",
  ]);
  const passwordInput = pick([
    "input[name='password']",
    "input#password",
    "input[id^='password-']",
    "input[type='password']:not([name='password_bis'])",
    "input[type='password']",
  ]);
  const repeatPasswordInput = pick([
    "input[name='password_bis']",
    "input#password_bis",
    "input[id^='password_bis-']",
    "input[name*='repeat']",
  ]);
  const emailInput = pick([
    "input[name='email']",
    "input#email",
    "input[id^='email-']",
    "input[type='email']",
    "input[name*='mail']",
  ]);

  if (!loginInput || !passwordInput || !emailInput) return false;

  const setValue = (element, value) => {
    element.value = value;
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
  };

  setValue(loginInput, user);
  setValue(passwordInput, password);
  if (repeatPasswordInput) {
    setValue(repeatPasswordInput, password);
  }
  setValue(emailInput, email);

  const submit = form.querySelector("button[type='submit'],input[type='submit']");
  if (submit) {
    submit.click();
    return true;
  }

  if (typeof form.requestSubmit === "function") {
    form.requestSubmit();
  } else {
    form.submit();
  }
  return true;
}
