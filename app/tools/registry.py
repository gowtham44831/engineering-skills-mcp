"""Tool registry: one source of truth for MCP tool discovery, invocation, and `/api/tools`."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

import anyio
from pydantic import BaseModel, ValidationError

from app.tools.base import TOOL_NAME_PATTERN, ToolContext, ToolDefinition, ToolInputError

_NAME_RE = re.compile(TOOL_NAME_PATTERN)


class DuplicateToolError(ValueError):
    """A tool with the same name is already registered."""


class UnknownToolError(KeyError):
    """No tool with the requested name is registered."""


class UnknownPluginError(ValueError):
    """A configured plugin is not in the allowlist."""


class ToolRegistry:
    def __init__(self, context: ToolContext):
        self._context = context
        self._tools: dict[str, ToolDefinition] = {}

    @property
    def context(self) -> ToolContext:
        return self._context

    def register(self, tool: ToolDefinition) -> None:
        if not _NAME_RE.fullmatch(tool.name):
            raise ValueError(f"invalid tool name {tool.name!r}; must match {TOOL_NAME_PATTERN}")
        if tool.name in self._tools:
            raise DuplicateToolError(f"tool {tool.name!r} is already registered")
        if not (isinstance(tool.input_model, type) and issubclass(tool.input_model, BaseModel)):
            raise TypeError(f"tool {tool.name!r} input_model must be a pydantic BaseModel subclass")
        self._tools[tool.name] = tool

    def register_all(self, tools: Iterable[ToolDefinition]) -> None:
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> ToolDefinition:
        try:
            return self._tools[name]
        except KeyError:
            raise UnknownToolError(name) from None

    def list(self) -> list[ToolDefinition]:
        return list(self._tools.values())

    def __contains__(self, name: object) -> bool:
        return name in self._tools

    def validate_arguments(self, name: str, arguments: dict[str, Any] | None) -> BaseModel:
        tool = self.get(name)
        try:
            return tool.input_model.model_validate(arguments or {})
        except ValidationError as exc:
            details = "; ".join(
                f"{'.'.join(str(p) for p in err['loc']) or '<root>'}: {err['msg']}" for err in exc.errors()
            )
            raise ToolInputError(f"invalid arguments for {name!r}: {details}") from exc

    def call_sync(self, name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
        tool = self.get(name)
        validated = self.validate_arguments(name, arguments)
        result = tool.handler(validated, self._context)
        if isinstance(result, BaseModel):
            return result.model_dump(mode="json")
        return result

    async def call(self, name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
        return await anyio.to_thread.run_sync(self.call_sync, name, arguments)
