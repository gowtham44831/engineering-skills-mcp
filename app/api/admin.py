"""Admin REST endpoints for creating, updating, and deleting skills.

Mounted only when `settings.admin_enabled` is true (see app/main.py). Protected by the same
bearer-token middleware as the read-only API; enforcement happens in BearerAuthMiddleware.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Request, Response, Security, status
from fastapi.security import HTTPBearer

from app.models import (
    SKILL_ID_PATTERN,
    AdminSkillList,
    ErrorResponse,
    SkillContent,
    SkillCreate,
    SkillInput,
    SkillMetadata,
)
from app.skill_registry import SkillRegistry

bearer_scheme = HTTPBearer(auto_error=False, description="Static bearer token (SKILLS_MCP_AUTH_TOKEN).")

router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Security(bearer_scheme)],
    responses={401: {"model": ErrorResponse, "description": "Missing or invalid bearer token"}},
)

SkillIdPath = Annotated[str, Path(pattern=SKILL_ID_PATTERN, description="Skill ID")]
_NOT_FOUND = {404: {"model": ErrorResponse, "description": "Skill not found"}}


def _skills(request: Request) -> SkillRegistry:
    return request.app.state.skill_registry


@router.get("/skills", response_model=AdminSkillList)
def list_skills(request: Request) -> AdminSkillList:
    """List every skill, including disabled ones."""
    return _skills(request).list_all()


@router.get("/skills/{skill_id}", response_model=SkillContent, responses=_NOT_FOUND)
def get_skill(request: Request, skill_id: SkillIdPath) -> SkillContent:
    """Fetch a skill's metadata and content, including disabled skills."""
    return _skills(request).get_any(skill_id)


@router.post(
    "/skills",
    response_model=SkillMetadata,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse, "description": "Skill already exists"}},
)
def create_skill(request: Request, body: SkillCreate) -> SkillMetadata:
    data = SkillInput(**body.model_dump(exclude={"id"}))
    return _skills(request).create_skill(body.id, data)


@router.put("/skills/{skill_id}", response_model=SkillMetadata, responses=_NOT_FOUND)
def update_skill(request: Request, skill_id: SkillIdPath, body: SkillInput) -> SkillMetadata:
    return _skills(request).update_skill(skill_id, body)


@router.delete("/skills/{skill_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_NOT_FOUND)
def delete_skill(request: Request, skill_id: SkillIdPath) -> Response:
    _skills(request).delete_skill(skill_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
