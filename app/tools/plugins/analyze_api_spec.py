"""Example plugin: summarize an OpenAPI document supplied as JSON.

Pure, deterministic, offline: no external commands, no network access, no filesystem access.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.tools.base import ToolContext, ToolDefinition, ToolError

HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
MAX_SPEC_CHARS = 2_000_000


class AnalyzeApiSpecInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    spec: dict[str, Any] | str = Field(
        description="OpenAPI 3.x (or Swagger 2.0) document as a JSON object, or as a JSON-encoded string."
    )


class Operation(BaseModel):
    method: str
    path: str
    operation_id: str | None


class Endpoint(BaseModel):
    path: str
    methods: list[str]


class MissingOperationId(BaseModel):
    method: str
    path: str


class ApiSpecSummary(BaseModel):
    title: str | None
    api_version: str | None
    spec_version: str
    endpoint_count: int
    operation_count: int
    method_counts: dict[str, int]
    endpoints: list[Endpoint]
    operations: list[Operation]
    missing_operation_ids: list[MissingOperationId]
    duplicate_operation_ids: list[str]


def _load_spec(raw: dict[str, Any] | str) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if len(raw) > MAX_SPEC_CHARS:
        raise ToolError(f"spec exceeds {MAX_SPEC_CHARS} characters")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ToolError(f"spec is not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})") from exc
    if not isinstance(parsed, dict):
        raise ToolError("spec must be a JSON object")
    return parsed


def analyze(spec: dict[str, Any]) -> ApiSpecSummary:
    spec_version = spec.get("openapi") or spec.get("swagger")
    if not isinstance(spec_version, str):
        raise ToolError("spec must contain an 'openapi' (3.x) or 'swagger' (2.0) version field")
    paths = spec.get("paths", {})
    if not isinstance(paths, dict):
        raise ToolError("'paths' must be an object")
    info = spec.get("info") if isinstance(spec.get("info"), dict) else {}

    endpoints: list[Endpoint] = []
    operations: list[Operation] = []
    missing: list[MissingOperationId] = []
    op_ids: Counter[str] = Counter()

    for path in sorted(paths):
        item = paths[path]
        if not isinstance(item, dict):
            continue
        methods = []
        for method in HTTP_METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            upper = method.upper()
            methods.append(upper)
            op_id = op.get("operationId")
            op_id = op_id if isinstance(op_id, str) and op_id.strip() else None
            operations.append(Operation(method=upper, path=path, operation_id=op_id))
            if op_id is None:
                missing.append(MissingOperationId(method=upper, path=path))
            else:
                op_ids[op_id] += 1
        if methods:
            endpoints.append(Endpoint(path=path, methods=methods))

    method_counts = dict(sorted(Counter(op.method for op in operations).items()))
    return ApiSpecSummary(
        title=info.get("title") if isinstance(info.get("title"), str) else None,
        api_version=info.get("version") if isinstance(info.get("version"), str) else None,
        spec_version=spec_version,
        endpoint_count=len(endpoints),
        operation_count=len(operations),
        method_counts=method_counts,
        endpoints=endpoints,
        operations=operations,
        missing_operation_ids=missing,
        duplicate_operation_ids=sorted(op_id for op_id, n in op_ids.items() if n > 1),
    )


def _handler(args: AnalyzeApiSpecInput, _ctx: ToolContext) -> ApiSpecSummary:
    return analyze(_load_spec(args.spec))


def tool() -> ToolDefinition:
    return ToolDefinition(
        name="analyze_api_spec",
        title="Analyze OpenAPI spec",
        description="Summarize an OpenAPI/Swagger JSON document: endpoints, HTTP methods, operation "
        "counts, and operations missing an operationId. Deterministic and offline.",
        input_model=AnalyzeApiSpecInput,
        output_model=ApiSpecSummary,
        handler=_handler,
    )
