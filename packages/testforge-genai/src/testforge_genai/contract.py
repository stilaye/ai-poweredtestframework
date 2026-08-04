"""The AI test-generation contract — Python port of SmartTestGen's ITestGenerator.

Adding a new output framework = implement TestEmitter + register it under the
'testforge.emitters' entry-point group (see testforge-genai/pyproject.toml).
The engine (intake, parsers, orchestrator) never changes when emitters are added.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar, Protocol

from testforge_core.models import (
    APIContext,
    GeneratedTest,
    GWTScenario,
    IntegrationRequirement,
    NFRRequirement,
    SecurityRequirement,
    SprintInput,
    UIContext,
)


class TestEmitter(ABC):
    """Every output target (pytest, playwright-ts, ...) implements this."""

    language: ClassVar[str]  # "python" | "typescript" | ...
    framework: ClassVar[str]  # "pytest" | "playwright" | ...
    display_name: ClassVar[str]

    @abstractmethod
    def emit_ui_tests(self, gwt: list[GWTScenario], ui: UIContext) -> list[GeneratedTest]: ...

    @abstractmethod
    def emit_api_tests(self, gwt: list[GWTScenario], api: APIContext | None) -> list[GeneratedTest]: ...

    @abstractmethod
    def emit_perf_tests(self, nfr: list[NFRRequirement]) -> list[GeneratedTest]: ...

    @abstractmethod
    def emit_security_tests(self, sec: list[SecurityRequirement]) -> list[GeneratedTest]: ...

    @abstractmethod
    def emit_integration_tests(
        self, integ: list[IntegrationRequirement]
    ) -> list[GeneratedTest]: ...

    @abstractmethod
    def emit_page_objects(self, ui: UIContext) -> list[GeneratedTest]: ...

    @abstractmethod
    def framework_config(self) -> GeneratedTest:
        """Config file for the target framework (e.g. conftest.py / playwright.config.ts)."""

    def setup_instructions(self) -> str:
        """Human-readable post-generation setup notes."""
        return ""


class IntakeSource(Protocol):
    """Ticket source adapter (Jira/GitHub/Notion, REST or MCP)."""

    async def fetch(self) -> list[dict]:  # raw tickets; normalizer turns them into GWTContext
        ...


class RequirementParser(Protocol):
    """A parser turns one kind of raw input into part of a SprintInput."""

    def parse(self, raw: str) -> object: ...


class Normalizer(Protocol):
    """Prose → structured GWT. LLM-backed with a deterministic fallback."""

    async def normalize(self, tickets: list[dict]) -> SprintInput: ...
