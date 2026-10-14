"""Tool registration: core skill tools plus allowlisted, config-enabled plugins."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from app.config import Settings
from app.skill_registry import SkillRegistry
from app.tools.base import ToolContext, ToolDefinition, ToolError, ToolInputError
from app.tools.core import core_tools
from app.tools.plugins import PLUGIN_ALLOWLIST
from app.tools.registry import DuplicateToolError, ToolRegistry, UnknownPluginError, UnknownToolError

__all__ = [
    "DuplicateToolError",
    "ToolContext",
    "ToolDefinition",
    "ToolError",
    "ToolInputError",
    "ToolRegistry",
    "UnknownPluginError",
    "UnknownToolError",
    "build_tool_registry",
]


def build_tool_registry(
    settings: Settings,
    skills: SkillRegistry,
    allowlist: Mapping[str, Callable[[], ToolDefinition]] = PLUGIN_ALLOWLIST,
) -> ToolRegistry:
    registry = ToolRegistry(ToolContext(skills=skills, settings=settings))
    registry.register_all(core_tools())
    for plugin_name in settings.enabled_plugins:
        factory = allowlist.get(plugin_name)
        if factory is None:
            raise UnknownPluginError(
                f"plugin {plugin_name!r} is not in the allowlist; known plugins: {sorted(allowlist)}"
            )
        tool = factory()
        if tool.source != "plugin":
            raise ValueError(f"plugin {plugin_name!r} must declare source='plugin'")
        if tool.name != plugin_name:
            raise ValueError(
                f"plugin {plugin_name!r} must define a tool with the same name, got {tool.name!r}"
            )
        registry.register(tool)
    return registry
