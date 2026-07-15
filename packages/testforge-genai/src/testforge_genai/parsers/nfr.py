"""NFR parser — port of SmartTestGen parsers/NFRParserSkill.ts (parsing only;
test emission belongs to emitters, fixing the original's parser/emitter mixing).

Text format:
    NFR-PERF-001 [performance]
    The system SHALL respond within 500ms under normal load.
    Metric: response time | Threshold: <= 500ms | Condition: 100 concurrent users
"""

from __future__ import annotations

import re

from testforge_core.models import NFRCategory, NFRRequirement

_HEADER = re.compile(r"^(NFR-[\w-]+)\s*\[(\w+)\]")

_TOOL_MAP: dict[NFRCategory, str] = {
    NFRCategory.performance: "locust",
    NFRCategory.scalability: "locust",
    NFRCategory.throughput: "locust",
    NFRCategory.latency: "playwright + locust",
    NFRCategory.availability: "playwright",
    NFRCategory.reliability: "playwright",
}


def parse(requirements: list[dict]) -> list[NFRRequirement]:
    """Structured JSON input (from PO/architect tooling)."""
    return [_validate(NFRRequirement.model_validate(r)) for r in requirements]


def parse_from_text(raw_text: str) -> list[NFRRequirement]:
    requirements: list[NFRRequirement] = []

    for block in re.split(r"\n\s*\n", raw_text):
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if len(lines) < 2:
            continue

        header = _HEADER.match(lines[0])
        if not header:
            continue

        try:
            category = NFRCategory(header.group(2))
        except ValueError:
            continue

        requirements.append(
            NFRRequirement(
                id=header.group(1),
                category=category,
                description=lines[1],
                metric=_extract_field(lines, "Metric") or "response time",
                threshold=_extract_field(lines, "Threshold") or "TBD",
                condition=_extract_field(lines, "Condition") or "standard load",
                tool=_extract_field(lines, "Tool") or suggest_tool(category),
            )
        )

    return requirements


def parse_threshold_ms(threshold: str) -> int:
    """'<= 500ms' -> 500; '2s' -> 2000; unknown -> 2000 (shared with emitters)."""
    if ms := re.search(r"(\d+)\s*ms", threshold, re.I):
        return int(ms.group(1))
    if s := re.search(r"(\d+)\s*s", threshold, re.I):
        return int(s.group(1)) * 1000
    return 2000


def suggest_tool(category: NFRCategory) -> str:
    return _TOOL_MAP.get(category, "playwright")


def _extract_field(lines: list[str], field: str) -> str | None:
    prefix = field.lower() + ":"
    # Fields may share a line: "Metric: x | Threshold: y | Condition: z"
    for line in lines:
        for part in line.split("|"):
            part = part.strip()
            if part.lower().startswith(prefix):
                return part.split(":", 1)[1].strip()
    return None


def _validate(req: NFRRequirement) -> NFRRequirement:
    if not req.tool:
        req.tool = suggest_tool(req.category)
    return req
