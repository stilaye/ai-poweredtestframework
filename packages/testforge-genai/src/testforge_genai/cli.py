"""Generation entrypoint — `testforge generate` (wired into testforge-cli).

Usage:
    testforge generate --input examples/sprint-input.yaml --emitter pytest
"""

from __future__ import annotations

import asyncio
from importlib.metadata import entry_points
from pathlib import Path

import typer
import yaml

from testforge_core.models import SprintInput
from testforge_genai.contract import TestEmitter
from testforge_genai.orchestrator import Orchestrator

app = typer.Typer(help="TestForge AI test generation")


def load_emitter(name: str) -> TestEmitter:
    """Emitters are discovered via the 'testforge.emitters' entry-point group —
    third parties add output frameworks without touching this engine."""
    eps = {ep.name: ep for ep in entry_points(group="testforge.emitters")}
    if name not in eps:
        raise typer.BadParameter(f"Unknown emitter {name!r}. Installed: {sorted(eps)}")
    return eps[name].load()()


@app.command()
def generate(
    input: Path = typer.Option(..., help="Sprint input YAML (GWT, spec paths, NFRs...)"),
    emitter: str = typer.Option("pytest", help="Output target (entry-point name)"),
    output_dir: Path = typer.Option(Path("tests/generated"), help="Never writes outside this dir"),
    sequential: bool = typer.Option(False, help="Disable parallel stage fan-out"),
) -> None:
    sprint = SprintInput.model_validate(yaml.safe_load(input.read_text()))
    sprint.output_dir = str(output_dir)

    orch = Orchestrator(load_emitter(emitter))
    results = asyncio.run(orch.run(sprint, parallel=not sequential))

    for r in results:
        icon = {"success": "+", "skipped": "~", "failed": "!"}[r.status]
        typer.echo(f" [{icon}] {r.label:<14} {r.status:<8} {r.count or ''} {r.error or ''}")
    if any(r.status == "failed" for r in results):
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
