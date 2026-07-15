"""Orchestrator — port of SmartTestGen's MasterTestAgent.

Changes vs the TS original (deliberate):
- The six 42–260-line Agent* wrapper classes collapse into a dispatch table.
- "Army mode" parallelism is asyncio.gather over the dispatch entries.
- Fault tolerance kept: each stage's failure is recorded, never fatal.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from testforge_core.models import GeneratedTest, SprintInput, UIContext
from testforge_genai.contract import TestEmitter


@dataclass
class StageResult:
    label: str
    status: str  # success | skipped | failed
    count: int = 0
    error: str | None = None


class Orchestrator:
    def __init__(self, emitter: TestEmitter) -> None:
        self.emitter = emitter

    async def run(self, sprint: SprintInput, *, parallel: bool = True) -> list[StageResult]:
        ui_ctx = await self._resolve_ui_context(sprint)

        api_ctx = None
        if sprint.openapi_spec:
            from testforge_genai.parsers import openapi

            api_ctx = await asyncio.to_thread(openapi.parse, sprint.openapi_spec)

        stages: dict[str, Callable[[], list[GeneratedTest]]] = {}
        if sprint.gwt_scenarios:
            stages["ui"] = lambda: self.emitter.emit_ui_tests(sprint.gwt_scenarios, ui_ctx)
            stages["api"] = lambda: self.emitter.emit_api_tests(sprint.gwt_scenarios, api_ctx)
            if ui_ctx.screens:
                stages["page-objects"] = lambda: self.emitter.emit_page_objects(ui_ctx)
        if sprint.nfr_requirements:
            stages["performance"] = lambda: self.emitter.emit_perf_tests(sprint.nfr_requirements)
        if sprint.security_requirements:
            stages["security"] = lambda: self.emitter.emit_security_tests(
                sprint.security_requirements
            )
        if sprint.integration_requirements:
            stages["integration"] = lambda: self.emitter.emit_integration_tests(
                sprint.integration_requirements
            )

        out_dir = Path(sprint.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        async def run_stage(label: str, fn: Callable[[], list[GeneratedTest]]) -> StageResult:
            try:
                tests = await asyncio.to_thread(fn)
                for t in tests:
                    (out_dir / t.file_name).write_text(t.content)
                return StageResult(label, "success", count=len(tests))
            except NotImplementedError as exc:
                return StageResult(label, "skipped", error=str(exc))
            except Exception as exc:  # fault-tolerant by design (matches TS behavior)
                return StageResult(label, "failed", error=str(exc))

        coros: list[Awaitable[StageResult]] = [run_stage(k, v) for k, v in stages.items()]
        if parallel:
            return list(await asyncio.gather(*coros))
        return [await c for c in coros]

    async def _resolve_ui_context(self, sprint: SprintInput) -> UIContext:
        """Selector-source priority (unchanged from TS): figma > website crawl > none."""
        if sprint.figma_url:
            # return await parsers.figma.extract(sprint.figma_url)
            return UIContext(source="figma")
        if sprint.website_url:
            # return await parsers.crawler.crawl(sprint.website_url)
            return UIContext(source="crawler")
        return UIContext(source="none")
