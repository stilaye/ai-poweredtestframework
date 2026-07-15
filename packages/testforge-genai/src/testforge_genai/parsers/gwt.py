"""GWT parser — port of SmartTestGen parsers/GWTParserSkill.ts.

Parses Given/When/Then scenarios from Product Owner text:

    Feature: Login
    Scenario: Successful login
    Given user is on login page
    When user enters valid credentials
    Then user is redirected to dashboard
"""

from __future__ import annotations

from testforge_core.models import GWTScenario, Scenario


def parse_from_text(raw_text: str) -> list[GWTScenario]:
    features: list[GWTScenario] = []
    current_feature: GWTScenario | None = None
    current_scenario: Scenario | None = None

    for raw_line in raw_text.split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("Feature:"):
            current_feature = GWTScenario(feature=line.removeprefix("Feature:").strip())
            features.append(current_feature)

        elif line.startswith("Scenario:"):
            current_scenario = Scenario(title=line.removeprefix("Scenario:").strip())
            if current_feature is not None:
                current_feature.scenarios.append(current_scenario)

        elif line.startswith("Given") and current_scenario is not None:
            current_scenario.given.append(line.removeprefix("Given").strip())

        elif line.startswith("When") and current_scenario is not None:
            current_scenario.when.append(line.removeprefix("When").strip())

        elif line.startswith("Then") and current_scenario is not None:
            current_scenario.then.append(line.removeprefix("Then").strip())

        elif line.startswith("And") and current_scenario is not None:
            last = _last_context(current_scenario)
            if last is not None:
                last.append(line.removeprefix("And").strip())

    return features


def parse_from_json(scenarios: list[dict]) -> list[GWTScenario]:
    """Already-structured input (PO tooling) — validate through the model."""
    return [GWTScenario.model_validate(s) for s in scenarios]


def _last_context(scenario: Scenario) -> list[str] | None:
    """'And' continues the most recent Given/When/Then block."""
    if scenario.then:
        return scenario.then
    if scenario.when:
        return scenario.when
    if scenario.given:
        return scenario.given
    return None
