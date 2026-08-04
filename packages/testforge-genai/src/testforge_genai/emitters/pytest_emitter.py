"""Pytest emitter — full port of SmartTestGen plugins/pytest/PytestGenerator.ts.

Emits: playwright.sync_api page objects + UI tests (POM or placeholder-selector),
httpx API tests grouped by resource, NFR perf tests + locustfile, security tests,
integration reachability tests. Templates are transliterated verbatim-first from
the TS string templates (Jinja2 extraction is a later refactor, tracked in MIGRATION.md §5).
"""

from __future__ import annotations

import json
import re
from typing import ClassVar

from testforge_core.models import (
    APIContext,
    APIEndpoint,
    GeneratedTest,
    GWTScenario,
    IntegrationRequirement,
    NFRRequirement,
    SecurityRequirement,
    UIComponent,
    UIContext,
    UIScreen,
)
from testforge_genai.contract import TestEmitter
from testforge_genai.parsers.nfr import parse_threshold_ms

# ── Naming helpers (ports of the TS private helpers) ─────────────────────


def to_file_name(name: str) -> str:
    return re.sub(r"[^a-z0-9_]", "", name.lower().replace(" ", "_"))


def to_snake_case(name: str) -> str:
    s = re.sub(r"([A-Z])", r"_\1", name)
    s = re.sub(r"[^a-zA-Z0-9]", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s.lower()


def to_method_name(text: str) -> str:
    s = re.sub(r"[^a-z0-9\s]", "", text.lower())
    return re.sub(r"\s+", "_", s.strip())[:40]


def to_class_name(name: str) -> str:
    return "".join(w.capitalize() for w in re.split(r"[\s_-]+", name) if w)


def to_test_id(text: str) -> str:
    s = re.sub(r"\s+", "-", text.lower())
    return re.sub(r"[^a-z0-9-]", "", s)[:30]


def _group_by(items: list, key) -> dict[str, list]:
    out: dict[str, list] = {}
    for item in items:
        out.setdefault(key(item), []).append(item)
    return out


_ROLE_TO_ARIA = {
    "button": "button",
    "link": "link",
    "input": "textbox",
    "password-input": "textbox",
    "dropdown": "combobox",
    "checkbox": "checkbox",
    "radio": "radio",
    "image": "img",
}


class PytestEmitter(TestEmitter):
    language: ClassVar[str] = "python"
    framework: ClassVar[str] = "pytest"
    display_name: ClassVar[str] = "pytest (Python)"

    # ══════════════════════════════════════════════════════════════════
    # PAGE OBJECTS (from UI context: Figma or crawled DOM)
    # ══════════════════════════════════════════════════════════════════

    def emit_page_objects(self, ui: UIContext) -> list[GeneratedTest]:
        out = []
        for screen in ui.screens:
            class_name = screen.class_name or to_class_name(screen.name)
            out.append(
                GeneratedTest(
                    file_name=f"{to_snake_case(class_name)}.py",
                    language="python",
                    type="ui",
                    content=self._build_page_object(screen, class_name),
                )
            )
        return out

    def _build_page_object(self, screen: UIScreen, class_name: str) -> str:
        url = screen.url or "/" + to_file_name(screen.name)
        props = "\n".join(
            f'        self.{to_snake_case(c.name)} = {self._build_selector(c)}  # "{c.name}"'
            for c in screen.components
        )
        actions = self._build_action_methods(screen)
        return f'''# AUTO-GENERATED Page Object — {screen.name}
# Source: {screen.name}
# Route : {url}
#
# NOTE: Selector values are inferred from design/DOM component names.
#       Verify data-testid attributes match your implementation.

import re
from playwright.sync_api import Page, Locator, expect


class {class_name}:

    url = "{url}"

    def __init__(self, page: Page):
        self.page = page
{props}

    # ── Navigation ───────────────────────────────────────────────

    def goto(self):
        self.page.goto(self.url)

    def wait_for_ready(self):
        self.page.wait_for_load_state("domcontentloaded")

{actions}
'''

    # Modern Locator Hierarchy (Playwright best practice):
    # role > label > text > placeholder > test_id (fallback). Never XPath/CSS.
    def _build_selector(self, c: UIComponent) -> str:
        strategy = c.selector_strategy or "testid"
        test_id = c.test_id or to_snake_case(c.name).replace("_", "-")
        aria = _ROLE_TO_ARIA.get(c.role or "other", "button")
        if strategy == "role":
            return f'self.page.get_by_role("{aria}", name="{c.name}")'
        if strategy == "label":
            return f'self.page.get_by_label("{c.name}")'
        if strategy == "text":
            return f'self.page.get_by_text("{c.name}", exact=True)'
        if strategy == "placeholder":
            return f'self.page.get_by_placeholder("{c.name}")'
        return f'self.page.get_by_test_id("{test_id}")'

    def _build_action_methods(self, screen: UIScreen) -> str:
        methods: list[str] = []
        components = screen.components
        inputs = [c for c in components if c.role in ("input", "password-input")]
        buttons = [c for c in components if c.role == "button"]
        submit = next(
            (
                b
                for b in buttons
                if re.search(r"submit|login|sign in|register|save|confirm", b.name, re.I)
            ),
            None,
        )

        if inputs and submit:
            params = ", ".join(f"{to_snake_case(i.name)}: str" for i in inputs)
            fills = "\n".join(
                f"        self.{to_snake_case(i.name)}.fill({to_snake_case(i.name)})"
                for i in inputs
            )
            method = self._infer_form_method_name(screen.name, submit.name)
            methods.append(
                "    # ── Actions ─────────────────────────────────────────────────\n\n"
                f"    def {method}(self, {params}):\n{fills}\n"
                f"        self.{to_snake_case(submit.name)}.click()"
            )

        for btn in buttons:
            if btn is submit:
                continue
            prop = to_snake_case(btn.name)
            methods.append(f"    def click_{prop}(self):\n        self.{prop}.click()")

        return "\n\n".join(methods)

    @staticmethod
    def _infer_form_method_name(screen_name: str, button_name: str) -> str:
        lower = f"{screen_name} {button_name}".lower()
        if re.search(r"login|sign in", lower):
            return "login"
        if re.search(r"register|sign up", lower):
            return "register"
        if "search" in lower:
            return "search"
        if "save" in lower:
            return "save"
        return "submit"

    # ══════════════════════════════════════════════════════════════════
    # UI TESTS (POM-backed when UI context has screens; placeholder otherwise)
    # ══════════════════════════════════════════════════════════════════

    def emit_ui_tests(self, gwt: list[GWTScenario], ui: UIContext) -> list[GeneratedTest]:
        return [
            GeneratedTest(
                file_name=f"test_{to_file_name(f.feature)}.py",
                language="python",
                type="ui",
                content=(
                    self._build_ui_test_with_pom(f, ui)
                    if ui.screens
                    else self._build_ui_test_raw(f)
                ),
            )
            for f in gwt
        ]

    def _build_ui_test_with_pom(self, feature: GWTScenario, ui: UIContext) -> str:
        screen = next(
            (
                s
                for s in ui.screens
                if s.name.lower() in feature.feature.lower()
                or feature.feature.lower() in s.name.lower()
            ),
            None,
        )
        class_name = (screen.class_name if screen else None) or to_class_name(feature.feature)
        module = to_snake_case(class_name)
        var = to_snake_case(feature.feature)

        blocks = []
        for sc in feature.scenarios:
            when_lines = "\n".join(self._pom_when_line(w, screen, var) for w in sc.when)
            then_lines = "\n".join(self._pom_then_line(t, screen, var) for t in sc.then)
            given_comments = "\n".join(f"        # {g}" for g in sc.given)
            blocks.append(
                f'''
    def test_{to_method_name(sc.title)}(self, page: Page):
        """{sc.title} — GWT + Page Object"""
        {var} = {class_name}(page)

        # GIVEN
        {var}.goto()
{given_comments}

        # WHEN
{when_lines}

        # THEN — FAILS until dev implements feature
{then_lines}'''
            )

        return f'''# AUTO-GENERATED — {feature.feature}
# Plugin : pytest (Python)
# Source : GWT + Page Object
# Status : Tests FAIL until dev implements the feature

import re
import pytest
from playwright.sync_api import Page, expect
from pages.{module} import {class_name}


class Test{to_class_name(feature.feature)}:
{"".join(blocks)}
'''

    def _pom_when_line(self, w: str, screen: UIScreen | None, var: str) -> str:
        comp = self._match_component(w, screen)
        if comp:
            prop = to_snake_case(comp.name)
            if re.search(r"fill|enter|type", w):
                return f'        {var}.{prop}.fill("test-value")  # {w}'
            return f"        {var}.{prop}.click()  # {w}"
        return f"        # TODO: {w}"

    def _pom_then_line(self, t: str, screen: UIScreen | None, var: str) -> str:
        if re.search(r"redirect|navigate", t):
            return f'        expect(page).to_have_url(re.compile(r".*{to_test_id(t)}.*"))'
        comp = self._match_component(t, screen)
        if comp:
            return f"        expect({var}.{to_snake_case(comp.name)}).to_be_visible()"
        if "error" in t:
            error_comp = next(
                (
                    c
                    for c in (screen.components if screen else [])
                    if re.search(r"error", c.name, re.I)
                ),
                None,
            )
            prop = to_snake_case(error_comp.name) if error_comp else "error_message"
            return f"        expect({var}.{prop}).to_be_visible()"
        return f"        # TODO: assert -> {t}"

    @staticmethod
    def _match_component(text: str, screen: UIScreen | None) -> UIComponent | None:
        if screen is None:
            return None
        return next((c for c in screen.components if c.name.lower() in text.lower()), None)

    def _build_ui_test_raw(self, feature: GWTScenario) -> str:
        blocks = []
        for sc in feature.scenarios:
            given_comments = "\n".join(f"        # {g}" for g in sc.given)
            when_lines = "\n".join(self._raw_when_line(w) for w in sc.when)
            then_lines = "\n".join(self._raw_then_line(t) for t in sc.then)
            blocks.append(
                f'''
    def test_{to_method_name(sc.title)}(self, page: Page):
        """
        {sc.title}
        No design/DOM source provided — using placeholder selectors.
        Add figma_url or website_url to sprint input for real selectors.
        """
        # GIVEN
        page.goto("/{to_file_name(feature.feature)}")
{given_comments}

        # WHEN
{when_lines}

        # THEN — FAILS until dev implements feature
{then_lines}'''
            )

        return f'''# AUTO-GENERATED — {feature.feature}
# Plugin: pytest (Python)
# Tip   : Add figma_url/website_url to sprint input to generate real selectors
# Status: Tests FAIL until dev implements the feature

import pytest
from playwright.sync_api import Page, expect


class Test{to_class_name(feature.feature)}:
{"".join(blocks)}
'''

    @staticmethod
    def _raw_when_line(w: str) -> str:
        if re.search(r"click|tap", w):
            return f'        page.get_by_test_id("TODO-{to_test_id(w)}").click()  # {w}'
        if re.search(r"fill|enter|type", w):
            return f'        page.get_by_test_id("TODO-{to_test_id(w)}").fill("test-value")  # {w}'
        return f"        # TODO: {w}"

    @staticmethod
    def _raw_then_line(t: str) -> str:
        if re.search(r"redirect|navigate", t):
            return f'        expect(page).to_have_url("/{to_test_id(t)}")'
        if re.search(r"visible|shown|see", t):
            return f'        expect(page.get_by_test_id("TODO-{to_test_id(t)}")).to_be_visible()'
        if "error" in t:
            return '        expect(page.get_by_test_id("error-msg")).to_be_visible()'
        return f"        # TODO: assert -> {t}"

    # ══════════════════════════════════════════════════════════════════
    # API TESTS (httpx, grouped by resource)
    # ══════════════════════════════════════════════════════════════════

    def emit_api_tests(
        self, gwt: list[GWTScenario], api: APIContext | None
    ) -> list[GeneratedTest]:
        if api is None or not api.endpoints:
            return []
        grouped = _group_by(api.endpoints, self._resource_of)
        return [
            GeneratedTest(
                file_name=f"test_{resource}_api.py",
                language="python",
                type="api",
                content=self._build_api_test_file(resource, endpoints, api.base_url),
            )
            for resource, endpoints in grouped.items()
        ]

    @staticmethod
    def _resource_of(ep: APIEndpoint) -> str:
        parts = [p for p in ep.path.split("/") if p]
        return next(
            (p for p in parts if not p.startswith("{") and p not in ("api", "v1", "v2")),
            "general",
        )

    def _build_api_test_file(
        self, resource: str, endpoints: list[APIEndpoint], base_url: str
    ) -> str:
        tests = []
        for ep in endpoints:
            for code in ep.responses:
                body = ""
                if ep.method in ("POST", "PUT", "PATCH"):
                    sample = {k: f"test-{k}" for k in (ep.request_body or {})}
                    body = f",\n            json={json.dumps(sample)}"
                tests.append(
                    f'''
    def test_{ep.method.lower()}_{resource}_returns_{code}(self):
        """{ep.method} {ep.path} -> {code}"""
        response = self.client.{ep.method.lower()}(
            "{ep.path}"{body}
        )
        assert response.status_code == {code}  # FAILS until backend ships'''
                )

        return f'''# AUTO-GENERATED — {resource.upper()} API Tests
# Plugin: pytest (Python)

import pytest
import httpx
import os

BASE_URL = os.getenv("API_BASE_URL", "{base_url}")


class Test{to_class_name(resource)}API:

    @pytest.fixture(autouse=True)
    def setup(self):
        self.client = httpx.Client(base_url=BASE_URL)
        yield
        self.client.close()
{"".join(tests)}
'''

    # ══════════════════════════════════════════════════════════════════
    # PERFORMANCE (pytest timing checks + locustfile)
    # ══════════════════════════════════════════════════════════════════

    def emit_perf_tests(self, nfr: list[NFRRequirement]) -> list[GeneratedTest]:
        grouped = _group_by(nfr, lambda r: r.category.value)
        files = [
            GeneratedTest(
                file_name=f"test_nfr_{category}.py",
                language="python",
                type="performance",
                content=self._build_perf_test_file(category, reqs),
            )
            for category, reqs in grouped.items()
        ]
        files.append(
            GeneratedTest(
                file_name="locustfile.py",
                language="python",
                type="performance",
                content=self._build_locust_file(nfr),
            )
        )
        return files

    def _build_perf_test_file(self, category: str, reqs: list[NFRRequirement]) -> str:
        tests = "".join(
            f'''
    def test_{to_method_name(req.id)}_{to_method_name(req.description)}(self):
        """
        {req.id}: {req.description}
        Threshold: {req.threshold} | Condition: {req.condition}
        """
        import time
        start = time.time()
        response = self.client.get("/api/health")  # TODO: replace with actual endpoint
        duration_ms = (time.time() - start) * 1000

        assert response.status_code == 200
        assert duration_ms <= {parse_threshold_ms(req.threshold)}, \\
            f"Too slow: {{duration_ms:.0f}}ms (threshold: {req.threshold})"
'''
            for req in reqs
        )
        return f'''# AUTO-GENERATED — NFR: {category.upper()}
# Plugin: pytest (Python)
# Tests FAIL until system meets the defined thresholds

import pytest
import httpx
import os

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8080")


class TestNFR{to_class_name(category)}:

    @pytest.fixture(autouse=True)
    def setup(self):
        self.client = httpx.Client(base_url=BASE_URL)
        yield
        self.client.close()
{tests}
'''

    def _build_locust_file(self, reqs: list[NFRRequirement]) -> str:
        perf = [r for r in reqs if r.category.value == "performance"]
        annotations = "\n".join(
            f"    # {r.id}: {r.description}\n    # Threshold: {r.threshold}" for r in perf
        )
        threshold = parse_threshold_ms(perf[0].threshold if perf else "2000ms")
        return f'''# AUTO-GENERATED Locust Load Test
# Run: locust -f locustfile.py --host=http://localhost:8080
# Plugin: pytest (Python)

from locust import HttpUser, task, between


class ApiUser(HttpUser):
    wait_time = between(1, 3)

{annotations}

    @task
    def test_health_endpoint(self):
        with self.client.get("/api/health", catch_response=True) as response:
            if response.elapsed.total_seconds() * 1000 > {threshold}:
                response.failure(f"Too slow: {{response.elapsed.total_seconds() * 1000:.0f}}ms")
            elif response.status_code != 200:
                response.failure(f"Got {{response.status_code}}")
'''

    # ══════════════════════════════════════════════════════════════════
    # SECURITY
    # ══════════════════════════════════════════════════════════════════

    def emit_security_tests(self, sec: list[SecurityRequirement]) -> list[GeneratedTest]:
        grouped = _group_by(sec, lambda r: r.category)
        out = []
        for category, reqs in grouped.items():
            standards = ", ".join(sorted({r.standard for r in reqs}))
            tests = "".join(
                f'''
    def test_{to_method_name(req.id)}_{to_method_name(req.description)}(self):
        """
        {req.id} [{req.standard}] — Severity: {req.severity.upper()}
        SHALL: {req.shall_statement}
        Approach: {req.test_approach}
        """
        # TODO: implement security test
        # {req.test_approach}
        response = self.client.get("/api/health")
        assert response.status_code == 200  # Replace with real assertion
'''
                for req in reqs
            )
            out.append(
                GeneratedTest(
                    file_name=f"test_security_{category.replace('-', '_')}.py",
                    language="python",
                    type="security",
                    content=f'''# AUTO-GENERATED — Security: {category.upper()}
# Standards: {standards}
# Plugin: pytest (Python)
# Tests FAIL until security controls are implemented

import pytest
import httpx
import os

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8080")


class TestSecurity{to_class_name(category)}:

    @pytest.fixture(autouse=True)
    def setup(self):
        self.client = httpx.Client(base_url=BASE_URL)
        yield
        self.client.close()

{tests}
''',
                )
            )
        return out

    # ══════════════════════════════════════════════════════════════════
    # INTEGRATION
    # ══════════════════════════════════════════════════════════════════

    def emit_integration_tests(
        self, integ: list[IntegrationRequirement]
    ) -> list[GeneratedTest]:
        out = []
        for req in integ:
            env_var = re.sub(r"\s+", "_", req.name.upper()) + "_BASE_URL"
            timing = ""
            if req.expected_response_time:
                timing = f'''
        # Response time requirement: {req.expected_response_time}
        import time
        start = time.time()
        client.get("/health")
        duration_ms = (time.time() - start) * 1000
        assert duration_ms <= {parse_threshold_ms(req.expected_response_time)}'''
            out.append(
                GeneratedTest(
                    file_name=f"test_integration_{to_file_name(req.name)}.py",
                    language="python",
                    type="integration",
                    content=f'''# AUTO-GENERATED — Integration: {req.name}
# Type: {req.type} | Auth: {req.auth_method or "N/A"}
# Plugin: pytest (Python)
# Tests FAIL until integration is live

import pytest
import httpx
import os


class TestIntegration{to_class_name(req.name)}:

    def test_{to_method_name(req.id)}_{to_method_name(req.name)}_is_reachable(self):
        """
        {req.id}: {req.description}
        Endpoint: {req.endpoint or "TODO-configure-in-.env"}
        """
        base_url = os.getenv("{env_var}", "TODO")
        client = httpx.Client(base_url=base_url)

        response = client.get("/health")
        assert response.status_code == {req.expected_response_code or 200}  # FAILS until integration ships
{timing}
''',
                )
            )
        return out

    # ══════════════════════════════════════════════════════════════════
    # Setup / config
    # ══════════════════════════════════════════════════════════════════

    def framework_config(self) -> GeneratedTest:
        return GeneratedTest(
            file_name="conftest.py",
            content=(
                "# Auto-registers the TestForge runtime fixtures (auth, api, test_data, ...)\n"
                'pytest_plugins = ["testforge_runtime.plugin"]\n'
            ),
            type="ui",
            language="python",
        )

    def setup_instructions(self) -> str:
        return (
            "── pytest (Python) Setup ────────────────────────────\n"
            "uv add testforge-runtime  # or: pip install testforge-runtime\n"
            "playwright install chromium\n\n"
            "Run tests:\n"
            "  pytest tests/generated            # all generated tests\n"
            "  pytest -m ui / -m api             # by marker\n"
            "  locust -f tests/generated/locustfile.py\n"
            "─────────────────────────────────────────────────────"
        )
