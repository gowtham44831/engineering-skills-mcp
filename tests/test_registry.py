from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.skill_registry import (
    RegistryConfigError,
    SkillDisabledError,
    SkillFileError,
    SkillNotFoundError,
    SkillRegistry,
)

NEW_SKILL_YAML = """
  python-fastapi:
    name: FastAPI Services
    description: Standards for FastAPI services
    version: 0.1.0
    tags: [python, fastapi, backend]
    task_types: [backend_implementation]
    path: python-fastapi/SKILL.md
"""


@pytest.fixture
def registry(skills_dir: Path) -> SkillRegistry:
    return SkillRegistry(skills_dir)


def write_registry(skills_dir: Path, text: str) -> None:
    (skills_dir / "registry.yaml").write_text(text, encoding="utf-8")


def set_enabled(skills_dir: Path, skill_id: str, enabled: bool) -> None:
    path = skills_dir / "registry.yaml"
    lines = path.read_text().splitlines()
    out, in_skill = [], False
    for line in lines:
        if line.startswith("  ") and not line.startswith("    "):
            in_skill = line.strip() == f"{skill_id}:"
        if in_skill and line.strip().startswith("enabled:"):
            line = f"    enabled: {'true' if enabled else 'false'}"
        out.append(line)
    path.write_text("\n".join(out) + "\n")


# ------------------------------------------------------------------- listing


def test_lists_all_example_skills(registry: SkillRegistry) -> None:
    result = registry.list_skills()
    assert [s.id for s in result.skills] == [
        "architecture-review",
        "functional-graph",
        "karate",
        "sdd-impact-plan",
        "sdd-plan",
        "sdd-prerequisites",
        "sdd-specify",
        "sdd-tasks",
        "spring-boot",
    ]
    assert result.count == 9
    spring = next(s for s in result.skills if s.id == "spring-boot")
    assert spring.name == "Spring Boot Engineering"
    assert spring.version == "1.0.0"
    assert spring.tags == ["java", "spring", "backend"]


def test_list_filters_by_tags_and_task_type(registry: SkillRegistry) -> None:
    assert [s.id for s in registry.list_skills(tags=["testing"]).skills] == ["karate"]
    assert [s.id for s in registry.list_skills(tags=["JAVA", "spring"]).skills] == ["spring-boot"]
    assert registry.list_skills(tags=["java", "testing"]).count == 0
    assert [s.id for s in registry.list_skills(task_type="code_review").skills] == ["spring-boot"]
    assert registry.list_skills(task_type="unknown").count == 0


def test_list_task_types(registry: SkillRegistry) -> None:
    assert registry.list_task_types().task_types == [
        "api_regression",
        "architecture_review",
        "backend_implementation",
        "code_exploration",
        "code_review",
        "impact_analysis",
        "planning",
        "specification",
        "test_generation",
    ]


# ----------------------------------------------------------------- retrieval


def test_get_skill_returns_markdown_and_metadata(registry: SkillRegistry) -> None:
    skill = registry.get_skill("karate")
    assert skill.content.startswith("# Karate API Testing")
    assert skill.version == "1.0.0"
    assert skill.task_types == ["api_regression", "test_generation"]
    assert skill.content_type == "text/markdown"


def test_get_metadata_excludes_content(registry: SkillRegistry) -> None:
    meta = registry.get_metadata("architecture-review")
    assert meta.path == "architecture-review/SKILL.md"
    assert "content" not in meta.model_dump()


@pytest.mark.parametrize("skill_id", ["nope", "../etc/passwd", "", "Spring-Boot"])
def test_unknown_skill_ids_rejected(registry: SkillRegistry, skill_id: str) -> None:
    with pytest.raises(SkillNotFoundError):
        registry.get_skill(skill_id)
    with pytest.raises(SkillNotFoundError):
        registry.get_metadata(skill_id)


# -------------------------------------------------------------------- search


def test_keyword_search_ranks_by_relevance(registry: SkillRegistry) -> None:
    result = registry.search("api testing")
    assert result.results[0].id == "karate"
    assert set(result.results[0].matched_terms) == {"api", "testing"}

    result = registry.search("Spring backend java")
    assert result.results[0].id == "spring-boot"
    assert result.results[0].score > 0


def test_search_is_deterministic_and_handles_no_matches(registry: SkillRegistry) -> None:
    assert registry.search("scalability").results[0].id == "architecture-review"
    assert registry.search("kubernetes").count == 0
    assert registry.search("!!!").count == 0
    assert registry.search("standards") == registry.search("standards")
    assert [r.id for r in registry.search("standards").results] == ["karate", "spring-boot"]


def test_search_limit(registry: SkillRegistry) -> None:
    assert registry.search("standards", limit=1).count == 1


# ----------------------------------------------------------------- selection


def test_select_by_task_type_with_explanation(registry: SkillRegistry) -> None:
    result = registry.select("code_review")
    assert [s.id for s in result.skills] == ["spring-boot"]
    assert "code_review" in result.skills[0].explanation


def test_select_with_keywords_boosts_and_adds_matches(registry: SkillRegistry) -> None:
    result = registry.select("architecture_review", keywords=["reliability", "api"])
    ids = [s.id for s in result.skills]
    assert ids[0] == "architecture-review"
    assert "karate" in ids  # keyword-only match ranks lower
    karate = next(s for s in result.skills if s.id == "karate")
    assert "matches keywords: api" in karate.explanation
    assert "supports task type" not in karate.explanation


def test_select_unknown_task_type_returns_empty(registry: SkillRegistry) -> None:
    assert registry.select("data_migration").count == 0


# ---------------------------------------------------------- disabled skills


def test_disabled_skills_hidden_and_not_retrievable(registry: SkillRegistry, skills_dir: Path) -> None:
    set_enabled(skills_dir, "karate", False)
    assert "karate" not in [s.id for s in registry.list_skills().skills]
    assert registry.search("karate").count == 0
    assert "api_regression" not in registry.list_task_types().task_types
    assert registry.select("api_regression").count == 0
    with pytest.raises(SkillDisabledError):
        registry.get_skill("karate")
    with pytest.raises(SkillDisabledError):
        registry.get_metadata("karate")


# ------------------------------------------------------ errors and validation


def test_missing_markdown_file(registry: SkillRegistry, skills_dir: Path) -> None:
    (skills_dir / "karate" / "SKILL.md").unlink()
    with pytest.raises(SkillFileError, match="not found"):
        registry.get_skill("karate")
    # Metadata and listing still work.
    assert registry.get_metadata("karate").id == "karate"


def test_missing_registry_file(tmp_path: Path) -> None:
    with pytest.raises(RegistryConfigError, match="registry file not found"):
        SkillRegistry(tmp_path).list_skills()


@pytest.mark.parametrize(
    "text",
    ["skills: [unclosed", "skills:\n  a: {name: x\n", "\tskills: {}"],
)
def test_invalid_yaml(registry: SkillRegistry, skills_dir: Path, text: str) -> None:
    write_registry(skills_dir, text)
    with pytest.raises(RegistryConfigError, match="invalid YAML"):
        registry.list_skills()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("- just\n- a list\n", "must contain a mapping"),
        (
            "skills:\n  Bad_ID:\n    name: x\n    description: y\n    version: 1.0.0\n    path: a.md\n",
            "skills",
        ),
        ("skills:\n  ok:\n    name: x\n    description: y\n    version: one\n    path: a.md\n", "version"),
        ("skills:\n  ok:\n    description: y\n    version: 1.0.0\n    path: a.md\n", "name"),
        (
            "skills:\n  ok:\n    name: x\n    description: y\n    version: 1.0.0\n    path: a.txt\n",
            "Markdown",
        ),
        (
            "skills:\n  ok:\n    name: x\n    description: y\n    version: 1.0.0\n    path: a.md\n    shell: rm\n",
            "Extra inputs",
        ),
        ("unexpected: 1\n", "unexpected"),
    ],
)
def test_invalid_registry_entries(registry: SkillRegistry, skills_dir: Path, text: str, message: str) -> None:
    write_registry(skills_dir, text)
    with pytest.raises(RegistryConfigError, match=message):
        registry.list_skills()


def test_duplicate_skill_ids_rejected(registry: SkillRegistry, skills_dir: Path) -> None:
    text = (skills_dir / "registry.yaml").read_text()
    text += "\n  karate:\n    name: Dup\n    description: d\n    version: 1.0.0\n    path: karate/SKILL.md\n"
    write_registry(skills_dir, text)
    with pytest.raises(RegistryConfigError, match="duplicate key 'karate'"):
        registry.list_skills()


def test_empty_registry_is_valid(registry: SkillRegistry, skills_dir: Path) -> None:
    write_registry(skills_dir, "")
    assert registry.list_skills().count == 0


def test_yaml_python_tags_are_not_executed(registry: SkillRegistry, skills_dir: Path) -> None:
    write_registry(skills_dir, "skills: !!python/object/apply:os.system ['echo pwned']\n")
    with pytest.raises(RegistryConfigError, match="invalid YAML"):
        registry.list_skills()


# ------------------------------------------------------------ path security


@pytest.mark.parametrize("bad_path", ["../outside.md", "/etc/passwd.md", "a/../../x.md", "./a.md", "a\\b.md"])
def test_path_traversal_rejected_by_validation(
    registry: SkillRegistry, skills_dir: Path, bad_path: str
) -> None:
    write_registry(
        skills_dir,
        f"skills:\n  evil:\n    name: x\n    description: y\n    version: 1.0.0\n    path: '{bad_path}'\n",
    )
    with pytest.raises(RegistryConfigError, match="path"):
        registry.list_skills()


def test_symlinked_file_escape_rejected(registry: SkillRegistry, skills_dir: Path, tmp_path: Path) -> None:
    secret = tmp_path / "secret.md"
    secret.write_text("TOP SECRET")
    target = skills_dir / "karate" / "SKILL.md"
    target.unlink()
    os.symlink(secret, target)
    with pytest.raises(SkillFileError, match="outside the skills directory"):
        registry.get_skill("karate")


def test_symlinked_directory_escape_rejected(
    registry: SkillRegistry, skills_dir: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "SKILL.md").write_text("TOP SECRET")
    os.symlink(outside, skills_dir / "linked")
    write_registry(
        skills_dir,
        "skills:\n  linked:\n    name: x\n    description: y\n    version: 1.0.0\n    path: linked/SKILL.md\n",
    )
    with pytest.raises(SkillFileError, match="outside the skills directory"):
        registry.get_skill("linked")


def test_symlink_inside_root_is_allowed(registry: SkillRegistry, skills_dir: Path) -> None:
    os.symlink(skills_dir / "karate", skills_dir / "karate-alias")
    text = (
        (skills_dir / "registry.yaml")
        .read_text()
        .replace("path: karate/SKILL.md", "path: karate-alias/SKILL.md")
    )
    write_registry(skills_dir, text)
    assert registry.get_skill("karate").content.startswith("# Karate")


def test_oversized_skill_file_rejected(skills_dir: Path) -> None:
    registry = SkillRegistry(skills_dir, max_file_bytes=5000)
    with pytest.raises(SkillFileError, match="exceeds"):
        registry.get_skill("karate")


# ----------------------------------------------------------- hot reloading


def test_content_changes_without_restart(registry: SkillRegistry, skills_dir: Path) -> None:
    assert "UPDATED" not in registry.get_skill("spring-boot").content
    (skills_dir / "spring-boot" / "SKILL.md").write_text("# Spring Boot Engineering\n\nUPDATED rules\n")
    assert registry.get_skill("spring-boot").content == "# Spring Boot Engineering\n\nUPDATED rules\n"


def test_registry_changes_without_restart(registry: SkillRegistry, skills_dir: Path) -> None:
    (skills_dir / "python-fastapi").mkdir()
    (skills_dir / "python-fastapi" / "SKILL.md").write_text("# FastAPI Services\n")
    with (skills_dir / "registry.yaml").open("a") as fh:
        fh.write(NEW_SKILL_YAML)
    assert "python-fastapi" in [s.id for s in registry.list_skills().skills]
    assert registry.get_skill("python-fastapi").content == "# FastAPI Services\n"
    assert (
        next(s.id for s in registry.select("backend_implementation", ["fastapi"]).skills) == "python-fastapi"
    )

    set_enabled(skills_dir, "spring-boot", False)
    assert "spring-boot" not in [s.id for s in registry.list_skills().skills]
