"""Plugin registry — port of SmartTestGen core/PluginRegistry.ts.

Instead of a hard-coded map, emitters are discovered from the
'testforge.emitters' entry-point group, so third-party packages can add
output frameworks without modifying this file (register in pyproject.toml).
"""

from __future__ import annotations

from importlib.metadata import entry_points
from typing import Any

_GROUP = "testforge.emitters"


def get(name: str) -> Any:
    """Get an emitter instance by entry-point name (e.g. 'pytest')."""
    eps = {ep.name: ep for ep in entry_points(group=_GROUP)}
    if name not in eps:
        raise KeyError(f'Unknown emitter: "{name}". Available: {", ".join(sorted(eps)) or "none"}')
    return eps[name].load()()


def list_names() -> list[str]:
    return sorted(ep.name for ep in entry_points(group=_GROUP))


def describe() -> list[dict[str, str]]:
    out = []
    for ep in entry_points(group=_GROUP):
        cls = ep.load()
        out.append(
            {
                "name": ep.name,
                "display_name": getattr(cls, "display_name", ep.name),
                "language": getattr(cls, "language", "unknown"),
            }
        )
    return sorted(out, key=lambda d: d["name"])
