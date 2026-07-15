"""Coverage gate + flakiness detection — port of SmartTestGen reporting/CoverageGate.ts.

Reads pytest-cov JSON output, compares to a stored baseline, blocks CI when below
the gate or when coverage drops more than max_drop vs baseline. Flakiness detection
compares pytest-json-report outputs across multiple runs (the nightly x3 matrix).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from testforge_core.logging import log

BASELINE_PATH = Path(".coverage-baseline.json")


@dataclass
class CoverageResult:
    coverage_pct: float
    coverage_delta: float
    passes: bool
    gate: float


@dataclass
class FlakyTest:
    test_name: str
    file: str
    fail_count: int


@dataclass
class FlakinessResult:
    flaky_tests: list[FlakyTest] = field(default_factory=list)
    quarantined: list[str] = field(default_factory=list)


class CoverageGate:
    def __init__(self, gate: float = 80.0, max_drop: float = 2.0) -> None:
        self.gate = gate
        self.max_drop = max_drop

    def check(self, coverage_json_path: str, baseline_pct: float | None = None) -> CoverageResult:
        path = Path(coverage_json_path)
        if not path.exists():
            log.warning(f"Coverage file not found: {coverage_json_path}")
            return CoverageResult(0.0, 0.0, False, self.gate)

        pct = self._extract_pct(json.loads(path.read_text()))
        baseline = baseline_pct if baseline_pct is not None else self._read_baseline()
        delta = pct - baseline
        passes = pct >= self.gate and delta >= -self.max_drop

        log.info(
            f"Coverage gate: current {pct:.1f}% | baseline {baseline:.1f}% | "
            f"delta {delta:+.1f}% | gate {self.gate}% -> {'PASS' if passes else 'FAIL (blocked)'}"
        )
        if passes:
            self._write_baseline(pct)
        return CoverageResult(pct, delta, passes, self.gate)

    def detect_flakiness(self, pytest_json_paths: list[str]) -> FlakinessResult:
        """A test is FLAKY if it fails in some but not all runs (fails-in-all = broken)."""
        if len(pytest_json_paths) < 2:
            return FlakinessResult()

        outcomes: dict[str, list[str]] = {}
        for file_path in pytest_json_paths:
            path = Path(file_path)
            if not path.exists():
                continue
            data = json.loads(path.read_text())
            for test in data.get("tests", []):
                outcomes.setdefault(test["nodeid"], []).append(test["outcome"])

        result = FlakinessResult()
        for test_id, runs in outcomes.items():
            if len(runs) < 2:
                continue
            fails = runs.count("failed")
            passes = runs.count("passed")
            if fails > 0 and passes > 0:
                file, _, name = test_id.partition("::")
                result.flaky_tests.append(FlakyTest(name, file, fails))
                result.quarantined.append(test_id)
                log.warning(f"FLAKY: {test_id} — failed {fails}/{len(runs)} runs")

        log.info(f"Flakiness detection: {len(result.flaky_tests)} flaky test(s) found")
        return result

    @staticmethod
    def _extract_pct(coverage_json: dict) -> float:
        totals = coverage_json.get("totals") or {}
        if "percent_covered" in totals:
            return float(totals["percent_covered"])
        if "covered_lines" in totals and totals.get("num_statements"):
            return totals["covered_lines"] / totals["num_statements"] * 100
        return 0.0

    @staticmethod
    def _read_baseline() -> float:
        if not BASELINE_PATH.exists():
            return 0.0
        try:
            return float(json.loads(BASELINE_PATH.read_text()).get("pct", 0.0))
        except (json.JSONDecodeError, TypeError, ValueError):
            return 0.0

    @staticmethod
    def _write_baseline(pct: float) -> None:
        BASELINE_PATH.write_text(
            json.dumps(
                {"pct": pct, "updatedAt": datetime.now(timezone.utc).isoformat()}, indent=2
            )
        )
