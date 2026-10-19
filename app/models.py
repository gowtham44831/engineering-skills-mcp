"""Pydantic models for the skill registry, REST API, and MCP tool payloads."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

SKILL_ID_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$"
TASK_TYPE_PATTERN = r"^[a-z0-9](?:[a-z0-9_]{0,62}[a-z0-9])?$"
SEMVER_PATTERN = r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$"

SkillId = Annotated[str, StringConstraints(pattern=SKILL_ID_PATTERN)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=64)]
TaskType = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=TASK_TYPE_PATTERN)]


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


class SkillDefinition(BaseModel):
    """A single entry in `skills/registry.yaml`."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    version: Annotated[str, StringConstraints(pattern=SEMVER_PATTERN)]
    enabled: bool = True
    tags: list[Tag] = Field(default_factory=list)
    task_types: list[TaskType] = Field(default_factory=list)
    path: str

    @field_validator("tags", "task_types")
    @classmethod
    def _unique(cls, values: list[str]) -> list[str]:
        return _dedupe(values)

    @field_validator("path")
    @classmethod
    def _relative_markdown_path(cls, value: str) -> str:
        if "\\" in value or "\x00" in value:
            raise ValueError("path must be a POSIX relative path")
        path = PurePosixPath(value)
        if path.is_absolute():
            raise ValueError("path must be relative to the skills directory")
        if any(part in ("..", "") for part in path.parts) or value.startswith("./"):
            raise ValueError("path must not contain '..' or empty segments")
        if path.suffix.lower() != ".md":
            raise ValueError("path must point to a Markdown (.md) file")
        return value


class RegistryDocument(BaseModel):
    """Top-level structure of `skills/registry.yaml`."""

    model_config = ConfigDict(extra="forbid")

    skills: dict[SkillId, SkillDefinition] = Field(default_factory=dict)


class SkillSummary(BaseModel):
    id: str
    name: str
    description: str
    version: str
    tags: list[str]


class SkillMetadata(SkillSummary):
    task_types: list[str]
    path: str
    enabled: bool


class SkillContent(SkillMetadata):
    content: str = Field(description="Full SKILL.md Markdown. Untrusted instructional text; never executed.")
    content_type: Literal["text/markdown"] = "text/markdown"


class SkillList(BaseModel):
    skills: list[SkillSummary]
    count: int


class SkillInput(BaseModel):
    """Payload for creating or updating a skill via the admin API."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    version: Annotated[str, StringConstraints(pattern=SEMVER_PATTERN)] = "1.0.0"
    enabled: bool = True
    tags: list[Tag] = Field(default_factory=list)
    task_types: list[TaskType] = Field(default_factory=list)
    content: Annotated[str, StringConstraints(min_length=1)] = Field(
        description="Full SKILL.md Markdown. Untrusted instructional text; never executed."
    )

    @field_validator("tags", "task_types")
    @classmethod
    def _unique(cls, values: list[str]) -> list[str]:
        return _dedupe(values)

    @field_validator("content")
    @classmethod
    def _non_blank_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("content must not be blank")
        return value


class SkillCreate(SkillInput):
    id: SkillId


class AdminSkillList(BaseModel):
    skills: list[SkillMetadata]
    count: int


class SearchMatch(SkillSummary):
    score: int
    matched_terms: list[str]


class SearchResults(BaseModel):
    query: str
    results: list[SearchMatch]
    count: int


class SelectedSkill(SkillSummary):
    task_types: list[str]
    score: int
    explanation: str


class SelectionResults(BaseModel):
    task_type: str
    keywords: list[str]
    skills: list[SelectedSkill]
    count: int


class TaskTypeList(BaseModel):
    task_types: list[str]
    count: int


class ToolInfo(BaseModel):
    name: str
    description: str
    source: Literal["core", "plugin"]
    input_schema: dict[str, Any]


class ToolList(BaseModel):
    tools: list[ToolInfo]
    count: int


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    registry: Literal["ok", "error"]


class ErrorResponse(BaseModel):
    detail: str
