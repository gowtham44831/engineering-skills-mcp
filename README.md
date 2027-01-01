# engineering-skills-mcp

A configurable FastAPI + MCP server that serves reusable **engineering skills** (Markdown
instructions) and **extensible executable tools** to AI coding agents such as Devin, Codex, and
Claude — over REST and MCP **Streamable HTTP**.

- Add a skill by writing a `SKILL.md` and adding a YAML entry — no code, no restart.
- Edit skill instructions live; changes appear on the next request.
- Discover, search, select, and retrieve skills through MCP tools or REST.
- Add executable tools as allowlisted Python plugins.
- Bearer-token auth, DNS-rebinding protection, non-root Docker image.

## Contents

1. [Architecture](#architecture)
2. [Quick start (local)](#quick-start-local)
3. [REST API](#rest-api)
4. [MCP endpoint and clients](#mcp-endpoint-and-clients)
5. [Configuring Devin](#configuring-devin)
6. [Managing skills](#managing-skills)
7. [Using the SDD and performance skills](#using-the-sdd-and-performance-skills)
8. [Adding an executable tool plugin](#adding-an-executable-tool-plugin)
9. [Authentication and security](#authentication-and-security)
10. [Configuration reference](#configuration-reference)
11. [Docker](#docker)
12. [Production deployment behind HTTPS](#production-deployment-behind-https)
13. [Testing](#testing)
14. [Troubleshooting](#troubleshooting)
15. [Design notes and limitations](#design-notes-and-limitations)

## Architecture

```
                 ┌──────────────────────── FastAPI app (app/main.py) ────────────────────────┐
 HTTP request ──►│ BearerAuthMiddleware (default-deny, public: /health, /docs, /openapi.json) │
                 │   ├── GET /health                                                         │
                 │   ├── /api/*  (app/api/skills.py) ─────────────┐                          │
                 │   └── /mcp    MCP Streamable HTTP (SDK) ──┐    │                          │
                 │        app/mcp_server.py (low-level       │    │                          │
                 │        mcp.server.Server)                 ▼    │                          │
                 │                         ToolRegistry (app/tools/registry.py)              │
                 │                          ├── core skill tools (app/tools/core.py)         │
                 │                          └── allowlisted plugins (app/tools/plugins/)     │
                 │                                   │            │                          │
                 │                                   ▼            ▼                          │
                 │                       SkillRegistry (app/skill_registry.py)               │
                 └───────────────────────────────────┼───────────────────────────────────────┘
                                                     ▼  read on every request
                                   skills/registry.yaml + skills/<id>/SKILL.md
```

| Module | Responsibility |
| --- | --- |
| `app/config.py` | `Settings` from `SKILLS_MCP_*` env vars (pydantic-settings); auth safety checks. |
| `app/models.py` | Pydantic models for the registry file, REST responses, and tool payloads. |
| `app/skill_registry.py` | Loads/validates YAML, reads Markdown safely, search/select logic. |
| `app/tools/base.py` | `ToolDefinition` contract (name, description, input model, handler). |
| `app/tools/registry.py` | Tool registration (duplicate checks), argument validation, invocation. |
| `app/tools/core.py` | The six core skill tools. |
| `app/tools/plugins/` | Explicit plugin allowlist + the `analyze_api_spec` example plugin. |
| `app/mcp_server.py` | Adapts the ToolRegistry to the MCP SDK; builds the Streamable HTTP handler. |
| `app/api/skills.py` | REST endpoints. |
| `app/security/auth.py` | Bearer-token ASGI middleware with constant-time comparison. |

REST and MCP share one `SkillRegistry` and one `ToolRegistry`, so they always agree.

## Quick start (local)

Prerequisites: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 automatically).

```bash
cd engineering-skills-mcp
uv sync                                   # creates .venv with runtime + dev dependencies

cp .env.example .env
TOKEN=$(uv run python -c "import secrets; print(secrets.token_urlsafe(32))")
sed -i.bak "s|^SKILLS_MCP_AUTH_TOKEN=.*|SKILLS_MCP_AUTH_TOKEN=$TOKEN|" .env && rm .env.bak
echo "Your token: $TOKEN"

uv run engineering-skills-mcp             # or: uv run python -m app
```

The server listens on `http://127.0.0.1:8000` by default.

Alternative launch with uvicorn directly (useful for `--reload` during development):

```bash
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

Localhost-only development **without** a token:

```bash
SKILLS_MCP_AUTH_DISABLED=true uv run engineering-skills-mcp
```

## REST API

Interactive OpenAPI docs: <http://127.0.0.1:8000/docs> (click **Authorize** and paste the token).

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/health` | no | Liveness + registry status |
| GET | `/api/skills?tag=..&tag=..&task_type=..` | yes | List enabled skills (filters optional) |
| GET | `/api/skills/{skill_id}` | yes | Skill metadata |
| GET | `/api/skills/{skill_id}/content` | yes | Metadata + full Markdown |
| GET | `/api/task-types` | yes | Unique task types of enabled skills |
| GET | `/api/tools` | yes | Registered MCP tools (core + plugins) with input schemas |
| GET/POST/DELETE | `/mcp` | yes | MCP Streamable HTTP endpoint |

```bash
export TOKEN=...   # value of SKILLS_MCP_AUTH_TOKEN
curl -s http://127.0.0.1:8000/health
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/skills
curl -s -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:8000/api/skills?tag=java&task_type=code_review"
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/skills/karate
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/skills/karate/content
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/task-types
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/tools
```

Status codes: `401` missing/invalid token, `404` unknown skill, `403` disabled skill,
`422` malformed skill ID, `500` with a descriptive `detail` for invalid YAML or a missing `SKILL.md`.

## MCP endpoint and clients

- **URL:** `http://127.0.0.1:8000/mcp` locally, `https://<your-domain>/mcp` in production
  (exact path; no trailing slash, no redirect).
- **Transport:** Streamable HTTP (official MCP Python SDK 2.x). Supports both the modern
  `2026-07-28` protocol and handshake-era clients (`2025-11-25` and earlier).
- **Auth header:** `Authorization: Bearer <SKILLS_MCP_AUTH_TOKEN>`.

### Tools

| Tool | Input | Output |
| --- | --- | --- |
| `list_skills` | `tags?: string[]`, `task_type?: string` | IDs, names, descriptions, versions, tags |
| `search_skills` | `query: string`, `limit?: int` | Skills ranked by deterministic keyword score with matched terms |
| `select_skills` | `task_type: string`, `keywords?: string[]`, `limit?: int` | Matching skills with explanations |
| `get_skill` | `skill_id: string` | Full Markdown + metadata + version |
| `get_skill_metadata` | `skill_id: string` | Metadata only |
| `list_task_types` | — | Unique task types of enabled skills |
| `analyze_api_spec` (plugin) | `spec: object \| string` (OpenAPI JSON) | Endpoints, methods, counts, missing/duplicate operationIds |

Every result is returned as `structuredContent` and as JSON text content. Tool errors (unknown
skill, disabled skill, invalid arguments) come back as `isError: true` results so agents can
self-correct; an unknown tool name is a JSON-RPC `-32602` error.

Search scoring (per query term): tag `+5`, skill ID `+4`, name `+3`, task type `+2`,
description `+1`; ties are broken by skill ID. `select_skills` adds `+10` for a task-type match.

### Slash commands (prompts)

Every enabled skill is also exposed as an MCP **prompt**, so clients that support
prompts show the skills as slash commands as soon as the server is added — for
example `/spring-boot` or `/sdd-impact-plan PAY-1234`. No client-side
configuration is needed.

- Prompt name = skill ID; title and description come from `registry.yaml`.
- Each prompt takes one optional argument, `request`: free text such as a Jira
  key or task description. When given, it is appended to the prompt in a
  `## Request` section after the full `SKILL.md` text.
- Prompts are read from the registry on every request: new or edited skills
  appear immediately, and disabled skills are neither listed nor retrievable
  (`Unknown prompt` / `is disabled` errors).
- Whether a client surfaces prompts as slash commands depends on the client;
  the prompt content is identical to `get_skill` output either way.

### Generic client configuration (Claude Code, Cursor, Codex, VS Code, etc.)

Most clients accept a JSON block like this (key names vary slightly per client):

```json
{
  "mcpServers": {
    "engineering-skills": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer ${SKILLS_MCP_AUTH_TOKEN}" }
    }
  }
}
```

Claude Code CLI:

```bash
claude mcp add --transport http engineering-skills http://127.0.0.1:8000/mcp \
  --header "Authorization: Bearer $TOKEN"
```

Codex CLI (`~/.codex/config.toml`):

```toml
[mcp_servers.engineering-skills]
url = "http://127.0.0.1:8000/mcp"
bearer_token_env_var = "SKILLS_MCP_AUTH_TOKEN"
```

MCP Inspector: `npx @modelcontextprotocol/inspector`, choose **Streamable HTTP**, URL
`http://127.0.0.1:8000/mcp`, and add the `Authorization` header.

### Python client (official SDK)

```python
import asyncio, os
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client


async def main() -> None:
    headers = {"Authorization": f"Bearer {os.environ['TOKEN']}"}
    async with httpx2.AsyncClient(headers=headers) as http:
        async with Client(streamable_http_client("http://127.0.0.1:8000/mcp", http_client=http)) as client:
            print([t.name for t in (await client.list_tools()).tools])
            result = await client.call_tool(
                "select_skills", {"task_type": "code_review", "keywords": ["java"]}
            )
            print(result.structured_content)


asyncio.run(main())
```

### Raw JSON-RPC with curl

```bash
curl -s http://127.0.0.1:8000/mcp \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "MCP-Protocol-Version: 2025-11-25" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_skill_metadata","arguments":{"skill_id":"karate"}}}'
```

## Configuring Devin

Devin connects to remote MCP servers, so the server must be reachable over **HTTPS** from the
internet (see [Production deployment](#production-deployment-behind-https)); `localhost` on your
laptop is not reachable by Devin.

1. Deploy the server and note the URL, e.g. `https://skills.example.com/mcp`.
2. In Devin, open **Settings → MCP Marketplace → Add your own** (custom MCP server).
3. Choose the **HTTP / Streamable HTTP** transport and enter the server URL `https://skills.example.com/mcp`.
4. Add a header `Authorization` with value `Bearer <your token>` (store the token as a secret, not in prompts).
5. Save and use **Test listing tools**; you should see the seven tools.
6. Tell Devin how to use it, e.g. in a playbook or Knowledge note:
   *"Before implementing, call `select_skills` with the task type, then `get_skill` for each
   selected skill and follow its workflow and acceptance criteria."*

Make sure `SKILLS_MCP_ALLOWED_HOSTS` on the server includes `skills.example.com`
(see [DNS-rebinding protection](#dns-rebinding-protection)).

## Managing skills

Skills live in `SKILLS_MCP_SKILLS_DIR` (default `./skills`). Both `registry.yaml` and every
`SKILL.md` are re-read on each request — **no restart is ever needed for skill changes**.

### Add a new skill

```bash
mkdir -p skills/python-fastapi
cat > skills/python-fastapi/SKILL.md <<'MD'
# FastAPI Services

## Purpose
...
## Applicability
...
## Step-by-step workflow
1. ...
## Engineering rules
- ...
## Expected outputs
- ...
## Acceptance criteria
- [ ] ...
MD

cat >> skills/registry.yaml <<'YAML'

  python-fastapi:
    name: FastAPI Services
    description: Standards for Python FastAPI services
    version: 1.0.0
    enabled: true
    tags: [python, fastapi, backend]
    task_types: [backend_implementation, code_review]
    path: python-fastapi/SKILL.md
YAML

curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/skills/python-fastapi
```

Rules enforced by validation:

- Skill ID: lowercase letters, digits, hyphens (`^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$`); unique (duplicate YAML keys are rejected).
- `name`, `description`, `version` (semver, e.g. `1.2.0`), and `path` are required; unknown fields are rejected.
- `tags` are lowercased; `task_types` are lowercase `snake_case`.
- `path` must be a relative `.md` path inside the skills directory — no `..`, absolute paths,
  or symlinks that resolve outside the directory.

Tip: add the new task type to an existing skill or reuse existing ones (`GET /api/task-types`) so
`select_skills` stays useful.

### Update an existing skill

Edit `skills/<id>/SKILL.md` and bump `version` in `registry.yaml`. The next `get_skill` call
returns the new content. With Docker, mount the skills directory (see [Docker](#docker)).

### Disable a skill

Set `enabled: false` in `registry.yaml`. The skill disappears from listing, search, selection,
and task types, and retrieval returns `403` (REST) or an `isError` result (MCP).

### Skill content safety

Skill Markdown is **untrusted instructional content**: it is returned verbatim, never executed,
templated, or used to load code. Review skill changes like code (pull requests, CODEOWNERS),
because agents will follow the instructions they read.

## Using the SDD and performance skills

Six skills implement a spec-driven development workflow that runs inside the
developer's own repository, not this server. They work with any agent that can
fetch skill content — when one skill needs another, it tells the agent to call
`get_skill` with that skill's ID.

- `sdd-prerequisites` — verifies the Graphify and Joern toolchain. When a required
  tool is missing it stops with OS-specific install steps and resumes the saved
  request once the developer says "continue".
- `functional-graph` — builds `.sdd/graphs/<commit>/` in the developer's repo: a
  merged graph (Graphify + Joern + framework rules) of entry points, services,
  repositories, tables, topics, and tests.
- `sdd-specify`, `sdd-plan`, `sdd-tasks` — write `spec.md`, `plan.md` (plus
  `research.md`, `data-model.md`, `contracts/`, `quickstart.md`), and
  `tasks.md` in the GitHub Spec Kit format under `.sdd/features/<key>/`. The
  Spec Kit templates and workflows are embedded in the skills, so developers do
  not need to install Spec Kit.
- `sdd-impact-plan` — given a Jira key or task text, orchestrates the skills
  above and adds an `impact-plan.md` where every claim cites a graph edge plus
  `file:line`. It stops for review and never implements.

Two further skills are planned: `performance-analysis` (Prometheus metrics through
an MCP server) and `memory-analysis` (JFR recording and heap dump analysis).

Typical flow: ask the agent for `sdd-impact-plan` with a Jira key; it pulls in
`sdd-prerequisites` and `functional-graph` itself via `get_skill`, then runs
`sdd-specify`, `sdd-plan`, and `sdd-tasks` in that order. Outputs land in
`.sdd/` of the developer's repo, and the skills have the agent gitignore the
generated graphs and reports. If the repo has a constitution at
`.sdd/constitution.md` or `.specify/memory/constitution.md`, `sdd-plan` checks
the plan against it; otherwise that check is skipped.

The spec/plan/tasks templates are adapted from GitHub Spec Kit 1.5.1 (MIT
License) — see `THIRD_PARTY_NOTICES.md`.

## Adding an executable tool plugin

Plugins are regular Python modules, registered through an explicit allowlist and enabled by
configuration. Nothing is imported dynamically from YAML; a new plugin requires a deployment.

1. Create `app/tools/plugins/count_lines.py`:

   ```python
   from pydantic import BaseModel, ConfigDict, Field

   from app.tools.base import ToolContext, ToolDefinition, ToolError


   class CountLinesInput(BaseModel):
       model_config = ConfigDict(extra="forbid")
       text: str = Field(max_length=1_000_000, description="Text to analyze")


   class CountLinesOutput(BaseModel):
       lines: int
       non_empty_lines: int


   def _handler(args: CountLinesInput, ctx: ToolContext) -> CountLinesOutput:
       if not args.text:
           raise ToolError("text must not be empty")  # returned to the client as an isError result
       lines = args.text.splitlines()
       return CountLinesOutput(lines=len(lines), non_empty_lines=sum(1 for line in lines if line.strip()))


   def tool() -> ToolDefinition:
       return ToolDefinition(
           name="count_lines",
           description="Count total and non-empty lines in a text blob.",
           input_model=CountLinesInput,
           output_model=CountLinesOutput,
           handler=_handler,
       )
   ```

2. Add it to the allowlist in `app/tools/plugins/__init__.py`:

   ```python
   from app.tools.plugins import analyze_api_spec, count_lines

   PLUGIN_ALLOWLIST = {
       "analyze_api_spec": analyze_api_spec.tool,
       "count_lines": count_lines.tool,
   }
   ```

3. Enable it: `SKILLS_MCP_ENABLED_PLUGINS=analyze_api_spec,count_lines`.
4. Add tests (see `tests/test_mcp.py`), restart/redeploy, and verify with `GET /api/tools`.

Contract and guarantees:

- The tool name must match the allowlist key and `^[a-z][a-z0-9_]{0,63}$`; duplicates (including
  collisions with core tools) fail at startup.
- Arguments are validated against `input_model` before the handler runs; the JSON Schema
  advertised to MCP clients is generated from the same model.
- Handlers are synchronous and run in a worker thread; return a Pydantic model or a JSON object.
- Raise `ToolError` for expected failures. Unexpected exceptions are logged and returned as a
  generic error (no stack traces leak to clients).
- `ToolContext` exposes only the skill registry and settings. Plugins must not run shell
  commands, access arbitrary files, or make outbound requests unless that is the explicit,
  reviewed purpose of the tool (e.g. a future deployment-verification tool with a URL allowlist).
- Unknown names in `SKILLS_MCP_ENABLED_PLUGINS` fail startup. Set it to an empty value to disable all plugins.

This contract is designed for future tools such as API test execution, code analysis, log
analysis, and deployment verification: each gets its own input model, handler, and allowlist entry.

## Authentication and security

| Behaviour | Development | Production |
| --- | --- | --- |
| Bind address | `127.0.0.1` (default) | `0.0.0.0` inside a container, behind a reverse proxy |
| Token | Required by default; `SKILLS_MCP_AUTH_DISABLED=true` allowed **only** with a loopback host | `SKILLS_MCP_AUTH_TOKEN` required (startup fails without it) |
| Transport | HTTP on localhost | HTTPS terminated at the proxy |

- Static bearer token from `SKILLS_MCP_AUTH_TOKEN` (min. 16 chars), compared with `hmac.compare_digest`.
- Default-deny middleware: everything except `/health` (and `/docs`, `/redoc`, `/openapi.json`
  when `SKILLS_MCP_DOCS_ENABLED=true`) requires the token. Unauthorized requests get
  `401` + `WWW-Authenticate: Bearer`.
- Tokens and `Authorization` headers are never logged; the token is a `SecretStr`.
- MCP clients that support custom HTTP headers (Devin, Claude Code, Cursor, Codex, the MCP
  Inspector, the Python SDK) work with this scheme. This server does **not** implement the MCP
  OAuth authorization flow, so clients that only support OAuth cannot connect.
- No shell execution, no arbitrary filesystem access: skill files are resolved inside the skills
  directory (symlink escapes rejected), size-limited, and read as text only. YAML is parsed with
  a safe loader that rejects duplicate keys and Python tags.
- Rotate the token by changing the env var and restarting; use a secret manager in production.

### DNS-rebinding protection

The SDK's transport security validates the `Host` and `Origin` headers on `/mcp`. Defaults allow
only `localhost`/`127.0.0.1`/`[::1]` on any port. Behind a public hostname, set for example:

```bash
SKILLS_MCP_ALLOWED_HOSTS=skills.example.com,skills.example.com:*
SKILLS_MCP_ALLOWED_ORIGINS=https://skills.example.com
```

Requests with a non-allowed `Host` get `421 Invalid Host header`.

## Configuration reference

All variables are optional except the token. See `.env.example`.

| Variable | Default | Description |
| --- | --- | --- |
| `SKILLS_MCP_AUTH_TOKEN` | — | Bearer token (required unless auth disabled) |
| `SKILLS_MCP_AUTH_DISABLED` | `false` | Disable auth; only allowed with a loopback host |
| `SKILLS_MCP_HOST` | `127.0.0.1` | Bind address (`0.0.0.0` in Docker) |
| `SKILLS_MCP_PORT` | `8000` | Port |
| `SKILLS_MCP_LOG_LEVEL` | `info` | `debug`/`info`/`warning`/`error`/`critical` |
| `SKILLS_MCP_SKILLS_DIR` | `skills` | Skills directory |
| `SKILLS_MCP_REGISTRY_FILE` | `registry.yaml` | Registry file, relative to the skills directory |
| `SKILLS_MCP_MAX_SKILL_FILE_BYTES` | `1048576` | Max size for registry/skill files |
| `SKILLS_MCP_ENABLED_PLUGINS` | `analyze_api_spec` | Comma-separated allowlisted plugins |
| `SKILLS_MCP_MCP_STATELESS` | `true` | Stateless Streamable HTTP (no session affinity needed) |
| `SKILLS_MCP_MCP_JSON_RESPONSE` | `true` | JSON responses instead of SSE streams |
| `SKILLS_MCP_DNS_REBINDING_PROTECTION` | `true` | Validate `Host`/`Origin` on `/mcp` |
| `SKILLS_MCP_ALLOWED_HOSTS` | localhost variants | Comma-separated allowed `Host` values |
| `SKILLS_MCP_ALLOWED_ORIGINS` | localhost variants | Comma-separated allowed `Origin` values |
| `SKILLS_MCP_DOCS_ENABLED` | `true` | Serve `/docs`, `/redoc`, `/openapi.json` (public) |

## Docker

The multi-stage image installs only runtime dependencies into a virtualenv, runs as a non-root
user (`uid 10001`), and includes a `HEALTHCHECK` against `/health`.

```bash
docker build -t engineering-skills-mcp:local .

docker run -d --name skills-mcp \
  -p 127.0.0.1:8000:8000 \
  -e SKILLS_MCP_AUTH_TOKEN="$TOKEN" \
  engineering-skills-mcp:local

curl -s http://127.0.0.1:8000/health
docker inspect --format '{{.State.Health.Status}}' skills-mcp
```

Mount your own skills directory so edits apply live without rebuilding (read-only is enough):

```bash
docker run -d --name skills-mcp \
  -p 127.0.0.1:8000:8000 \
  -e SKILLS_MCP_AUTH_TOKEN="$TOKEN" \
  -v "$(pwd)/skills:/srv/skills:ro" \
  engineering-skills-mcp:local
```

Custom port: `-e SKILLS_MCP_PORT=9000 -p 127.0.0.1:9000:9000`. Or use an env file:
`--env-file .env -e SKILLS_MCP_HOST=0.0.0.0 -e SKILLS_MCP_SKILLS_DIR=/srv/skills`.

## Production deployment behind HTTPS

Run the container on any host (VM, Kubernetes, PaaS) and terminate TLS at a reverse proxy.
Example with [Caddy](https://caddyserver.com/) (automatic Let's Encrypt certificates):

```caddyfile
skills.example.com {
    reverse_proxy 127.0.0.1:8000 {
        flush_interval -1        # do not buffer streaming responses
    }
}
```

Equivalent nginx location:

```nginx
location /mcp {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_buffering off;
    proxy_read_timeout 300s;
}
```

Container settings for this setup:

```bash
docker run -d --restart unless-stopped --name skills-mcp \
  -p 127.0.0.1:8000:8000 \
  -e SKILLS_MCP_AUTH_TOKEN="$TOKEN" \
  -e SKILLS_MCP_ALLOWED_HOSTS="skills.example.com,skills.example.com:*" \
  -e SKILLS_MCP_ALLOWED_ORIGINS="https://skills.example.com" \
  -e SKILLS_MCP_DOCS_ENABLED=false \
  -v /opt/skills:/srv/skills:ro \
  engineering-skills-mcp:local
```

Checklist: HTTPS only (no plain HTTP exposure of port 8000), strong random token in a secret
manager, `ALLOWED_HOSTS` set to your domain, skills directory under version control, and the
`/health` endpoint wired to your load balancer. Stateless mode (default) allows running multiple
replicas without sticky sessions.

## Testing

```bash
uv run pytest            # full suite
uv run pytest -q tests/test_mcp.py   # MCP over real Streamable HTTP
uv run ruff check . && uv run ruff format --check .
```

`tests/test_mcp.py` starts a real uvicorn server on a random port and talks to `/mcp` with the
official SDK `Client` (both the modern and legacy protocol modes), covering discovery, invocation,
errors, hot reload, auth, the `/mcp` path, DNS-rebinding protection, and plugin registration.

## Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| Startup error `SKILLS_MCP_AUTH_TOKEN is required` | Set a token (≥16 chars) or `SKILLS_MCP_AUTH_DISABLED=true` for localhost dev. |
| `SKILLS_MCP_AUTH_DISABLED=true is only allowed ... loopback` | You bound to a non-loopback host (e.g. in Docker); configure a token. |
| `401 Missing or invalid bearer token` | Send `Authorization: Bearer <token>`; check for whitespace/quotes in the env var. |
| `421 Invalid Host header` on `/mcp` | Add your hostname to `SKILLS_MCP_ALLOWED_HOSTS` (and origin to `SKILLS_MCP_ALLOWED_ORIGINS`). |
| `406 Not Acceptable` on `/mcp` | Raw clients must send `Accept: application/json, text/event-stream`. |
| `400 Invalid Content-Type header` | POST to `/mcp` with `Content-Type: application/json`. |
| `404` on `/mcp/` or `/mcp/mcp` | The endpoint is exactly `/mcp`. |
| `500 invalid YAML in registry.yaml` | Fix the YAML syntax; the error includes line and column. `/health` reports `degraded`. |
| `500 skill file not found: x/SKILL.md` | Create the file or fix `path` in the registry. |
| `500 ... resolves outside the skills directory` | `path` or a symlink points outside `SKILLS_MCP_SKILLS_DIR`. |
| `403 skill 'x' is disabled` | Set `enabled: true` in the registry. |
| `UnknownPluginError ... not in the allowlist` | Fix `SKILLS_MCP_ENABLED_PLUGINS` or register the plugin in `PLUGIN_ALLOWLIST`. |
| Skill edits not visible in Docker | Mount the skills directory with `-v .../skills:/srv/skills:ro`; baked-in files only change on rebuild. |
| Devin cannot connect | Devin needs a public HTTPS URL; verify with `curl https://<domain>/health` and the auth header. |

## Design notes and limitations

- **Low-level SDK server.** The MCP layer uses the SDK's low-level `mcp.server.Server` with
  `on_list_tools`/`on_call_tool` handlers instead of `MCPServer` decorators, because tools are
  declared as data in a `ToolRegistry` (shared with `/api/tools` and toggled by configuration).
  Protocol handling, sessions, and transport are entirely the SDK's (`StreamableHTTPSessionManager`).
- **Exact `/mcp` route.** The SDK's ASGI handler is registered as an exact Starlette `Route`
  (not a `Mount`) so `/mcp` works without a `/mcp/` redirect, and the session manager runs inside
  the FastAPI lifespan.
- **Skills as prompts.** Enabled skills are exposed via `prompts/list`/`prompts/get` driven by
  the same read-per-request `SkillRegistry`, so a skill added to `registry.yaml` shows up as a
  slash command on the next client refresh — no code change or restart.
- **Read-per-request registry.** Simple and always fresh; fine for dozens/hundreds of skills.
  Add mtime-based caching in `SkillRegistry.load()` if registry size or traffic grows.
- **Static token only.** No per-user identity, scopes, or MCP OAuth flow.
- **Deterministic keyword search.** No stemming or synonyms (e.g. `test` does not match `testing`).
