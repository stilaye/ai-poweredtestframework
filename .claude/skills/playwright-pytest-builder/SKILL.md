---
name: playwright-pytest-builder
description: >
  Generate a ready-to-run pytest + Playwright UI test suite for a website or web app.
  Trigger when asked to write UI tests, browser tests, or end-to-end tests for a page or
  flow — phrases like "test this website", "write UI tests for login", "generate playwright
  tests", "e2e test this flow", "test the checkout page". Accepts a live URL, a Figma URL,
  GWT scenarios, or plain English flow description. Targets testforge-runtime conventions
  (BasePage/BaseComponent, web-first assertions, visual regression) — pairs with the
  playwright-cli skill when real selectors are needed from a live page.
---

## Auto-run vs intake

**If GWT scenarios or a spec exist in `specs/`/`examples/` → run immediately, no questions.**
**Only ask if genuinely blocked:**

| Situation | Ask |
|---|---|
| No URL, GWT, or flow description provided | "What page/flow should I test, and do you have a URL I can inspect?" (one ask) |
| Live URL given but selectors needed | Don't ask — invoke `playwright-cli` to snapshot the page first (see Step 1) |
| Visual regression wanted or not | "Should I add visual regression baselines for this flow?" (one ask, only if ambiguous) |
| Everything clear | Never prompt — just generate |

Never ask more than one question. Never re-ask something already answered in the conversation.

---

# Playwright Pytest Builder Skill

## Who this is for
Swapnil Tilaye — Python-first SDET. Output: `pytest` + `playwright.sync_api`, matching
`testforge_runtime`'s conventions exactly (this is what `testforge generate` itself emits —
this skill produces the same shape by hand, for flows too exploratory for the deterministic
CLI path yet).

---

## Step 1: Get real selectors, don't guess them

**Current framework limitation:** `testforge-genai`'s Figma and live-crawler parsers are not
implemented yet (see `docs/ONBOARDING.md` gap G2) — `testforge generate` alone cannot
discover real selectors from a live site or Figma file. This skill closes that gap manually:

- **Live URL provided** → use the `playwright-cli` skill to `open` the URL and take a
  `snapshot`. Read the accessibility tree it returns and map elements to selectors using the
  Modern Locator Hierarchy below. Do this *before* writing any test code.
- **Figma URL provided** → fetch it and use component names/roles the same way; same
  hierarchy applies.
- **Neither provided** → generate with `TODO-` placeholder selectors (same convention as
  `testforge generate`'s no-context output) and say so explicitly — never invent a
  `data-testid` that wasn't observed.

### Modern Locator Hierarchy (never deviate)

1. `page.get_by_role(...)` — buttons, links, checkboxes (accessibility tree; most resilient)
2. `page.get_by_label(...)` — form inputs with a label
3. `page.get_by_text(..., exact=True)` — static content, error messages
4. `page.get_by_placeholder(...)` — inputs without a visible label
5. `page.get_by_test_id(...)` — fallback only, when nothing above applies
6. Never CSS/XPath selectors — brittle, breaks on refactors, forbidden in generated output

---

## Step 2: Page objects extend BasePage/BaseComponent

Every generated page object subclasses the runtime base classes — never a standalone class:

```python
from playwright.sync_api import Page
from testforge_runtime.ui.base_page import BasePage


class LoginPage(BasePage):
    url = "/login"

    def __init__(self, page: Page):
        super().__init__(page)
        self.email_input = page.get_by_label("Email")
        self.password_input = page.get_by_label("Password")
        self.submit_button = page.get_by_role("button", name="Sign in")
        self.error_message = page.get_by_test_id("login-error")

    def login(self, email: str, password: str) -> None:
        self.email_input.fill(email)
        self.password_input.fill(password)
        self.submit_button.click()
```

Reusable sections (nav bars, headers, repeated widgets) extend `BaseComponent` instead and
get composed into page objects — never duplicated across pages.

File placement matches `PytestEmitter`'s convention so hand-written and generated page
objects are interchangeable: `pages/{screen_snake_case}.py`, imported from
`tests/generated/test_{feature}.py`.

---

## Step 3: Tests — GWT-driven, web-first, fixture-backed

```python
import re
import pytest
from playwright.sync_api import Page, expect
from pages.login_page import LoginPage


class TestLogin:

    @pytest.mark.ui
    def test_valid_login_redirects_to_dashboard(self, authenticated_page: Page):
        login = LoginPage(authenticated_page)

        # GIVEN user is on the login page
        login.goto()

        # WHEN user submits valid credentials
        login.login("user@example.com", "test-password")

        # THEN user is redirected to the dashboard — web-first, auto-retrying
        expect(authenticated_page).to_have_url(re.compile(r".*dashboard.*"))
```

Rules, no exceptions:
- `expect(...).to_be_visible()` / `to_have_url()` / `to_have_text()` — never manual
  `page.wait_for_timeout()` or `time.sleep()`
- Use the runtime's fixtures (`authenticated_page`, `base_url`, `test_data`, `api`) from
  `testforge_runtime.plugin` — don't hand-roll browser setup
- Tag every test `@pytest.mark.ui` (declared in root `pyproject.toml`)
- If the flow crosses into API verification (e.g. confirm a UI action via a backend call),
  use the `api` fixture directly in the same test — see
  `examples/firefly-demo/test_project_lifecycle.py` for the UI→API→assertion pattern
- Tests that exercise unshipped functionality **should fail** — mark clearly with a comment
  (`# FAILS until backend ships`), matching `testforge generate`'s convention, so a red run
  is understood as "not built yet," not "broken generation"

---

## Step 4: Visual regression (opt-in)

Only add when asked, or when the flow is visually significant (marketing pages, design
system components):

```python
from testforge_runtime.ui.visual import compare_screenshot

@pytest.mark.visual
def test_login_page_visual(page: Page):
    page.goto("/login")
    compare_screenshot(page, "login-page", mask=[page.get_by_test_id("session-timer")])
```

Mask dynamic regions (timers, avatars, live counters) rather than loosening the diff
threshold. First run creates the baseline; note in your summary that the caller needs
`--update-snapshots` or `update_baseline=True` on first run (see `docs/ONBOARDING.md` gap G3
— the CLI flag isn't fully wired yet).

---

## Step 5: File structure

```
pages/
  {screen}.py                 → one BasePage/BaseComponent subclass per screen
tests/generated/
  test_{feature}.py           → one file per GWT feature, mirrors testforge generate output
```

Never write into `tests/` directly — always `tests/generated/`, same rule as every other
skill in this repo.

---

## Output rules

- One test file per feature (GWT `Feature:` block), not one per scenario
- Every locator justified by the Modern Locator Hierarchy — flag any `TODO-` selector inline
- No hardcoded credentials — pull from the `authenticated_page`/`api` fixtures or `os.getenv()`
- If real selectors weren't available (no live URL/Figma to inspect), say so in your summary
  and list which selectors are placeholders that need manual fill-in before the suite runs
- Prefer extending an existing page object over creating a near-duplicate one
