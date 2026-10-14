"""Explicit allowlist of executable tool plugins.

Only plugins listed here can be enabled (via `SKILLS_MCP_ENABLED_PLUGINS`). Nothing is
imported dynamically from configuration; adding a plugin is a code change + deployment.
"""

from __future__ import annotations

from collections.abc import Callable

from app.tools.base import ToolDefinition
from app.tools.plugins import analyze_api_spec

PLUGIN_ALLOWLIST: dict[str, Callable[[], ToolDefinition]] = {
    "analyze_api_spec": analyze_api_spec.tool,
}
