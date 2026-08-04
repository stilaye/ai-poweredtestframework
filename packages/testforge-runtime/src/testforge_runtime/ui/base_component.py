"""BaseComponent — port of firefly ui/components/base.component.ts.

Components are self-contained UI sections (nav bar, settings panel, gallery)
composed into page objects and reused across pages.
"""

from __future__ import annotations

from playwright.sync_api import Locator, Page, expect
from playwright.sync_api import Error as PlaywrightError

from testforge_core.errors import ElementNotFoundError

DEFAULT_TIMEOUT_MS = 15_000


class BaseComponent:
    def __init__(self, page: Page) -> None:
        self.page = page

    def wait_for_element(
        self, locator: Locator, description: str, timeout: int = DEFAULT_TIMEOUT_MS
    ) -> None:
        try:
            expect(locator).to_be_visible(timeout=timeout)
        except (PlaywrightError, AssertionError) as error:
            raise ElementNotFoundError(description, timeout, error) from error

    def click(self, locator: Locator) -> None:
        locator.click()

    def verify_visible(
        self, locator: Locator, description: str, timeout: int = DEFAULT_TIMEOUT_MS
    ) -> None:
        """Web-first visibility assertion with a typed failure."""
        self.wait_for_element(locator, description, timeout)
