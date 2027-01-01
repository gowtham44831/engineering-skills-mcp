from __future__ import annotations

from pathlib import Path

import pytest

from app.skill_registry import SkillRegistry

SDD_SKILLS = [
    "functional-graph",
    "sdd-impact-plan",
    "sdd-plan",
    "sdd-prerequisites",
    "sdd-specify",
    "sdd-tasks",
]

# Mandatory headings and markers of the Spec Kit template embedded in each
# skill. The skills must keep these verbatim so generated artifacts stay in the
# Spec Kit format.
SPECKIT_TEMPLATE_HEADINGS = {
    "sdd-specify": [
        "# Feature Specification: [FEATURE NAME]",
        "## User Scenarios & Testing *(mandatory)*",
        "### User Story 1 - [Brief Title] (Priority: P1)",
        "### User Story 2 - [Brief Title] (Priority: P2)",
        "### User Story 3 - [Brief Title] (Priority: P3)",
        "### Edge Cases",
        "## Requirements *(mandatory)*",
        "### Functional Requirements",
        "### Key Entities *(include if feature involves data)*",
        "## Success Criteria *(mandatory)*",
        "### Measurable Outcomes",
        "## Assumptions",
    ],
    "sdd-plan": [
        "# Implementation Plan: [FEATURE]",
        "## Summary",
        "## Technical Context",
        "## Constitution Check",
        "*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*",
        "## Project Structure",
        "### Documentation (this feature)",
        "### Source Code (repository root)",
        "## Complexity Tracking",
    ],
    "sdd-tasks": [
        "# Tasks: [FEATURE NAME]",
        "## Format: `[ID] [P?] [Story] Description`",
        "## Path Conventions",
        "## Phase 1: Setup (Shared Infrastructure)",
        "## Phase 2: Foundational (Blocking Prerequisites)",
        "## Phase 3: User Story 1 - [Title] (Priority: P1) 🎯 MVP",
        "## Phase 4: User Story 2 - [Title] (Priority: P2)",
        "## Phase 5: User Story 3 - [Title] (Priority: P3)",
        "## Phase N: Polish & Cross-Cutting Concerns",
        "## Dependencies & Execution Order",
        "## Parallel Example: User Story 1",
        "## Implementation Strategy",
        "## Notes",
    ],
}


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
        ("impact_analysis", ["functional-graph", "sdd-impact-plan", "sdd-prerequisites"]),
        ("specification", ["sdd-impact-plan", "sdd-prerequisites", "sdd-specify"]),
        ("planning", ["sdd-plan", "sdd-tasks"]),
        ("code_exploration", ["functional-graph"]),
    ],
)
def test_sdd_skills_selectable_by_task_type(
    registry: SkillRegistry, task_type: str, expected: list[str]
) -> None:
    ids = [s.id for s in registry.select(task_type).skills]
    for skill_id in expected:
        assert skill_id in ids


@pytest.mark.parametrize("skill_id", list(SPECKIT_TEMPLATE_HEADINGS))
def test_speckit_template_headings_present(registry: SkillRegistry, skill_id: str) -> None:
    content = registry.get_skill(skill_id).content
    for heading in SPECKIT_TEMPLATE_HEADINGS[skill_id]:
        assert heading in content, f"{skill_id} is missing template heading {heading!r}"


def test_speckit_id_formats_and_markers(registry: SkillRegistry) -> None:
    specify = registry.get_skill("sdd-specify").content
    for marker in ["FR-001", "SC-001", "[NEEDS CLARIFICATION", "**Given**", "**When**", "**Then**"]:
        assert marker in specify, marker

    tasks = registry.get_skill("sdd-tasks").content
    for marker in ["- [ ] T001", "[P]", "[US1]", "**Checkpoint**"]:
        assert marker in tasks, marker


def test_sdd_skills_found_by_search_terms(registry: SkillRegistry) -> None:
    for term in ["sdd", "jira", "impact", "graphify", "joern"]:
        assert registry.search(term).count >= 1, term
    assert {r.id for r in registry.search("impact").results} >= {
        "functional-graph",
        "sdd-impact-plan",
    }
