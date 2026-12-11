# Adding a provider fetcher

Provider fetchers are deliberately small, read-only adapters. They log in to a
utility portal, navigate to the billing page, and download the newest bill PDF.
They must never submit payments, change account settings, or create tenant
charges.

## 1. Create the provider module

Copy `fetchers/example_provider.py` to a descriptive module name, then set a
unique CLI name and environment-variable prefix:

```python
from pathlib import Path

from fetchers.base import BaseFetcher, register


@register
class AcmeEnergyFetcher(BaseFetcher):
    name = "acme-energy"
    env_prefix = "ACME_ENERGY"

    def login(self, page) -> None:
        page.goto(self.credentials.url)
        page.get_by_label("Email").fill(self.credentials.username)
        page.get_by_label("Password").fill(self.credentials.password)
        page.get_by_role("button", name="Sign in").click()
        page.get_by_role("heading", name="Account overview").wait_for()

    def download_latest_bill(self, page, download_dir: Path) -> Path:
        page.get_by_role("link", name="Bills").click()
        with page.expect_download() as download_info:
            page.get_by_role("link", name="Download PDF").first.click()
        download = download_info.value
        target = download_dir / (
            download.suggested_filename or f"{self.name}_bill.pdf"
        )
        download.save_as(target)
        return target
```

Prefer role, label, and visible-text locators over brittle generated CSS class
names. After submitting the login form, wait for an element that is only present
on an authenticated page; `networkidle` alone does not prove that login worked.

## 2. Register the module

Import the new module in `fetchers/__init__.py` so its `@register` decorator runs:

```python
from fetchers import acme_energy  # noqa: E402,F401
```

Confirm that the CLI can discover it:

```bash
utility-split --list-providers
```

## 3. Configure credentials locally

Add placeholders to your local `.env`; never put real values in a committed
file:

```dotenv
ACME_ENERGY_URL=https://portal.example.invalid/login
ACME_ENERGY_USERNAME=replace-me
ACME_ENERGY_PASSWORD=replace-me
```

`BaseFetcher.from_env()` reads these values and reports missing variable names
without printing any supplied credential. Keep real bill PDFs in `downloads/`,
which is gitignored.

## 4. Test without a real account

Unit-test the two provider-specific methods with a fake or mocked Playwright
page. Assert the navigation and locator calls, and simulate a download object
that saves a synthetic PDF into `tmp_path`. Tests must not contact the portal or
require credentials.

Also test registration and missing-credential behavior when adding new shared
framework logic:

```bash
python -m pytest -q tests/test_fetchers.py
```

For a one-time local selector check, use a disposable test account when the
provider permits it and run headfully:

```bash
utility-split --fetch acme-energy --headful
```

Before committing, remove downloaded bills and review the diff for URLs,
usernames, account numbers, cookies, screenshots, and other private data.

## Safety checklist

- The adapter only reads pages and downloads a bill.
- Credentials come from the environment, never source code or CLI arguments.
- Logs and exceptions do not include credentials or page contents.
- Selectors identify the newest final bill, not an estimate or prior balance.
- The returned path is the file saved inside the configured download directory.
- Tests use synthetic data and pass without network access.
- The provider module is imported in `fetchers/__init__.py` and appears in
  `--list-providers`.
