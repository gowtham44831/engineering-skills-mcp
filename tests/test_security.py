from __future__ import annotations

import logging
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.config import Settings
from app.main import create_app
from app.security import extract_bearer_token, token_matches
from tests.conftest import AUTH, TOKEN

PROTECTED = [
    ("GET", "/api/skills"),
    ("GET", "/api/skills/karate"),
    ("GET", "/api/skills/karate/content"),
    ("GET", "/api/task-types"),
    ("GET", "/api/tools"),
    ("POST", "/mcp"),
    ("GET", "/mcp"),
    ("GET", "/does-not-exist"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer wrong-token-0123456789"},
        {"Authorization": f"Basic {TOKEN}"},
        {"Authorization": "Bearer"},
        {"Authorization": f"Bearer {TOKEN}x"},
    ],
)
def test_protected_endpoints_reject_bad_credentials(
    client: TestClient, method: str, path: str, headers: dict[str, str]
) -> None:
    response = client.request(method, path, headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")
    assert response.json() == {"detail": "Missing or invalid bearer token"}


def test_valid_token_accepted_case_insensitive_scheme(client: TestClient) -> None:
    assert client.get("/api/skills", headers=AUTH).status_code == 200
    assert client.get("/api/skills", headers={"Authorization": f"bearer {TOKEN}"}).status_code == 200


def test_public_endpoints(client: TestClient) -> None:
    assert client.get("/health").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_docs_can_be_disabled(make_settings: Callable[..., Settings]) -> None:
    with TestClient(create_app(make_settings(docs_enabled=False))) as client:
        assert client.get("/docs").status_code == 401
        assert client.get("/docs", headers=AUTH).status_code == 404


def test_token_not_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    client.get("/api/skills", headers={"Authorization": "Bearer leaked-secret-value-123"})
    client.get("/api/skills", headers=AUTH)
    assert "leaked-secret-value-123" not in caplog.text
    assert TOKEN not in caplog.text


def test_helpers() -> None:
    assert extract_bearer_token("Bearer abc") == "abc"
    assert extract_bearer_token("BEARER  abc ") == "abc"
    assert extract_bearer_token("Token abc") is None
    assert extract_bearer_token(None) is None
    assert token_matches("abc", SecretStr("abc"))
    assert not token_matches("abd", SecretStr("abc"))
    assert not token_matches(None, SecretStr("abc"))


def test_token_required_by_default(skills_dir) -> None:
    with pytest.raises(ValidationError, match="SKILLS_MCP_AUTH_TOKEN is required"):
        Settings(_env_file=None, skills_dir=skills_dir)


def test_short_token_rejected(skills_dir) -> None:
    with pytest.raises(ValidationError, match="at least 16"):
        Settings(_env_file=None, skills_dir=skills_dir, auth_token="short")


def test_auth_disabled_only_on_loopback(skills_dir) -> None:
    with pytest.raises(ValidationError, match="loopback"):
        Settings(_env_file=None, skills_dir=skills_dir, auth_disabled=True, host="0.0.0.0")
    Settings(_env_file=None, skills_dir=skills_dir, auth_disabled=True, host="127.0.0.1")
    Settings(_env_file=None, skills_dir=skills_dir, auth_disabled=True, host="::1")


def test_auth_disabled_dev_mode_allows_requests(skills_dir) -> None:
    settings = Settings(_env_file=None, skills_dir=skills_dir, auth_disabled=True)
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/skills").status_code == 200


def test_settings_from_environment(monkeypatch: pytest.MonkeyPatch, skills_dir) -> None:
    monkeypatch.setenv("SKILLS_MCP_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("SKILLS_MCP_SKILLS_DIR", str(skills_dir))
    monkeypatch.setenv("SKILLS_MCP_ENABLED_PLUGINS", "")
    monkeypatch.setenv("SKILLS_MCP_ALLOWED_HOSTS", "skills.example.com,skills.example.com:*")
    settings = Settings(_env_file=None)
    assert settings.auth_token is not None and settings.auth_token.get_secret_value() == TOKEN
    assert settings.enabled_plugins == []
    assert settings.allowed_hosts == ["skills.example.com", "skills.example.com:*"]
    assert TOKEN not in repr(settings)


def test_registry_file_must_be_relative(skills_dir) -> None:
    with pytest.raises(ValidationError, match="registry_file"):
        Settings(_env_file=None, skills_dir=skills_dir, auth_token=TOKEN, registry_file="../x.yaml")
