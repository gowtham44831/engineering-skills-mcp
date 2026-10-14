"""REST endpoints backed by the same SkillRegistry and ToolRegistry as the MCP server."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query, Request, Security
from fastapi.security import HTTPBearer

from app.models import (
    SKILL_ID_PATTERN,
    ErrorResponse,
    SkillContent,
    SkillList,
    SkillMetadata,
    TaskTypeList,
    ToolInfo,
    ToolList,
)
from app.skill_registry import SkillRegistry
from app.tools.registry import ToolRegistry

# Enforcement happens in BearerAuthMiddleware; this dependency documents the scheme in OpenAPI.
bearer_scheme = HTTPBearer(auto_error=False, description="Static bearer token (SKILLS_MCP_AUTH_TOKEN).")

router = APIRouter(
    prefix="/api",
    dependencies=[Security(bearer_scheme)],
    responses={401: {"model": ErrorResponse, "description": "Missing or invalid bearer token"}},
)

SkillIdPath = Annotated[str, Path(pattern=SKILL_ID_PATTERN, description="Skill ID")]
_SKILL_ERRORS = {
    403: {"model": ErrorResponse, "description": "Skill is disabled"},
    404: {"model": ErrorResponse, "description": "Skill not found"},
}


def _skills(request: Request) -> SkillRegistry:
    return request.app.state.skill_registry


def _tools(request: Request) -> ToolRegistry:
    return request.app.state.tool_registry


@router.get("/skills", response_model=SkillList, tags=["skills"])
def list_skills(
    request: Request,
    tag: Annotated[list[str] | None, Query(description="Filter: skill must have all given tags")] = None,
    task_type: Annotated[str | None, Query(description="Filter by task type")] = None,
) -> SkillList:
    return _skills(request).list_skills(tags=tag, task_type=task_type)


@router.get("/skills/{skill_id}", response_model=SkillMetadata, responses=_SKILL_ERRORS, tags=["skills"])
def get_skill_metadata(request: Request, skill_id: SkillIdPath) -> SkillMetadata:
    return _skills(request).get_metadata(skill_id)


@router.get(
    "/skills/{skill_id}/content", response_model=SkillContent, responses=_SKILL_ERRORS, tags=["skills"]
)
def get_skill_content(request: Request, skill_id: SkillIdPath) -> SkillContent:
    return _skills(request).get_skill(skill_id)


@router.get("/task-types", response_model=TaskTypeList, tags=["skills"])
def list_task_types(request: Request) -> TaskTypeList:
    return _skills(request).list_task_types()


@router.get("/tools", response_model=ToolList, tags=["tools"])
def list_tools(request: Request) -> ToolList:
    tools = [
        ToolInfo(name=t.name, description=t.description, source=t.source, input_schema=t.input_schema())
        for t in _tools(request).list()
    ]
    return ToolList(tools=tools, count=len(tools))
