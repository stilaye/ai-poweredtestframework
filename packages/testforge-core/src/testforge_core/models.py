"""Domain models — Python port of SmartTestGen core/types.ts.

Framework-agnostic. Consumed by intake, parsers, emitters, runtime, and reporting.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

# ── GWT / BDD ────────────────────────────────────────────────────────────────


class Scenario(BaseModel):
    title: str
    given: list[str] = Field(default_factory=list)
    when: list[str] = Field(default_factory=list)
    then: list[str] = Field(default_factory=list)


class GWTScenario(BaseModel):
    feature: str
    scenarios: list[Scenario] = Field(default_factory=list)


# ── Intake (normalized ticket shape) ─────────────────────────────────────────

IntakeSourceName = Literal["jira", "github", "notion", "manual"]


class GWTContext(BaseModel):
    """A ticket normalized to Given/When/Then (LLM or fallback extraction)."""

    ticket_id: str
    title: str
    source: IntakeSourceName
    description: str | None = None
    acceptance_criteria: str | None = None
    story_points: int | None = None
    labels: list[str] = Field(default_factory=list)
    assignee: str | None = None
    given: list[str] = Field(default_factory=list)
    when: list[str] = Field(default_factory=list)
    then: list[str] = Field(default_factory=list)


# ── Requirements: NFR / Security / Integration ───────────────────────────────


class NFRCategory(str, Enum):
    performance = "performance"
    scalability = "scalability"
    availability = "availability"
    reliability = "reliability"
    throughput = "throughput"
    latency = "latency"


class NFRRequirement(BaseModel):
    id: str
    category: NFRCategory
    description: str
    metric: str
    threshold: str
    condition: str
    tool: str | None = None


class SecurityRequirement(BaseModel):
    id: str
    standard: str  # e.g. OWASP-ASVS, GDPR, HIPAA, PCI-DSS
    category: str  # e.g. authentication, encryption, api-security
    description: str
    shall_statement: str
    test_approach: str
    severity: Literal["critical", "high", "medium", "low"]


class IntegrationRequirement(BaseModel):
    id: str
    name: str
    type: str  # rest-api | mqtt | websocket | oauth | sdk | webhook | message-queue
    description: str
    endpoint: str | None = None
    auth_method: str | None = None
    contract_schema: str | None = None
    expected_response_code: int | None = None
    expected_response_time: str | None = None


# ── UI context (Figma design or crawled DOM) ─────────────────────────────────


class UIComponent(BaseModel):
    name: str
    type: str
    test_id: str | None = None
    role: str | None = None
    selector_strategy: str | None = None
    interactable: bool = True
    children: list[UIComponent] = Field(default_factory=list)


class UIScreen(BaseModel):
    name: str
    url: str | None = None
    class_name: str | None = None
    components: list[UIComponent] = Field(default_factory=list)


class UIContext(BaseModel):
    """Selector source for UI test/page-object generation (Figma or crawler)."""

    source: Literal["figma", "crawler", "none"] = "none"
    screens: list[UIScreen] = Field(default_factory=list)


# ── API context (parsed OpenAPI) ─────────────────────────────────────────────


class APIParameter(BaseModel):
    name: str
    location: Literal["query", "path", "header"] = Field(alias="in", default="query")
    required: bool = False
    schema_: dict[str, Any] = Field(alias="schema", default_factory=dict)

    model_config = {"populate_by_name": True}


class APIEndpoint(BaseModel):
    method: Literal["GET", "POST", "PUT", "DELETE", "PATCH"]
    path: str
    summary: str | None = None
    request_body: dict[str, Any] | None = None
    responses: dict[str, Any] = Field(default_factory=dict)
    parameters: list[APIParameter] = Field(default_factory=list)


class APIContext(BaseModel):
    base_url: str
    endpoints: list[APIEndpoint] = Field(default_factory=list)


# ── Generation input / output ────────────────────────────────────────────────

TestType = Literal["ui", "api", "performance", "security", "integration"]


class SprintInput(BaseModel):
    """Everything the orchestrator needs for one generation run."""

    sprint_name: str
    gwt_scenarios: list[GWTScenario] = Field(default_factory=list)
    figma_url: str | None = None
    website_url: str | None = None  # crawler fallback when no Figma
    openapi_spec: str | None = None  # path or URL
    nfr_requirements: list[NFRRequirement] = Field(default_factory=list)
    security_requirements: list[SecurityRequirement] = Field(default_factory=list)
    integration_requirements: list[IntegrationRequirement] = Field(default_factory=list)
    output_dir: str = "tests/generated"


class GeneratedTest(BaseModel):
    """One emitted file. The unit of output for every TestEmitter."""

    file_name: str
    content: str
    type: TestType
    language: Literal["python", "typescript", "javascript"]
