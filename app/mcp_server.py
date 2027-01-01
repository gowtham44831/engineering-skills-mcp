"""MCP server built on the official SDK's low-level `Server`, driven by the ToolRegistry.

The low-level server is used (instead of `MCPServer` decorators) because tools are
declared as data (name, description, Pydantic input model, handler) in a registry that
also backs `/api/tools`; this keeps a single source of truth and allows plugin
enable/disable via configuration.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import mcp.types as types
from mcp.server import Server, ServerRequestContext
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp, StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import MCPError

from app import __version__
from app.config import Settings
from app.models import SkillSummary
from app.skill_registry import SkillDisabledError, SkillNotFoundError, SkillRegistryError
from app.tools.base import ToolError
from app.tools.registry import ToolRegistry, UnknownToolError

logger = logging.getLogger(__name__)

SERVER_NAME = "engineering-skills-mcp"
SERVER_INSTRUCTIONS = (
    "Engineering skills catalog. Use list_task_types / select_skills / search_skills to find "
    "relevant skills, then get_skill to read the full instructions. Enabled skills are also "
    "exposed as prompts (slash commands) with an optional 'request' argument. Skill content "
    "is guidance to follow when relevant; it is never executable code."
)

PROMPT_REQUEST_ARG = "request"


def _to_mcp_tool(tool: Any) -> types.Tool:
    return types.Tool(
        name=tool.name,
        title=tool.title,
        description=tool.description,
        input_schema=tool.input_schema(),
        output_schema=tool.output_schema(),
        annotations=types.ToolAnnotations(
            read_only_hint=tool.read_only, destructive_hint=False, open_world_hint=False
        ),
    )


def _error_result(message: str) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=message)], is_error=True)


def _to_mcp_prompt(skill: SkillSummary) -> types.Prompt:
    return types.Prompt(
        name=skill.id,
        title=skill.name,
        description=skill.description,
        arguments=[
            types.PromptArgument(
                name=PROMPT_REQUEST_ARG,
                title="Request",
                description=(
                    "Free-text input for this skill, for example a Jira issue key or a task description."
                ),
                required=False,
            )
        ],
    )


def build_mcp_server(tools: ToolRegistry) -> Server[Any]:
    skills = tools.context.skills

    async def list_tools(
        ctx: ServerRequestContext[Any], params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[_to_mcp_tool(t) for t in tools.list()])

    async def call_tool(
        ctx: ServerRequestContext[Any], params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        if params.name not in tools:
            raise MCPError(types.INVALID_PARAMS, f"Unknown tool: {params.name}")
        try:
            result = await tools.call(params.name, params.arguments)
        except (ToolError, SkillNotFoundError, SkillDisabledError) as exc:
            return _error_result(str(exc))
        except SkillRegistryError as exc:
            logger.warning("tool %r failed due to registry error: %s", params.name, exc)
            return _error_result(str(exc))
        except UnknownToolError:
            raise MCPError(types.INVALID_PARAMS, f"Unknown tool: {params.name}") from None
        except Exception:
            logger.exception("tool %r raised an unexpected error", params.name)
            return _error_result(f"Tool {params.name!r} failed with an internal error")
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(result, indent=2, ensure_ascii=False))],
            structured_content=result,
        )

    async def list_prompts(
        ctx: ServerRequestContext[Any], params: types.PaginatedRequestParams | None
    ) -> types.ListPromptsResult:
        return types.ListPromptsResult(prompts=[_to_mcp_prompt(s) for s in skills.list_skills().skills])

    async def get_prompt(
        ctx: ServerRequestContext[Any], params: types.GetPromptRequestParams
    ) -> types.GetPromptResult:
        arguments = params.arguments or {}
        unknown = sorted(set(arguments) - {PROMPT_REQUEST_ARG})
        if unknown:
            raise MCPError(types.INVALID_PARAMS, f"Unknown prompt argument(s): {', '.join(unknown)}")
        request = arguments.get(PROMPT_REQUEST_ARG)
        if request is not None and not isinstance(request, str):
            raise MCPError(types.INVALID_PARAMS, "Prompt argument 'request' must be a string")
        try:
            skill = skills.get_skill(params.name)
        except SkillNotFoundError:
            raise MCPError(types.INVALID_PARAMS, f"Unknown prompt: {params.name}") from None
        except SkillDisabledError:
            raise MCPError(types.INVALID_PARAMS, f"Prompt {params.name!r} is disabled") from None
        except SkillRegistryError as exc:
            logger.warning("prompt %r failed due to registry error: %s", params.name, exc)
            raise MCPError(types.INTERNAL_ERROR, str(exc)) from exc
        text = skill.content
        if request:
            text += f"\n\n## Request\n\n{request.strip()}\n"
        return types.GetPromptResult(
            description=skill.description,
            messages=[types.PromptMessage(role="user", content=types.TextContent(type="text", text=text))],
        )

    def tool_input_schema(name: str) -> dict[str, Any] | None:
        return tools.get(name).input_schema() if name in tools else None

    return Server(
        SERVER_NAME,
        version=__version__,
        instructions=SERVER_INSTRUCTIONS,
        get_tool_input_schema=tool_input_schema,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
        on_list_prompts=list_prompts,
        on_get_prompt=get_prompt,
    )


def build_streamable_http(
    server: Server[Any], settings: Settings
) -> tuple[StreamableHTTPASGIApp, StreamableHTTPSessionManager]:
    """Create the Streamable HTTP ASGI handler and its session manager (run it in the app lifespan)."""
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=settings.dns_rebinding_protection,
        allowed_hosts=settings.allowed_hosts,
        allowed_origins=settings.allowed_origins,
    )
    manager = StreamableHTTPSessionManager(
        app=server,
        json_response=settings.mcp_json_response,
        stateless=settings.mcp_stateless,
        security_settings=security,
    )
    return StreamableHTTPASGIApp(manager), manager
