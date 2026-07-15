"""Emitter self-tests: every generated file must itself be valid Python.

This is the consolidation's key invariant — the generate→run loop — checked
at the compile level here and end-to-end in tests/e2e/test_roundtrip.py.
"""

from testforge_core.models import (
    APIContext,
    APIEndpoint,
    GWTScenario,
    IntegrationRequirement,
    NFRCategory,
    NFRRequirement,
    Scenario,
    SecurityRequirement,
    UIComponent,
    UIContext,
    UIScreen,
)
from testforge_genai.emitters.pytest_emitter import PytestEmitter

GWT = [
    GWTScenario(
        feature="Device Cloud Registration",
        scenarios=[
            Scenario(
                title="Device registers with cloud on first boot",
                given=["device is powered on", "device has Wi-Fi credentials"],
                when=["device connects to Wi-Fi", "user clicks Register button"],
                then=["device is redirected to dashboard", "status shows Online"],
            )
        ],
    )
]

UI = UIContext(
    source="figma",
    screens=[
        UIScreen(
            name="Device Cloud Registration",
            url="/register",
            components=[
                UIComponent(name="Email", type="input", role="input", selector_strategy="label"),
                UIComponent(name="Register Button", type="button", role="button", selector_strategy="role"),
                UIComponent(name="Error Message", type="text", role="text"),
            ],
        )
    ],
)

API = APIContext(
    base_url="http://localhost:8080",
    endpoints=[
        APIEndpoint(method="GET", path="/api/devices", responses={"200": {}}),
        APIEndpoint(
            method="POST",
            path="/api/devices",
            responses={"201": {}, "400": {}},
            request_body={"name": {"type": "string"}},
        ),
    ],
)

NFR = [
    NFRRequirement(
        id="NFR-PERF-001",
        category=NFRCategory.performance,
        description="respond within 500ms",
        metric="response time",
        threshold="<= 500ms",
        condition="100 concurrent users",
    )
]

SEC = [
    SecurityRequirement(
        id="SEC-AUTH-001",
        standard="OWASP-ASVS",
        category="authentication",
        description="reject invalid tokens",
        shall_statement="The API SHALL reject requests with invalid tokens",
        test_approach="Send request with malformed bearer token, expect 401",
        severity="critical",
    )
]

INTEG = [
    IntegrationRequirement(
        id="INT-001",
        name="Payment Gateway",
        type="rest-api",
        description="gateway reachable",
        expected_response_code=200,
        expected_response_time="800ms",
    )
]

emitter = PytestEmitter()


def _assert_all_compile(tests):
    assert tests, "emitter produced no files"
    for t in tests:
        compile(t.content, t.file_name, "exec")  # raises SyntaxError on bad output


def test_ui_tests_without_pom_compile():
    _assert_all_compile(emitter.emit_ui_tests(GWT, UIContext()))


def test_ui_tests_with_pom_compile():
    _assert_all_compile(emitter.emit_ui_tests(GWT, UI))


def test_page_objects_compile():
    tests = emitter.emit_page_objects(UI)
    _assert_all_compile(tests)
    assert 'get_by_label("Email")' in tests[0].content
    assert 'get_by_role("button", name="Register Button")' in tests[0].content


def test_api_tests_compile_and_group_by_resource():
    tests = emitter.emit_api_tests(GWT, API)
    _assert_all_compile(tests)
    assert tests[0].file_name == "test_devices_api.py"
    assert "test_post_devices_returns_201" in tests[0].content


def test_perf_tests_and_locustfile_compile():
    tests = emitter.emit_perf_tests(NFR)
    _assert_all_compile(tests)
    assert any(t.file_name == "locustfile.py" for t in tests)
    assert "500" in next(t.content for t in tests if t.file_name == "test_nfr_performance.py")


def test_security_tests_compile():
    tests = emitter.emit_security_tests(SEC)
    _assert_all_compile(tests)
    assert "OWASP-ASVS" in tests[0].content


def test_integration_tests_compile():
    tests = emitter.emit_integration_tests(INTEG)
    _assert_all_compile(tests)
    assert "PAYMENT_GATEWAY_BASE_URL" in tests[0].content


def test_api_tests_empty_without_spec():
    assert emitter.emit_api_tests(GWT, None) == []
