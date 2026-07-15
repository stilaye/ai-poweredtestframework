"""TestForge CLI — port of SmartTestGen cli/index.ts onto typer.

Commands: init | generate | emitters | gate
(intake and report subcommands land with the intake/reporting ports — see MIGRATION.md §5/§7.)
"""

from __future__ import annotations

from pathlib import Path

import typer

from testforge_core import registry

app = typer.Typer(help="TestForge — AI-powered test automation framework", no_args_is_help=True)


@app.command()
def init(directory: Path = typer.Argument(Path("."), help="Project directory")) -> None:
    """Scaffold a TestForge test project (conftest, specs/, tests/generated/)."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "specs").mkdir(exist_ok=True)
    (directory / "tests" / "generated").mkdir(parents=True, exist_ok=True)
    conftest = directory / "conftest.py"
    if not conftest.exists():
        conftest.write_text('pytest_plugins = ["testforge_runtime.plugin"]\n')
    typer.echo(f"Initialized TestForge project in {directory.resolve()}")
    typer.echo("Drop API specs into specs/ — generated tests go to tests/generated/")


@app.command()
def emitters() -> None:
    """List installed output targets (testforge.emitters entry points)."""
    for info in registry.describe():
        typer.echo(f"  {info['name']:<15} {info['display_name']} [{info['language']}]")


@app.command()
def gate(
    coverage_json: Path = typer.Argument(..., help="pytest-cov JSON report"),
    threshold: float = typer.Option(80.0, help="Minimum coverage %"),
    max_drop: float = typer.Option(2.0, help="Max allowed drop vs baseline %"),
) -> None:
    """Coverage gate — exits non-zero (blocks CI) when below threshold/baseline."""
    from testforge_reporting.coverage_gate import CoverageGate

    result = CoverageGate(threshold, max_drop).check(str(coverage_json))
    raise typer.Exit(code=0 if result.passes else 1)


def main() -> None:
    # `testforge generate` lives in testforge-genai; mounted here so one
    # console script exposes the whole toolchain.
    from testforge_genai.cli import app as genai_app

    app.add_typer(genai_app, name=None)
    app()


if __name__ == "__main__":
    main()
