"""Analytics pytest plugin — port of firefly utils/analytics.reporter.ts.

Appends run records to test-results/analytics.json for trend analysis,
flakiness detection (passed-on-retry), and slow-test tracking. Keeps the
same JSON shape as the firefly reporter so existing tooling keeps working.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

MAX_RUNS = int(os.getenv("TF_ANALYTICS_MAX_RUNS", "100"))
OUTPUT_DIR = Path(os.getenv("TF_ANALYTICS_DIR", "test-results"))

_run = {"start": 0.0, "tests": [], "summary": {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "flaky": 0}}


def pytest_sessionstart(session: pytest.Session) -> None:
    _run["start"] = time.time()


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if report.when != "call":
        return
    status = "passed" if report.passed else ("failed" if report.failed else "skipped")
    # pytest-rerunfailures marks reruns; passed-after-rerun == flaky
    retries = getattr(report, "rerun", 0) or 0
    flaky = status == "passed" and retries > 0
    _run["tests"].append(
        {
            "title": report.nodeid,
            "file": report.fspath,
            "status": status,
            "duration": round(report.duration * 1000),
            "retries": retries,
            "flaky": flaky,
        }
    )
    _run["summary"][status] += 1
    if flaky:
        _run["summary"]["flaky"] += 1


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    if not _run["tests"]:
        return
    _run["summary"]["total"] = len(_run["tests"])

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / "analytics.json"
    data = {"runs": [], "flakyTests": {}, "slowTests": {}}
    if path.exists():
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError:
            pass

    record = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "duration": round((time.time() - _run["start"]) * 1000),
        "status": "passed" if exitstatus == 0 else "failed",
        "environment": os.getenv("BASE_URL", "unknown"),
        "isCI": bool(os.getenv("CI")),
        "branch": os.getenv("GITHUB_REF_NAME", "local"),
        "summary": _run["summary"],
        "tests": _run["tests"],
    }
    data["runs"] = (data.get("runs", []) + [record])[-MAX_RUNS:]

    for t in _run["tests"]:
        if t["flaky"]:
            data.setdefault("flakyTests", {})
            data["flakyTests"][t["title"]] = data["flakyTests"].get(t["title"], 0) + 1

    path.write_text(json.dumps(data, indent=2))
