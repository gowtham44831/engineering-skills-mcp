from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import AUTH
from tests.test_registry import NEW_SKILL_YAML, set_enabled


def test_health_is_public(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0", "registry": "ok"}


def test_health_reports_degraded_registry(client: TestClient, skills_dir: Path) -> None:
    (skills_dir / "registry.yaml").write_text("skills: [broken")
    assert client.get("/health").json()["status"] == "degraded"


def test_list_skills(client: TestClient) -> None:
    body = client.get("/api/skills", headers=AUTH).json()
    assert body["count"] == 9
    assert {s["id"] for s in body["skills"]} == {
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
    assert set(body["skills"][0]) == {"id", "name", "description", "version", "tags"}


def test_list_skills_filters(client: TestClient) -> None:
    body = client.get("/api/skills", params={"tag": ["api", "qa"]}, headers=AUTH).json()
    assert [s["id"] for s in body["skills"]] == ["karate"]
    body = client.get("/api/skills", params={"task_type": "architecture_review"}, headers=AUTH).json()
    assert [s["id"] for s in body["skills"]] == ["architecture-review"]


def test_get_skill_metadata_and_content(client: TestClient) -> None:
    meta = client.get("/api/skills/spring-boot", headers=AUTH).json()
    assert meta["name"] == "Spring Boot Engineering"
    assert meta["task_types"] == ["backend_implementation", "code_review"]
    assert "content" not in meta

    content = client.get("/api/skills/spring-boot/content", headers=AUTH).json()
    assert content["content"].startswith("# Spring Boot Engineering")
    assert content["version"] == "1.0.0"


def test_task_types(client: TestClient) -> None:
    body = client.get("/api/task-types", headers=AUTH).json()
    assert "api_regression" in body["task_types"]
    assert body["count"] == 9


def test_tools_endpoint_lists_core_and_plugin_tools(client: TestClient) -> None:
    body = client.get("/api/tools", headers=AUTH).json()
    tools = {t["name"]: t for t in body["tools"]}
    assert set(tools) == {
        "list_skills",
        "search_skills",
        "select_skills",
        "get_skill",
        "get_skill_metadata",
        "list_task_types",
        "analyze_api_spec",
    }
    assert tools["analyze_api_spec"]["source"] == "plugin"
    assert tools["get_skill"]["source"] == "core"
    assert tools["get_skill"]["input_schema"]["required"] == ["skill_id"]


def test_unknown_and_invalid_skill_ids(client: TestClient) -> None:
    assert client.get("/api/skills/does-not-exist", headers=AUTH).status_code == 404
    assert client.get("/api/skills/does-not-exist/content", headers=AUTH).status_code == 404
    assert client.get("/api/skills/Bad_ID", headers=AUTH).status_code == 422
    assert client.get("/api/skills/..%2F..%2Fetc", headers=AUTH).status_code in (404, 422)


def test_disabled_skill_not_retrievable(client: TestClient, skills_dir: Path) -> None:
    set_enabled(skills_dir, "karate", False)
    assert "karate" not in {s["id"] for s in client.get("/api/skills", headers=AUTH).json()["skills"]}
    response = client.get("/api/skills/karate/content", headers=AUTH)
    assert response.status_code == 403
    assert response.json() == {"detail": "skill 'karate' is disabled"}
    assert client.get("/api/skills/karate", headers=AUTH).status_code == 403


def test_missing_markdown_returns_clear_error(client: TestClient, skills_dir: Path) -> None:
    (skills_dir / "karate" / "SKILL.md").unlink()
    response = client.get("/api/skills/karate/content", headers=AUTH)
    assert response.status_code == 500
    assert "skill file not found: karate/SKILL.md" in response.json()["detail"]


def test_invalid_yaml_returns_clear_error(client: TestClient, skills_dir: Path) -> None:
    (skills_dir / "registry.yaml").write_text("skills: [broken")
    response = client.get("/api/skills", headers=AUTH)
    assert response.status_code == 500
    assert "invalid YAML" in response.json()["detail"]


def test_updates_visible_without_restart(client: TestClient, skills_dir: Path) -> None:
    (skills_dir / "karate" / "SKILL.md").write_text("# Karate v2\n")
    assert client.get("/api/skills/karate/content", headers=AUTH).json()["content"] == "# Karate v2\n"

    (skills_dir / "python-fastapi").mkdir()
    (skills_dir / "python-fastapi" / "SKILL.md").write_text("# FastAPI Services\n")
    with (skills_dir / "registry.yaml").open("a") as fh:
        fh.write(NEW_SKILL_YAML)
    response = client.get("/api/skills/python-fastapi/content", headers=AUTH)
    assert response.status_code == 200
    assert response.json()["version"] == "0.1.0"


def test_openapi_docs_available(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    assert "/api/skills/{skill_id}/content" in schema["paths"]
    assert "HTTPBearer" in schema["components"]["securitySchemes"]
