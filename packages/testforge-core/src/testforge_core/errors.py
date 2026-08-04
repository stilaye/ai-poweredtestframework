"""Typed error hierarchy — port of firefly utils/errors.ts.

Replaces generic timeouts with contextual failures that make debugging faster.
"""

from __future__ import annotations


class TestForgeError(Exception):
    """Base for all framework errors."""

    def __init__(self, message: str, cause: Exception | None = None) -> None:
        super().__init__(message)
        self.original_error = cause


class PageLoadError(TestForgeError):
    """A page failed to load or reach the expected state."""

    def __init__(self, url: str, timeout_ms: int, cause: Exception | None = None) -> None:
        super().__init__(f'Page failed to load: "{url}" (waited {timeout_ms}ms)', cause)
        self.url = url
        self.timeout_ms = timeout_ms


class ElementNotFoundError(TestForgeError):
    """A locator timed out or an element was not found."""

    def __init__(self, descriptor: str, timeout_ms: int, cause: Exception | None = None) -> None:
        super().__init__(f'Element not found: "{descriptor}" (waited {timeout_ms}ms)', cause)
        self.descriptor = descriptor
        self.timeout_ms = timeout_ms


class NavigationError(TestForgeError):
    """Navigation to an expected URL pattern failed."""

    def __init__(self, actual_url: str, expected_pattern: str, cause: Exception | None = None) -> None:
        super().__init__(
            f'Navigation failed: expected URL matching "{expected_pattern}", got "{actual_url}"',
            cause,
        )
        self.actual_url = actual_url
        self.expected_pattern = expected_pattern


class AuthenticationError(TestForgeError):
    """Authentication failed (login, token refresh, etc.)."""

    def __init__(self, reason: str, cause: Exception | None = None) -> None:
        super().__init__(f"Authentication failed: {reason}", cause)
        self.reason = reason


class ApiError(TestForgeError):
    """An API call returned an unexpected status or response."""

    def __init__(
        self,
        status_code: int,
        endpoint: str,
        message: str | None = None,
        cause: Exception | None = None,
    ) -> None:
        detail = f": {message}" if message else ""
        super().__init__(f'API error {status_code} at "{endpoint}"{detail}', cause)
        self.status_code = status_code
        self.endpoint = endpoint


class TestDataError(TestForgeError):
    """Required test data or environment variable is missing."""

    def __init__(self, field: str, cause: Exception | None = None) -> None:
        super().__init__(
            f'Missing required test data: "{field}". Check your .env file or test-data configuration.',
            cause,
        )
        self.field = field
