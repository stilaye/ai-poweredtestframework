"""Port of SmartTestGen tests/unit/reporting/CoverageGate.test.ts.

Uses tmp_path instead of fs mocks — pytest's fixture is simpler than jest.mock.
"""

import json

from testforge_reporting.coverage_gate import CoverageGate


def _write_coverage(tmp_path, payload: dict) -> str:
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps(payload))
    return str(path)


class TestCheck:
    def test_fails_when_coverage_file_missing(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        result = CoverageGate(80, 2).check(str(tmp_path / "missing.json"))
        assert result.coverage_pct == 0
        assert result.passes is False
        assert result.gate == 80

    def test_passes_above_gate_with_no_baseline_drop(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        path = _write_coverage(tmp_path, {"totals": {"percent_covered": 85}})
        result = CoverageGate(80, 2).check(path, baseline_pct=84)
        assert result.coverage_pct == 85
        assert result.coverage_delta == 1
        assert result.passes is True

    def test_fails_below_gate_threshold(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        path = _write_coverage(tmp_path, {"totals": {"percent_covered": 75}})
        result = CoverageGate(80, 2).check(path, baseline_pct=75)
        assert result.coverage_pct == 75
        assert result.passes is False

    def test_fails_when_drop_exceeds_max_drop(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        path = _write_coverage(tmp_path, {"totals": {"percent_covered": 82}})
        result = CoverageGate(80, 2).check(path, baseline_pct=85)  # -3% > maxDrop 2%
        assert result.coverage_delta == -3
        assert result.passes is False

    def test_derives_pct_from_line_counts_when_percent_absent(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        path = _write_coverage(
            tmp_path, {"totals": {"covered_lines": 90, "num_statements": 100}}
        )
        result = CoverageGate(80, 2).check(path, baseline_pct=90)
        assert result.coverage_pct == 90.0


class TestDetectFlakiness:
    def test_flags_tests_that_fail_some_but_not_all_runs(self, tmp_path):
        runs = [
            {"tests": [{"nodeid": "tests/test_a.py::test_x", "outcome": "passed"},
                       {"nodeid": "tests/test_a.py::test_y", "outcome": "failed"}]},
            {"tests": [{"nodeid": "tests/test_a.py::test_x", "outcome": "failed"},
                       {"nodeid": "tests/test_a.py::test_y", "outcome": "failed"}]},
            {"tests": [{"nodeid": "tests/test_a.py::test_x", "outcome": "passed"},
                       {"nodeid": "tests/test_a.py::test_y", "outcome": "failed"}]},
        ]
        paths = []
        for i, run in enumerate(runs):
            p = tmp_path / f"run{i}.json"
            p.write_text(json.dumps(run))
            paths.append(str(p))

        result = CoverageGate().detect_flakiness(paths)
        # test_x is flaky (1/3 failed); test_y failed all runs -> genuinely broken, not flaky
        assert [t.test_name for t in result.flaky_tests] == ["test_x"]
        assert result.quarantined == ["tests/test_a.py::test_x"]

    def test_requires_at_least_two_runs(self):
        assert CoverageGate().detect_flakiness(["one.json"]).flaky_tests == []
