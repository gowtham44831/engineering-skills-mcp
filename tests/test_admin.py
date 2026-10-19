from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import AUTH

NEW_SKILL = {
    "id": "python-fastapi",
    "name": "FastAPI Services",
    "description": "Standards for FastAPI services",
    "version": "0.1.0",
    "enabled": True,
    "tags": ["python", "fastapi"],
    "task_types": ["backend_implementation"],
    "content": "# FastAPI Services\n\nUse dependency injection.\n",
}


def test_ui_loads_without_auth(client: TestClient) -> None:
    response = client.get("/ui")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_admin_routes_require_auth(client: TestClient) -> None:
    assert client.get("/api/admin/skills").status_code == 401
    assert client.get("/api/admin/skills/karate").status_code == 401
    assert client.post("/api/admin/skills", json=NEW_SKILL).status_code == 401
    assert client.put("/api/admin/skills/karate", json=NEW_SKILL).status_code == 401
    assert client.delete("/api/admin/skills/karate").status_code == 401


def test_create_skill_visible_immediately(client: TestClient) -> None:
    response = client.post("/api/admin/skills", headers=AUTH, json=NEW_SKILL)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == "python-fastapi"
    assert body["version"] == "0.1.0"

    listing = client.get("/api/skills", headers=AUTH).json()
    assert "python-fastapi" in {s["id"] for s in listing["skills"]}

    content = client.get("/api/skills/python-fastapi/content", headers=AUTH).json()
    assert content["content"] == NEW_SKILL["content"]


def test_create_duplicate_skill_rejected(client: TestClient) -> None:
    assert client.post("/api/admin/skills", headers=AUTH, json=NEW_SKILL).status_code == 201
    response = client.post("/api/admin/skills", headers=AUTH, json=NEW_SKILL)
    assert response.status_code == 409


def test_create_invalid_skill_rejected(client: TestClient) -> None:
    bad = dict(NEW_SKILL, id="python-fastapi-2", name="")
    assert client.post("/api/admin/skills", headers=AUTH, json=bad).status_code == 422

    bad_content = dict(NEW_SKILL, id="python-fastapi-3", content="   ")
    assert client.post("/api/admin/skills", headers=AUTH, json=bad_content).status_code == 422

    bad_version = dict(NEW_SKILL, id="python-fastapi-4", version="not-semver")
    assert client.post("/api/admin/skills", headers=AUTH, json=bad_version).status_code == 422


def test_update_skill(client: TestClient) -> None:
    client.post("/api/admin/skills", headers=AUTH, json=NEW_SKILL)
    update = dict(NEW_SKILL)
    del update["id"]
    update["description"] = "Updated description"
    update["content"] = "# FastAPI Services\n\nUpdated content.\n"
    response = client.put("/api/admin/skills/python-fastapi", headers=AUTH, json=update)
    assert response.status_code == 200
    assert response.json()["description"] == "Updated description"

    content = client.get("/api/skills/python-fastapi/content", headers=AUTH).json()
    assert content["content"] == update["content"]


def test_update_unknown_skill_returns_404(client: TestClient) -> None:
    update = dict(NEW_SKILL)
    del update["id"]
    assert client.put("/api/admin/skills/does-not-exist", headers=AUTH, json=update).status_code == 404


def test_disable_hides_from_public_api_but_visible_in_admin(client: TestClient) -> None:
    client.post("/api/admin/skills", headers=AUTH, json=NEW_SKILL)
    update = dict(NEW_SKILL)
    del update["id"]
    update["enabled"] = False
    client.put("/api/admin/skills/python-fastapi", headers=AUTH, json=update)

    listing = client.get("/api/skills", headers=AUTH).json()
    assert "python-fastapi" not in {s["id"] for s in listing["skills"]}

    admin_get = client.get("/api/admin/skills/python-fastapi", headers=AUTH)
    assert admin_get.status_code == 200
    assert admin_get.json()["enabled"] is False

    admin_list = client.get("/api/admin/skills", headers=AUTH).json()
    assert "python-fastapi" in {s["id"] for s in admin_list["skills"]}


def test_delete_skill(client: TestClient, skills_dir: Path) -> None:
    client.post("/api/admin/skills", headers=AUTH, json=NEW_SKILL)
    response = client.delete("/api/admin/skills/python-fastapi", headers=AUTH)
    assert response.status_code == 204

    assert client.get("/api/admin/skills/python-fastapi", headers=AUTH).status_code == 404
    assert not (skills_dir / "python-fastapi" / "SKILL.md").exists()


def test_delete_unknown_skill_returns_404(client: TestClient) -> None:
    assert client.delete("/api/admin/skills/does-not-exist", headers=AUTH).status_code == 404


def test_update_rejects_symlink_escape(client: TestClient, skills_dir: Path, tmp_path: Path) -> None:
    secret = tmp_path / "secret.md"
    secret.write_text("TOP SECRET")
    target = skills_dir / "karate" / "SKILL.md"
    target.unlink()
    os.symlink(secret, target)

    update = dict(NEW_SKILL)
    del update["id"]
    response = client.put("/api/admin/skills/karate", headers=AUTH, json=update)
    assert response.status_code == 500
    assert "outside the skills directory" in response.json()["detail"]
    assert secret.read_text() == "TOP SECRET"
