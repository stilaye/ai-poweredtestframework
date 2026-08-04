"""Example end-to-end test: UI action -> API verification -> assertion.

Demonstrates the consolidated framework's core loop, mirroring firefly's
projects.flow.spec.ts pattern but with the API layer real (firefly's was a stub):

  1. UI  (playwright, page object)   — user creates a project through the app
  2. API (httpx client fixture)      — verify the backend recorded it
  3. Assertions                      — web-first UI assertion + typed API assertion
  4. Teardown                        — via API, tracked by the test_data fixture

Uses fixtures from tests/conftest.py (shipped as testforge_runtime.plugin).
"""

from __future__ import annotations

import httpx
import pytest
from playwright.sync_api import Page, expect


# Page object (testforge_runtime.ui.BasePage style — firefly base.page.ts port).
# User-facing locators only; Firefly-like apps have dynamic CSS classes.
class ProjectsPage:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.new_project_button = page.get_by_role("button", name="New project")
        self.name_input = page.get_by_label("Project name")
        self.create_button = page.get_by_role("button", name="Create")
        self.toast = page.get_by_test_id("toast-success")

    def open(self) -> None:
        self.page.goto("/projects")

    def create_project(self, name: str) -> None:
        self.new_project_button.click()
        self.name_input.fill(name)
        self.create_button.click()

    def project_card(self, name: str):
        return self.page.get_by_role("listitem").filter(has_text=name)


@pytest.mark.e2e
def test_create_project_ui_then_verify_via_api(
    authenticated_page: Page,
    api: httpx.Client,
    test_data,
) -> None:
    project_name = f"tf-demo-{test_data.run_id}"  # unique per run — test isolation

    # ── 1. UI: create the project through the app ────────────────────────
    projects = ProjectsPage(authenticated_page)
    projects.open()
    projects.create_project(project_name)

    # ── 2. Web-first UI assertion (auto-retrying — no sleeps) ───────────
    expect(projects.toast).to_be_visible()
    expect(projects.project_card(project_name)).to_be_visible()

    # ── 3. API: verify the backend state behind the UI ──────────────────
    response = api.get("/api/projects", params={"name": project_name})
    assert response.status_code == 200, f"projects API returned {response.status_code}"

    matches = [p for p in response.json()["items"] if p["name"] == project_name]
    assert len(matches) == 1, f"expected exactly one '{project_name}', got {len(matches)}"

    project = matches[0]
    assert project["status"] == "active"
    assert project["owner"], "project must have an owner set from the auth session"

    # ── 4. Register for API teardown (deleted in fixture finalizer) ─────
    test_data.track(f"/api/projects/{project['id']}")
