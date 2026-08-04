"""TestForge pytest plugin — the shared fixture layer (auto-registered via
the pytest11 entry point in testforge-runtime/pyproject.toml).

Port of firefly's fixture composition:
  auth.fixture.ts        -> authenticated_context / authenticated_page (storage state)
  data.fixture.ts        -> test_data (cleanup tracking) + api (httpx client)
  screenshot.fixture.ts  -> screenshot-on-failure hook
  utils/config.ts        -> tf_config (fail-fast env, TEST_ENV file selection)
Also provides the session/base_url fixtures ai-poweredtestframework's examples
always assumed, and the --update-snapshots flag for visual baselines.
"""

from __future__ import annotations

import uuid
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import BrowserContext, Page

from testforge_core.config import Config, get_config


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-snapshots",
        action="store_true",
        default=False,
        help="Accept current screenshots as new visual baselines",
    )


# ── Config ───────────────────────────────────────────────────────────────


@pytest.fixture(scope="session")
def tf_config() -> Config:
    return get_config()


@pytest.fixture(scope="session")
def base_url(tf_config: Config) -> str:
    return tf_config.base_url


@pytest.fixture(scope="session")
def api_base_url(tf_config: Config) -> str:
    return tf_config.api_base_url


# ── API client (httpx) ───────────────────────────────────────────────────


@pytest.fixture(scope="session")
def api(tf_config: Config) -> Generator[httpx.Client, None, None]:
    headers = {"Accept": "application/json"}
    if tf_config.api_token:
        headers["Authorization"] = f"Bearer {tf_config.api_token}"
    with httpx.Client(base_url=tf_config.api_base_url, headers=headers, timeout=30.0) as client:
        yield client


# ── Auth via storage state ───────────────────────────────────────────────


@pytest.fixture(scope="session")
def storage_state_path(tf_config: Config) -> str | None:
    """Playwright storage-state JSON from an auth setup step. Never committed."""
    return tf_config.storage_state if Path(tf_config.storage_state).exists() else None


@pytest.fixture()
def authenticated_context(
    browser, tf_config: Config, storage_state_path: str | None
) -> Generator[BrowserContext, None, None]:
    context = browser.new_context(
        base_url=tf_config.base_url, storage_state=storage_state_path
    )
    yield context
    context.close()


@pytest.fixture()
def authenticated_page(authenticated_context: BrowserContext) -> Page:
    return authenticated_context.new_page()


# ── Test data with cleanup tracking ─────────────────────────────────────


class TestData:
    __test__ = False  # not a test class, pytest

    def __init__(self) -> None:
        self.run_id = f"tf-{uuid.uuid4().hex[:10]}"
        self.created: list[str] = []

    def track(self, resource_uri: str) -> None:
        """Register a created resource (e.g. '/api/projects/123') for teardown."""
        self.created.append(resource_uri)


@pytest.fixture()
def test_data(api: httpx.Client) -> Generator[TestData, None, None]:
    data = TestData()
    yield data
    for uri in reversed(data.created):  # API teardown, never UI
        try:
            api.delete(uri)
        except httpx.HTTPError:
            pass  # best-effort; diagnostics must not fail teardown


# ── Screenshot on failure ────────────────────────────────────────────────


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and report.failed:
        page = item.funcargs.get("authenticated_page") or item.funcargs.get("page")
        if page is not None:
            out = Path("test-results/screenshots")
            out.mkdir(parents=True, exist_ok=True)
            try:
                page.screenshot(path=str(out / f"{item.name}.png"), full_page=True)
            except Exception:
                pass
