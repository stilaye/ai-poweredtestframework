"""BasePage — port of firefly ui/pages/base.page.ts.

Shared navigation, waiting, and assertion methods with typed errors.
All page objects should extend this class.
"""

from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import Locator, Page, expect
from playwright.sync_api import Error as PlaywrightError

from testforge_core.errors import ElementNotFoundError, NavigationError, PageLoadError
from testforge_core.logging import log

DEFAULT_TIMEOUT_MS = 15_000


class BasePage:
    def __init__(self, page: Page) -> None:
        self.page = page

    def goto(self, url_path: str, wait_for: Locator | None = None) -> None:
        """Navigate to a URL path and wait for the page to reach the expected state."""
        log.info(f"Navigating to {url_path}")
        try:
            self.page.goto(url_path, wait_until="domcontentloaded")
            if wait_for is not None:
                expect(wait_for).to_be_visible(timeout=DEFAULT_TIMEOUT_MS)
        except (PlaywrightError, AssertionError) as error:
            raise PageLoadError(url_path, DEFAULT_TIMEOUT_MS, error) from error

    def wait_for_element(
        self, locator: Locator, description: str, timeout: int = DEFAULT_TIMEOUT_MS
    ) -> None:
        """Wait for an element to be visible, raising a typed error on timeout."""
        try:
            expect(locator).to_be_visible(timeout=timeout)
        except (PlaywrightError, AssertionError) as error:
            raise ElementNotFoundError(description, timeout, error) from error

    def assert_url(self, pattern: str | re.Pattern[str]) -> None:
        """Assert the page URL matches an expected pattern."""
        compiled = re.compile(pattern) if isinstance(pattern, str) else pattern
        try:
            expect(self.page).to_have_url(compiled)
        except (PlaywrightError, AssertionError) as error:
            raise NavigationError(self.page.url, compiled.pattern, error) from error

    def scroll_to_element(self, locator: Locator) -> None:
        locator.scroll_into_view_if_needed()

    @property
    def current_url(self) -> str:
        return self.page.url

    def title(self) -> str:
        return self.page.title()

    def take_screenshot(self, name: str) -> bytes:
        """Full-page screenshot for debugging."""
        out = Path("test-results")
        out.mkdir(parents=True, exist_ok=True)
        return self.page.screenshot(full_page=True, path=str(out / f"{name}.png"))
