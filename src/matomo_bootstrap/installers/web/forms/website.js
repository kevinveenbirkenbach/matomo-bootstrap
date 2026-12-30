([siteName, siteUrl, timezoneLabel, ecommerceLabel]) => {
  const form = document.querySelector("form#websitesetupform");
  if (!form) return false;

  const siteNameInput = form.querySelector("input[name='siteName']");
  const siteUrlInput = form.querySelector("input[name='url']");
  if (!siteNameInput || !siteUrlInput) return false;

  siteNameInput.value = siteName;
  siteUrlInput.value = siteUrl;

  const choose = (select, label) => {
    if (!select) return;
    const option = Array.from(select.options).find(
      (candidate) => (candidate.textContent || "").trim() === label,
    );
    if (option) {
      select.value = option.value;
    }
  };

  choose(form.querySelector("select[name='timezone']"), timezoneLabel);
  choose(form.querySelector("select[name='ecommerce']"), ecommerceLabel);

  if (typeof form.requestSubmit === "function") {
    form.requestSubmit();
  } else {
    form.submit();
  }
  return true;
}
