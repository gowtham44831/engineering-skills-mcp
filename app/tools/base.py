"""Tool contract shared by core skill tools and executable plugins."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel

if TYPE_CHECKING:
    from app.config import Settings
    from app.skill_registry import SkillRegistry

ToolSource = Literal["core", "plugin"]

TOOL_NAME_PATTERN = r"^[a-z][a-z0-9_]{0,63}$"


class ToolError(Exception):
    """A tool failed in an expected way; the message is safe to return to the caller."""


class ToolInputError(ToolError):
    """Tool arguments failed validation."""


@dataclass(frozen=True)
class ToolContext:
    """Services available to tool handlers. Deliberately excludes filesystem and shell access."""

    skills: SkillRegistry
    settings: Settings


ToolHandler = Callable[[Any, ToolContext], BaseModel | dict[str, Any]]


@dataclass(frozen=True)
class ToolDefinition:
    """Declarative description of an MCP tool.

    Attributes:
        name: Unique tool name (lowercase snake_case).
        description: Human/LLM-readable description shown in tool discovery.
        input_model: Pydantic model that defines and validates the input schema.
        handler: Synchronous callable `(validated_input, context) -> BaseModel | dict`.
            Handlers run in a worker thread and must not perform shell execution.
        output_model: Optional Pydantic model advertised as the tool's output schema.
        read_only: Whether the tool has no side effects (advertised as an MCP annotation).
        source: "core" for built-in skill tools, "plugin" for optional executable tools.
    """

    name: str
    description: str
    input_model: type[BaseModel]
    handler: ToolHandler
    output_model: type[BaseModel] | None = None
    read_only: bool = True
    source: ToolSource = "plugin"
    title: str | None = field(default=None)

    def input_schema(self) -> dict[str, Any]:
        schema = self.input_model.model_json_schema()
        schema.setdefault("type", "object")
        schema.setdefault("properties", {})
        return schema

    def output_schema(self) -> dict[str, Any] | None:
        return self.output_model.model_json_schema() if self.output_model else None
