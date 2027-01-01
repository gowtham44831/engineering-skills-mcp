"""MCP tests over real Streamable HTTP against a running uvicorn server."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError
from pydantic import BaseModel

from app.config import Settings
from app.skill_registry import SkillRegistry
from app.tools import DuplicateToolError, ToolDefinition, UnknownPluginError, build_tool_registry
from app.tools.plugins.analyze_api_spec import analyze
from tests.conftest import AUTH, TOKEN, LiveServer
from tests.test_registry import NEW_SKILL_YAML, set_enabled

pytestmark = pytest.mark.anyio

CORE_TOOLS = {
    "list_skills",
    "search_skills",
    "select_skills",
    "get_skill",
    "get_skill_metadata",
    "list_task_types",
}

PETSTORE = {
    "openapi": "3.0.3",
    "info": {"title": "Petstore", "version": "1.2.0"},
    "paths": {
        "/pets": {
            "get": {"operationId": "listPets"},
            "post": {"summary": "create without id"},
            "parameters": [],
        },
        "/pets/{id}": {
            "get": {"operationId": "getPet"},
            "delete": {"operationId": "listPets"},
            "x-internal": True,
        },
        "/health": {"head": {}},
    },
}


@asynccontextmanager
async def mcp_client(base_url: str, token: str | None = TOKEN, mode: str = "auto") -> AsyncIterator[Client]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
        transport = streamable_http_client(f"{base_url}/mcp", http_client=http)
        async with Client(transport, mode=mode) as client:  # type: ignore[arg-type]
            yield client


async def call(client: Client, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    result = await client.call_tool(name, args or {})
    assert not result.is_error, result.content
    assert json.loads(result.content[0].text) == result.structured_content
    return result.structured_content


# ------------------------------------------------------------- MCP over HTTP


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_tool_discovery(live_server: LiveServer, mode: str) -> None:
    async with mcp_client(live_server.base_url, mode=mode) as client:
        assert client.server_info is None or client.server_info.name == "engineering-skills-mcp"
        tools = {t.name: t for t in (await client.list_tools()).tools}
    assert set(tools) == CORE_TOOLS | {"analyze_api_spec"}
    assert tools["get_skill"].input_schema["required"] == ["skill_id"]
    assert tools["search_skills"].input_schema["properties"]["query"]["type"] == "string"
    assert tools["get_skill"].output_schema is not None
    assert tools["list_skills"].annotations.read_only_hint is True


async def test_core_tool_invocation(live_server: LiveServer) -> None:
    async with mcp_client(live_server.base_url) as client:
        listed = await call(client, "list_skills")
        assert {s["id"] for s in listed["skills"]} == {
            "spring-boot",
            "karate",
            "architecture-review",
            "sdd-prerequisites",
            "functional-graph",
            "sdd-impact-plan",
            "sdd-specify",
            "sdd-plan",
            "sdd-tasks",
        }

        filtered = await call(client, "list_skills", {"tags": ["testing"], "task_type": "api_regression"})
        assert [s["id"] for s in filtered["skills"]] == ["karate"]

        found = await call(client, "search_skills", {"query": "spring java"})
        assert found["results"][0]["id"] == "spring-boot"

        selected = await call(client, "select_skills", {"task_type": "code_review", "keywords": ["java"]})
        assert selected["skills"][0]["id"] == "spring-boot"
        assert "code_review" in selected["skills"][0]["explanation"]

        skill = await call(client, "get_skill", {"skill_id": "architecture-review"})
        assert skill["content"].startswith("# Architecture Review")
        assert skill["version"] == "1.0.0"

        meta = await call(client, "get_skill_metadata", {"skill_id": "karate"})
        assert meta["name"] == "Karate API Testing" and "content" not in meta

        task_types = await call(client, "list_task_types")
        assert task_types["task_types"] == [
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


async def test_tool_errors_are_reported(live_server: LiveServer, skills_dir: Path) -> None:
    set_enabled(skills_dir, "karate", False)
    async with mcp_client(live_server.base_url) as client:
        missing = await client.call_tool("get_skill", {"skill_id": "nope"})
        assert missing.is_error and "not found" in missing.content[0].text

        disabled = await client.call_tool("get_skill", {"skill_id": "karate"})
        assert disabled.is_error and "disabled" in disabled.content[0].text

        invalid = await client.call_tool("get_skill", {"skill_id": "../../etc/passwd"})
        assert invalid.is_error and "invalid arguments" in invalid.content[0].text

        extra = await client.call_tool("list_task_types", {"unexpected": 1})
        assert extra.is_error and "unexpected" in extra.content[0].text

        with pytest.raises(MCPError, match="Unknown tool"):
            await client.call_tool("rm_rf", {})


async def test_hot_reload_over_mcp(live_server: LiveServer, skills_dir: Path) -> None:
    async with mcp_client(live_server.base_url) as client:
        (skills_dir / "karate" / "SKILL.md").write_text("# Karate edited\n")
        assert (await call(client, "get_skill", {"skill_id": "karate"}))["content"] == "# Karate edited\n"

        (skills_dir / "python-fastapi").mkdir()
        (skills_dir / "python-fastapi" / "SKILL.md").write_text("# FastAPI Services\n")
        with (skills_dir / "registry.yaml").open("a") as fh:
            fh.write(NEW_SKILL_YAML)
        selected = await call(client, "select_skills", {"task_type": "backend_implementation"})
        assert {"python-fastapi", "spring-boot"} <= {s["id"] for s in selected["skills"]}
        assert (await call(client, "get_skill", {"skill_id": "python-fastapi"}))["version"] == "0.1.0"


async def test_plugin_invocation_over_mcp(live_server: LiveServer) -> None:
    async with mcp_client(live_server.base_url) as client:
        summary = await call(client, "analyze_api_spec", {"spec": PETSTORE})
        as_string = await call(client, "analyze_api_spec", {"spec": json.dumps(PETSTORE)})
        bad = await client.call_tool("analyze_api_spec", {"spec": "{not json"})
        not_openapi = await client.call_tool("analyze_api_spec", {"spec": {"paths": {}}})
    assert summary == as_string
    assert summary["title"] == "Petstore"
    assert summary["endpoint_count"] == 3
    assert summary["operation_count"] == 5
    assert summary["method_counts"] == {"DELETE": 1, "GET": 2, "HEAD": 1, "POST": 1}
    assert summary["missing_operation_ids"] == [
        {"method": "HEAD", "path": "/health"},
        {"method": "POST", "path": "/pets"},
    ]
    assert summary["duplicate_operation_ids"] == ["listPets"]
    assert bad.is_error and "not valid JSON" in bad.content[0].text
    assert not_openapi.is_error and "'openapi'" in not_openapi.content[0].text


async def test_mcp_requires_auth(live_server: LiveServer) -> None:
    async with httpx.AsyncClient() as http:
        response = await http.post(
            f"{live_server.base_url}/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Accept": "application/json, text/event-stream"},
        )
    assert response.status_code == 401

    with pytest.raises(Exception):  # noqa: B017 - transport surfaces the 401 as an error
        async with mcp_client(live_server.base_url, token="wrong-token-0123456789") as client:
            await client.list_tools()


async def test_mcp_path_has_no_redirect_or_double_prefix(live_server: LiveServer) -> None:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "raw", "version": "0"},
        },
    }
    headers = {**AUTH, "Accept": "application/json, text/event-stream"}
    async with httpx.AsyncClient(follow_redirects=False) as http:
        ok = await http.post(f"{live_server.base_url}/mcp", json=payload, headers=headers)
        double = await http.post(f"{live_server.base_url}/mcp/mcp", json=payload, headers=headers)
    assert ok.status_code == 200
    assert ok.json()["result"]["serverInfo"]["name"] == "engineering-skills-mcp"
    assert double.status_code == 404


async def test_dns_rebinding_protection_rejects_foreign_host(live_server: LiveServer) -> None:
    async with httpx.AsyncClient() as http:
        response = await http.post(
            f"{live_server.base_url}/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={**AUTH, "Host": "evil.example.com", "Accept": "application/json, text/event-stream"},
        )
    assert response.status_code == 421


async def test_plugins_can_be_disabled(
    make_settings: Callable[..., Settings], make_live_server: Callable[[Settings], LiveServer]
) -> None:
    with make_live_server(make_settings(enabled_plugins=[])) as server:
        async with mcp_client(server.base_url) as client:
            names = {t.name for t in (await client.list_tools()).tools}
    assert names == CORE_TOOLS


# ------------------------------------------------------- plugin registration


class _EchoInput(BaseModel):
    text: str


def _echo_tool(name: str = "echo_text", source: str = "plugin") -> ToolDefinition:
    return ToolDefinition(
        name=name,
        description="Echo text",
        input_model=_EchoInput,
        handler=lambda args, _ctx: {"text": args.text},
        source=source,  # type: ignore[arg-type]
    )


def _registry(settings: Settings, **kwargs: Any):
    return build_tool_registry(settings, SkillRegistry(settings.skills_dir), **kwargs)


def test_plugin_allowlist_registration(make_settings: Callable[..., Settings]) -> None:
    allowlist = {"echo_text": _echo_tool}
    registry = _registry(make_settings(enabled_plugins=["echo_text"]), allowlist=allowlist)
    assert "echo_text" in registry and "analyze_api_spec" not in registry
    assert registry.call_sync("echo_text", {"text": "hi"}) == {"text": "hi"}


def test_unknown_plugin_rejected(make_settings: Callable[..., Settings]) -> None:
    with pytest.raises(UnknownPluginError, match="not in the allowlist"):
        _registry(make_settings(enabled_plugins=["os_shell"]))


def test_duplicate_tool_names_rejected(make_settings: Callable[..., Settings]) -> None:
    registry = _registry(make_settings())
    with pytest.raises(DuplicateToolError):
        registry.register(_echo_tool(name="get_skill"))
    registry.register(_echo_tool())
    with pytest.raises(DuplicateToolError):
        registry.register(_echo_tool())

    with pytest.raises(DuplicateToolError):
        _registry(
            make_settings(enabled_plugins=["list_skills"]),
            allowlist={"list_skills": lambda: _echo_tool(name="list_skills")},
        )


def test_plugin_must_match_name_and_source(make_settings: Callable[..., Settings]) -> None:
    with pytest.raises(ValueError, match="same name"):
        _registry(make_settings(enabled_plugins=["a_tool"]), allowlist={"a_tool": _echo_tool})
    with pytest.raises(ValueError, match="source='plugin'"):
        _registry(
            make_settings(enabled_plugins=["echo_text"]),
            allowlist={"echo_text": lambda: _echo_tool(source="core")},
        )


def test_invalid_tool_name_rejected(make_settings: Callable[..., Settings]) -> None:
    registry = _registry(make_settings())
    with pytest.raises(ValueError, match="invalid tool name"):
        registry.register(_echo_tool(name="Bad-Name"))


def test_plugin_input_validation(make_settings: Callable[..., Settings]) -> None:
    from app.tools import ToolInputError

    registry = _registry(make_settings())
    with pytest.raises(ToolInputError, match="spec"):
        registry.call_sync("analyze_api_spec", {})
    with pytest.raises(ToolInputError):
        registry.call_sync("analyze_api_spec", {"spec": 42})


def test_analyze_is_deterministic() -> None:
    assert analyze(PETSTORE) == analyze(json.loads(json.dumps(PETSTORE)))
    swagger = analyze({"swagger": "2.0", "paths": {"/a": {"get": {"operationId": "a"}}}})
    assert swagger.missing_operation_ids == [] and swagger.spec_version == "2.0"


# ------------------------------------------------- skills as MCP prompts


PROMPT_IDS = {
    "spring-boot",
    "karate",
    "architecture-review",
    "sdd-prerequisites",
    "functional-graph",
    "sdd-impact-plan",
    "sdd-specify",
    "sdd-plan",
    "sdd-tasks",
}


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_prompts_list(live_server: LiveServer, mode: str) -> None:
    async with mcp_client(live_server.base_url, mode=mode) as client:
        prompts = {p.name: p for p in (await client.list_prompts()).prompts}
    assert set(prompts) == PROMPT_IDS
    prompt = prompts["sdd-impact-plan"]
    assert prompt.title == "SDD Impact Plan"
    assert "Jira" in prompt.description
    assert [(a.name, a.required) for a in prompt.arguments] == [("request", False)]


async def test_get_prompt_without_request(live_server: LiveServer) -> None:
    async with mcp_client(live_server.base_url) as client:
        result = await client.get_prompt("spring-boot")
    assert result.description == "Standards for Spring Boot services"
    assert len(result.messages) == 1
    message = result.messages[0]
    assert message.role == "user"
    assert message.content.text.startswith("# Spring Boot Engineering")
    assert "## Request" not in message.content.text


async def test_get_prompt_with_request(live_server: LiveServer) -> None:
    async with mcp_client(live_server.base_url) as client:
        result = await client.get_prompt("sdd-impact-plan", {"request": "PAY-1234 add refunds"})
    text = result.messages[0].content.text
    assert text.startswith("# SDD Impact Plan")
    assert text.endswith("## Request\n\nPAY-1234 add refunds\n")


async def test_get_prompt_unknown_and_disabled(live_server: LiveServer, skills_dir: Path) -> None:
    set_enabled(skills_dir, "karate", False)
    async with mcp_client(live_server.base_url) as client:
        prompts = {p.name for p in (await client.list_prompts()).prompts}
        assert "karate" not in prompts
        with pytest.raises(MCPError, match="Unknown prompt"):
            await client.get_prompt("nope")
        with pytest.raises(MCPError, match="disabled"):
            await client.get_prompt("karate")
        with pytest.raises(MCPError, match="Unknown prompt argument"):
            await client.get_prompt("karate", {"bogus": "x"})


async def test_new_skill_appears_as_prompt(live_server: LiveServer, skills_dir: Path) -> None:
    (skills_dir / "python-fastapi").mkdir()
    (skills_dir / "python-fastapi" / "SKILL.md").write_text("# FastAPI Services\n")
    with (skills_dir / "registry.yaml").open("a") as fh:
        fh.write(NEW_SKILL_YAML)
    async with mcp_client(live_server.base_url) as client:
        prompts = {p.name for p in (await client.list_prompts()).prompts}
        assert "python-fastapi" in prompts
        result = await client.get_prompt("python-fastapi")
    assert result.messages[0].content.text == "# FastAPI Services\n"
