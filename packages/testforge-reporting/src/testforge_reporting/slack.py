"""Slack summary pytest plugin — port of firefly utils/slack.reporter.ts.

Posts a pass/fail summary with duration and failed-test details after each run.
Auto-registered via pytest11 entry point; inert unless SLACK_WEBHOOK_URL is set.
"""

from __future__ import annotations

import os
import time

import httpx
import pytest

from testforge_core.logging import log

_state = {"start": 0.0, "passed": 0, "failed": 0, "skipped": 0, "failures": []}


def pytest_sessionstart(session: pytest.Session) -> None:
    _state["start"] = time.time()


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if report.when != "call":
        return
    if report.passed:
        _state["passed"] += 1
    elif report.failed:
        _state["failed"] += 1
        _state["failures"].append(report.nodeid)
    elif report.skipped:
        _state["skipped"] += 1


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    webhook = os.getenv("SLACK_WEBHOOK_URL")
    if not webhook:
        return

    duration = round(time.time() - _state["start"])
    total = _state["passed"] + _state["failed"] + _state["skipped"]
    emoji = ":white_check_mark:" if _state["failed"] == 0 else ":x:"
    lines = [
        f"{emoji} *Test run finished* — {total} tests in {duration}s",
        f"Passed: {_state['passed']} | Failed: {_state['failed']} | Skipped: {_state['skipped']}",
    ]
    if _state["failures"]:
        shown = "\n".join(f"• `{nodeid}`" for nodeid in _state["failures"][:10])
        more = len(_state["failures"]) - 10
        lines.append(f"*Failed tests:*\n{shown}" + (f"\n…and {more} more" if more > 0 else ""))

    try:
        httpx.post(webhook, json={"text": "\n".join(lines)}, timeout=10.0)
    except httpx.HTTPError as exc:
        log.warning(f"Slack report failed: {exc}")
