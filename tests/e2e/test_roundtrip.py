"""Round-trip test — the consolidation's definition of done (MIGRATION.md §5).

sprint input -> orchestrator -> generated files on disk -> pytest collects them.
Generated tests are expected to FAIL when run (they assert against an app that
doesn't exist here) — the invariant is that they are valid, collectable pytest.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys

from testforge_core.models import GWTScenario, Scenario, SprintInput
from testforge_genai.emitters.pytest_emitter import PytestEmitter
from testforge_genai.orchestrator import Orchestrator


def test_generate_then_collect(tmp_path):
    sprint = SprintInput(
        sprint_name="roundtrip",
        gwt_scenarios=[
            GWTScenario(
                feature="Login",
                scenarios=[
                    Scenario(
                        title="Valid login",
                        given=["user is on login page"],
                        when=["user clicks the submit button"],
                        then=["user is redirected to dashboard"],
                    )
                ],
            )
        ],
        output_dir=str(tmp_path / "generated"),
    )

    results = asyncio.run(Orchestrator(PytestEmitter()).run(sprint))

    by_label = {r.label: r for r in results}
    assert by_label["ui"].status == "success", by_label["ui"].error
    assert by_label["ui"].count == 1

    generated = list((tmp_path / "generated").glob("test_*.py"))
    assert generated, "no test files written"

    # The generated suite must be collectable by pytest (not runnable-green:
    # it targets an app that doesn't exist in this environment).
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", str(tmp_path / "generated"), "-p", "no:cacheprovider"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert proc.returncode == 0, f"pytest could not collect generated tests:\n{proc.stdout}\n{proc.stderr}"
    assert "test_valid_login" in proc.stdout
