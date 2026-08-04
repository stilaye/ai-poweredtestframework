"""Prose -> GWT normalizer — port of SmartTestGen intake/UserStoryNormalizer.ts.

Converts freeform ticket text into structured GWTContext using the Claude API,
falling back to keyword extraction if the API is unavailable. Output shape
matches the GWT parser — zero downstream changes needed.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

from testforge_core.logging import log
from testforge_core.models import GWTContext, IntakeSourceName

DEFAULT_MODEL = os.getenv("ANTHROPIC_MODEL_INTAKE", "claude-haiku-4-5-20251001")


@dataclass
class RawTicket:
    id: str
    title: str
    source: IntakeSourceName
    description: str | None = None
    acceptance_criteria: str | None = None
    story_points: int | None = None
    labels: list[str] = field(default_factory=list)
    assignee: str | None = None


def normalize(tickets: list[RawTicket], *, model: str = DEFAULT_MODEL) -> list[GWTContext]:
    log.info(f"Normalizing {len(tickets)} ticket(s) -> GWTContext...")
    results: list[GWTContext] = []
    for ticket in tickets:
        try:
            results.append(_normalize_one(ticket, model))
            log.info(f"  ok {ticket.id}: {ticket.title[:50]}")
        except Exception as err:
            log.warning(f"  {ticket.id} normalization failed: {err} — using fallback")
            results.append(_fallback_normalize(ticket))
    return results


def _normalize_one(ticket: RawTicket, model: str) -> GWTContext:
    import anthropic

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    message = client.messages.create(
        model=model,
        max_tokens=512,
        messages=[{"role": "user", "content": _build_prompt(ticket)}],
    )
    text = message.content[0].text if message.content and message.content[0].type == "text" else ""
    parsed = _parse_gwt_from_response(text)
    return _to_context(ticket, **parsed)


def _build_prompt(ticket: RawTicket) -> str:
    description = f"Description: {ticket.description}" if ticket.description else ""
    criteria = (
        f"Acceptance Criteria: {ticket.acceptance_criteria}" if ticket.acceptance_criteria else ""
    )
    return f"""Extract Given/When/Then test conditions from this ticket. Return ONLY valid JSON.

Ticket ID: {ticket.id}
Title: {ticket.title}
{description}
{criteria}

Return JSON in this exact format (arrays of short strings):
{{
  "given": ["precondition 1", "precondition 2"],
  "when": ["action 1", "action 2"],
  "then": ["expected outcome 1", "expected outcome 2"]
}}

Rules:
- Each item is one short sentence (max 15 words)
- Extract from acceptance criteria first, description second
- If not enough context, infer reasonable test conditions from the title
- Never return empty arrays — always at least one item per key"""


def _parse_gwt_from_response(text: str) -> dict[str, list[str]]:
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        raise ValueError("No JSON found in LLM response")
    parsed = json.loads(match.group(0))
    if not all(isinstance(parsed.get(k), list) for k in ("given", "when", "then")):
        raise ValueError("Invalid GWT structure in LLM response")
    return {k: [item for item in parsed[k] if item] for k in ("given", "when", "then")}


# ── Keyword fallback (no API required) ───────────────────────────────────


def _fallback_normalize(ticket: RawTicket) -> GWTContext:
    text = " ".join(
        filter(None, [ticket.title, ticket.description, ticket.acceptance_criteria])
    ).lower()
    return _to_context(
        ticket,
        given=_extract_given(text, ticket.title),
        when=_extract_when(text, ticket.title),
        then=_extract_then(text, ticket.title),
    )


def _extract_given(text: str, title: str) -> list[str]:
    if m := re.search(r"given[:\s]+(.+?)(?:when|then|$)", text, re.I):
        return [m.group(1).strip()]
    return [f"user is on the {' '.join(title.split()[-2:])} page"]


def _extract_when(text: str, title: str) -> list[str]:
    if m := re.search(r"when[:\s]+(.+?)(?:then|given|$)", text, re.I):
        return [m.group(1).strip()]
    return [f"user performs {title}"]


def _extract_then(text: str, title: str) -> list[str]:
    if m := re.search(r"then[:\s]+(.+?)(?:given|when|$)", text, re.I):
        return [m.group(1).strip()]
    if m := re.search(r"acceptance criteria[:\s]+(.+?)(?:\n|$)", text, re.I):
        return [m.group(1).strip()]
    return [f"the {title.lower()} feature works as expected"]


def _to_context(
    ticket: RawTicket, given: list[str], when: list[str], then: list[str]
) -> GWTContext:
    return GWTContext(
        ticket_id=ticket.id,
        title=ticket.title,
        source=ticket.source,
        description=ticket.description,
        acceptance_criteria=ticket.acceptance_criteria,
        story_points=ticket.story_points,
        labels=ticket.labels,
        assignee=ticket.assignee,
        given=given,
        when=when,
        then=then,
    )
