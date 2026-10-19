"""Environment-driven application settings."""

from __future__ import annotations

import ipaddress
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
DEFAULT_ALLOWED_HOSTS = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
DEFAULT_ALLOWED_ORIGINS = ["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"]
MIN_TOKEN_LENGTH = 16


def is_loopback_host(host: str) -> bool:
    if host in LOOPBACK_HOSTS:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _split_csv(value: object) -> object:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


class Settings(BaseSettings):
    """All configuration is read from `SKILLS_MCP_*` environment variables (or a `.env` file)."""

    model_config = SettingsConfigDict(
        env_prefix="SKILLS_MCP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["debug", "info", "warning", "error", "critical"] = "info"

    skills_dir: Path = Path("skills")
    registry_file: str = "registry.yaml"
    max_skill_file_bytes: int = Field(default=1_048_576, gt=0)

    auth_token: SecretStr | None = None
    auth_disabled: bool = False

    enabled_plugins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["analyze_api_spec"])

    mcp_stateless: bool = True
    mcp_json_response: bool = True
    dns_rebinding_protection: bool = True
    allowed_hosts: Annotated[list[str], NoDecode] = Field(default_factory=lambda: list(DEFAULT_ALLOWED_HOSTS))
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_ALLOWED_ORIGINS)
    )

    docs_enabled: bool = True
    admin_enabled: bool = True

    @field_validator("enabled_plugins", "allowed_hosts", "allowed_origins", mode="before")
    @classmethod
    def _parse_csv(cls, value: object) -> object:
        return _split_csv(value)

    @field_validator("registry_file")
    @classmethod
    def _registry_file_is_relative(cls, value: str) -> str:
        path = Path(value)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("registry_file must be a relative path inside skills_dir")
        return value

    @model_validator(mode="after")
    def _validate_auth(self) -> Settings:
        if self.auth_disabled:
            if not is_loopback_host(self.host):
                raise ValueError(
                    "SKILLS_MCP_AUTH_DISABLED=true is only allowed when SKILLS_MCP_HOST is a loopback "
                    "address; remotely accessible deployments must set SKILLS_MCP_AUTH_TOKEN"
                )
            return self
        if self.auth_token is None:
            raise ValueError(
                "SKILLS_MCP_AUTH_TOKEN is required (or set SKILLS_MCP_AUTH_DISABLED=true for "
                "localhost-only development)"
            )
        if len(self.auth_token.get_secret_value()) < MIN_TOKEN_LENGTH:
            raise ValueError(f"SKILLS_MCP_AUTH_TOKEN must be at least {MIN_TOKEN_LENGTH} characters")
        return self

    @property
    def skills_root(self) -> Path:
        return self.skills_dir.expanduser().resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
