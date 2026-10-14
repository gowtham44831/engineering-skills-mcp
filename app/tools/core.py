"""Core skill tools. They are generic over the registry, so new skills never need new tools."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.models import (
    SKILL_ID_PATTERN,
    SearchResults,
    SelectionResults,
    SkillContent,
    SkillList,
    SkillMetadata,
    TaskTypeList,
)
from app.tools.base import ToolContext, ToolDefinition

SkillIdArg = Annotated[str, Field(pattern=SKILL_ID_PATTERN, description="Skill ID, e.g. 'spring-boot'.")]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListSkillsInput(_Input):
    tags: list[str] | None = Field(default=None, description="Only return skills having all of these tags.")
    task_type: str | None = Field(default=None, description="Only return skills supporting this task type.")


class SearchSkillsInput(_Input):
    query: str = Field(min_length=1, max_length=500, description="Free-text keywords to search for.")
    limit: int = Field(default=10, ge=1, le=50, description="Maximum number of results.")


class SelectSkillsInput(_Input):
    task_type: str = Field(min_length=1, max_length=64, description="Task type, e.g. 'code_review'.")
    keywords: list[str] | None = Field(default=None, description="Optional keywords to refine selection.")
    limit: int = Field(default=10, ge=1, le=50)


class SkillIdInput(_Input):
    skill_id: SkillIdArg


class NoInput(_Input):
    pass


def _list_skills(args: ListSkillsInput, ctx: ToolContext) -> SkillList:
    return ctx.skills.list_skills(tags=args.tags, task_type=args.task_type)


def _search_skills(args: SearchSkillsInput, ctx: ToolContext) -> SearchResults:
    return ctx.skills.search(args.query, limit=args.limit)


def _select_skills(args: SelectSkillsInput, ctx: ToolContext) -> SelectionResults:
    return ctx.skills.select(args.task_type, keywords=args.keywords, limit=args.limit)


def _get_skill(args: SkillIdInput, ctx: ToolContext) -> SkillContent:
    return ctx.skills.get_skill(args.skill_id)


def _get_skill_metadata(args: SkillIdInput, ctx: ToolContext) -> SkillMetadata:
    return ctx.skills.get_metadata(args.skill_id)


def _list_task_types(_: NoInput, ctx: ToolContext) -> TaskTypeList:
    return ctx.skills.list_task_types()


def core_tools() -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name="list_skills",
            title="List skills",
            description="List enabled engineering skills (ID, name, description, version, tags). "
            "Optionally filter by tags (all must match) and task type.",
            input_model=ListSkillsInput,
            output_model=SkillList,
            handler=_list_skills,
            source="core",
        ),
        ToolDefinition(
            name="search_skills",
            title="Search skills",
            description="Deterministic keyword search over skill IDs, names, descriptions, tags, and "
            "task types. Results are ranked by score.",
            input_model=SearchSkillsInput,
            output_model=SearchResults,
            handler=_search_skills,
            source="core",
        ),
        ToolDefinition(
            name="select_skills",
            title="Select skills for a task",
            description="Select the skills relevant to an engineering task type, optionally refined by "
            "keywords, with a short explanation for each selection.",
            input_model=SelectSkillsInput,
            output_model=SelectionResults,
            handler=_select_skills,
            source="core",
        ),
        ToolDefinition(
            name="get_skill",
            title="Get skill instructions",
            description="Return the complete Markdown instructions, metadata, and version of a skill. "
            "The content is instructional guidance to read, not code to execute.",
            input_model=SkillIdInput,
            output_model=SkillContent,
            handler=_get_skill,
            source="core",
        ),
        ToolDefinition(
            name="get_skill_metadata",
            title="Get skill metadata",
            description="Return a skill's metadata without the Markdown content.",
            input_model=SkillIdInput,
            output_model=SkillMetadata,
            handler=_get_skill_metadata,
            source="core",
        ),
        ToolDefinition(
            name="list_task_types",
            title="List task types",
            description="List the unique task types supported by enabled skills.",
            input_model=NoInput,
            output_model=TaskTypeList,
            handler=_list_task_types,
            source="core",
        ),
    ]
