"""Shared fixtures for the TestForge runtime (pytest + playwright + httpx).

Port of firefly's fixture layer:
  auth.fixture.ts        -> authenticated_page / authenticated_context (storage state)
  data.fixture.ts        -> test_data (cleanup tracking) + api (httpx client)
  screenshot.fixture.ts  -> screenshot-on-failure hook
  utils/config.ts        -> Config via env (fail-fast), TEST_ENV selects .env.{dev,qa,prod}
It also provides the fixtures ai-poweredtestframework's examples always assumed
(session/base_url/common_headers) under their new names (api/base_url).

In the real repo this ships inside testforge_runtime.plugin (pytest11 entry point);
shown here as a conftest for readability.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest
from dotenv import load_dotenv
from playwright.sync_api import BrowserContext, Page

# ── Config (firefly utils/config.ts semantics: fail-fast, env-file per TEST_ENV) ──

_ENV = os.getenv("TEST_ENV", "dev")
load_dotenv(f".env.{_ENV}")


def _require_env(key: str, fallback: str | None = None) -> str:
    value = os.getenv(key) or fallback
    if value is None:
        raise RuntimeError(f"Missing required env var: {key} (TEST_ENV={_ENV})")
    return value


@pytest.fixture(scope="session")
def base_url() -> str:
    return _require_env("BASE_URL")


# ── API client (httpx) — the layer firefly stubbed and APTF assumed ─────────


@pytest.fixture(scope="session")
def api(base_url: str) -> Generator[httpx.Client, None, None]:
    headers = {"Accept": "application/json"}
    if token := os.getenv("API_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    with httpx.Client(base_url=base_url, headers=headers, timeout=30.0) as client:
        yield client


# ── Auth via storage state (firefly auth.fixture.ts) ────────────────────────


@pytest.fixture(scope="session")
def storage_state_path() -> str | None:
    """Path to a Playwright storage-state JSON produced by an auth setup step.
    Never committed to the repo (firefly's committed auth.json is the anti-pattern)."""
    path = os.getenv("STORAGE_STATE", ".auth/state.json")
    return path if Path(path).exists() else None


@pytest.fixture()
def authenticated_context(
    browser, base_url: str, storage_state_path: str | None
) -> Generator[BrowserContext, None, None]:
    context = browser.new_context(base_url=base_url, storage_state=storage_state_path)
    yield context
    context.close()


@pytest.fixture()
def authenticated_page(authenticated_context: BrowserContext) -> Page:
    return authenticated_context.new_page()


# ── Test data with cleanup tracking (firefly data.fixture.ts) ────────────────


class TestData:
    def __init__(self) -> None:
        import uuid

        self.run_id = f"tf-{uuid.uuid4().hex[:10]}"
        self.created: list[str] = []  # resource URIs, torn down in reverse order

    def track(self, resource_uri: str) -> None:
        self.created.append(resource_uri)


@pytest.fixture()
def test_data(api: httpx.Client) -> Generator[TestData, None, None]:
    data = TestData()
    yield data
    for uri in reversed(data.created):  # API teardown, never UI
        try:
            api.delete(uri)
        except httpx.HTTPError:
            pass  # teardown is best-effort; report, don't fail the test


# ── Screenshot on failure (firefly screenshot.fixture.ts) ────────────────────


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and report.failed:
        page: Page | None = item.funcargs.get("authenticated_page") or item.funcargs.get("page")
        if page is not None:
            out = Path("test-results/screenshots")
            out.mkdir(parents=True, exist_ok=True)
            try:
                page.screenshot(path=str(out / f"{item.name}.png"), full_page=True)
            except Exception:
                pass  # never let diagnostics break teardown
