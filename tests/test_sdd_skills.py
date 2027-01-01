from __future__ import annotations

from pathlib import Path

import pytest

from app.skill_registry import SkillRegistry

SDD_SKILLS = ["functional-graph", "sdd-impact-plan", "sdd-prerequisites"]


@pytest.fixture
def registry(skills_dir: Path) -> SkillRegistry:
    return SkillRegistry(skills_dir)


@pytest.mark.parametrize("skill_id", SDD_SKILLS)
def test_sdd_skill_loads(registry: SkillRegistry, skill_id: str) -> None:
    skill = registry.get_skill(skill_id)
    assert skill.content.startswith("# ")
    assert "## Step-by-step workflow" in skill.content
    assert "## Acceptance criteria" in skill.content
    assert ".sdd/" in skill.content


@pytest.mark.parametrize(
    ("task_type", "expected"),
    [
        ("impact_analysis", SDD_SKILLS),
        ("specification", ["sdd-impact-plan", "sdd-prerequisites"]),
        ("code_exploration", ["functional-graph"]),
    ],
)
def test_sdd_skills_selectable_by_task_type(
    registry: SkillRegistry, task_type: str, expected: list[str]
) -> None:
    ids = [s.id for s in registry.select(task_type).skills]
    for skill_id in expected:
        assert skill_id in ids


def test_sdd_skills_found_by_search_terms(registry: SkillRegistry) -> None:
    for term in ["sdd", "jira", "impact", "graphify", "joern"]:
        assert registry.search(term).count >= 1, term
    assert {r.id for r in registry.search("impact").results} >= {
        "functional-graph",
        "sdd-impact-plan",
    }
