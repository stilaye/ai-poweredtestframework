"""Guard against drift between the two skill copies.

Skills live in two places on purpose:

  .claude/skills/<name>/SKILL.md   → auto-discovered by Claude Code in this repo
  skills/<name>.md                 → flat mirror, loaded as a Claude API system
                                     prompt (see README "Skills as prompt templates")

Nothing in git enforces that the pair stays identical, so editing one and
forgetting the other is a silent failure — this test makes it a loud one.

If you intentionally add a Claude-Code-only skill (one that needs tools that
don't exist in an API system-prompt context), add it to CLAUDE_CODE_ONLY below
with a reason rather than creating a dead flat mirror.
"""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CLAUDE_SKILLS_DIR = REPO_ROOT / ".claude" / "skills"
FLAT_SKILLS_DIR = REPO_ROOT / "skills"

# Skills that deliberately have no flat mirror, and why.
CLAUDE_CODE_ONLY: dict[str, str] = {
    "playwright-cli": (
        "drives a real browser via the Bash tool; meaningless as an API system prompt"
    ),
}


def _claude_skill_names() -> list[str]:
    return sorted(p.parent.name for p in CLAUDE_SKILLS_DIR.glob("*/SKILL.md"))


def _flat_skill_names() -> list[str]:
    return sorted(p.stem for p in FLAT_SKILLS_DIR.glob("*.md"))


def test_skills_directories_exist() -> None:
    assert CLAUDE_SKILLS_DIR.is_dir(), f"missing {CLAUDE_SKILLS_DIR}"
    assert FLAT_SKILLS_DIR.is_dir(), f"missing {FLAT_SKILLS_DIR}"
    assert _claude_skill_names(), "no skills found under .claude/skills/*/SKILL.md"


@pytest.mark.parametrize("name", _claude_skill_names())
def test_flat_mirror_matches_claude_skill(name: str) -> None:
    """Every .claude skill has a byte-identical flat mirror (or is allowlisted)."""
    flat = FLAT_SKILLS_DIR / f"{name}.md"

    if name in CLAUDE_CODE_ONLY:
        assert not flat.exists(), (
            f"{name} is listed in CLAUDE_CODE_ONLY ({CLAUDE_CODE_ONLY[name]}) "
            f"but a flat mirror exists at {flat.relative_to(REPO_ROOT)}. "
            "Either delete the mirror or drop the skill from the allowlist."
        )
        return

    canonical = CLAUDE_SKILLS_DIR / name / "SKILL.md"
    assert flat.exists(), (
        f"{name} has no flat mirror. Run:\n"
        f"    cp {canonical.relative_to(REPO_ROOT)} {flat.relative_to(REPO_ROOT)}\n"
        "or add it to CLAUDE_CODE_ONLY if it can't work as an API system prompt."
    )
    assert flat.read_text() == canonical.read_text(), (
        f"{name} has drifted between its two copies. Reconcile them, then:\n"
        f"    cp {canonical.relative_to(REPO_ROOT)} {flat.relative_to(REPO_ROOT)}"
    )


def test_no_orphaned_flat_skills() -> None:
    """Every flat mirror traces back to a .claude skill — no leftovers."""
    orphans = set(_flat_skill_names()) - set(_claude_skill_names())
    assert not orphans, (
        f"flat skills with no .claude/skills counterpart: {sorted(orphans)}. "
        "Delete them, or add the missing .claude/skills/<name>/SKILL.md."
    )
