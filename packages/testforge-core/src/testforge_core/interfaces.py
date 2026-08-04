"""Core interfaces/ABCs: test context, assertions, step builders.

Ports: firefly test.context + data fixture semantics (TestContext),
firefly typed errors + validators (Assertions), and gives the GWT domain
model an executable counterpart (StepBuilder).

The AI test-generation contract (TestEmitter) lives in testforge_genai.contract —
core stays dependency-free of the generation engine.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any


# ── Test context ─────────────────────────────────────────────────────────────


class TestContext(ABC):
    """Per-test state: unique run id + created-resource tracking for teardown.

    Port of firefly's TestContext + data.fixture cleanup semantics: every
    resource created during a test is registered and torn down via API,
    never via UI.
    """

    def __init__(self) -> None:
        self.run_id: str = f"tf-{uuid.uuid4().hex[:10]}"
        self._resources: list[str] = []

    def track(self, resource_uri: str) -> None:
        """Register a created resource (e.g. 'user:123', 'project:abc') for cleanup."""
        self._resources.append(resource_uri)

    @property
    def tracked(self) -> tuple[str, ...]:
        return tuple(self._resources)

    @abstractmethod
    def cleanup(self) -> None:
        """Delete tracked resources in reverse creation order. Called by fixture teardown."""


# ── Assertions ───────────────────────────────────────────────────────────────


class AssertionFailure(AssertionError):
    """Typed assertion failure with context (port of firefly's error hierarchy)."""

    def __init__(self, message: str, *, actual: Any = None, expected: Any = None) -> None:
        super().__init__(message)
        self.actual = actual
        self.expected = expected


class Expectation:
    """Minimal fluent expectation. Runtime extends this (web-first UI variants
    delegate to Playwright's auto-retrying expect)."""

    def __init__(self, actual: Any, collector: list[AssertionFailure] | None = None) -> None:
        self._actual = actual
        self._collector = collector

    def _fail(self, message: str, expected: Any = None) -> None:
        failure = AssertionFailure(message, actual=self._actual, expected=expected)
        if self._collector is not None:
            self._collector.append(failure)  # soft mode: collect, don't raise
        else:
            raise failure

    def to_equal(self, expected: Any) -> "Expectation":
        if self._actual != expected:
            self._fail(f"expected {expected!r}, got {self._actual!r}", expected)
        return self

    def to_contain(self, member: Any) -> "Expectation":
        if member not in self._actual:
            self._fail(f"expected {self._actual!r} to contain {member!r}", member)
        return self

    def to_be_truthy(self) -> "Expectation":
        if not self._actual:
            self._fail(f"expected truthy, got {self._actual!r}")
        return self


class Assertions(ABC):
    """Assertion entrypoint with hard and soft (collected) modes."""

    def __init__(self) -> None:
        self._soft_failures: list[AssertionFailure] = []
        self._collecting = False

    def expect(self, actual: Any) -> Expectation:
        return Expectation(actual, self._soft_failures if self._collecting else None)

    @contextmanager
    def collect(self):
        """Soft-assertion scope: failures accumulate; raised together at exit."""
        self._collecting = True
        try:
            yield self
        finally:
            self._collecting = False
            if self._soft_failures:
                failures, self._soft_failures = self._soft_failures, []
                summary = "; ".join(str(f) for f in failures)
                raise AssertionFailure(f"{len(failures)} soft assertion(s) failed: {summary}")


# ── Step builder ─────────────────────────────────────────────────────────────


@dataclass
class StepResult:
    passed: bool
    steps: list[tuple[str, str, bool]] = field(default_factory=list)  # (kind, desc, ok)


class StepBuilder(ABC):
    """Composable Given/When/Then over UI + API actions.

    Bridges the GWT domain model (what intake/parsers produce) to executable
    steps, so generated and hand-written tests share one reporting shape.
    """

    def __init__(self) -> None:
        self._steps: list[tuple[str, str, Callable[..., Any]]] = []

    def given(self, desc: str, fn: Callable[..., Any]) -> "StepBuilder":
        self._steps.append(("given", desc, fn))
        return self

    def when(self, desc: str, fn: Callable[..., Any]) -> "StepBuilder":
        self._steps.append(("when", desc, fn))
        return self

    def then(self, desc: str, fn: Callable[..., Any]) -> "StepBuilder":
        self._steps.append(("then", desc, fn))
        return self

    @abstractmethod
    def run(self, ctx: TestContext) -> StepResult:
        """Execute steps in order; implementations decide reporting/attachment behavior."""
