"""Static bearer-token authentication as pure ASGI middleware.

Default-deny: every HTTP path requires `Authorization: Bearer <token>` except an
explicit public allowlist (health check and API docs). Tokens and headers are never logged.
"""

from __future__ import annotations

import hmac
import json
import logging

from pydantic import SecretStr
from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger(__name__)

PUBLIC_PATHS = frozenset({"/health"})
DOCS_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"})


def extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, credentials = authorization.partition(" ")
    if scheme.lower() != "bearer" or not credentials.strip():
        return None
    return credentials.strip()


def token_matches(presented: str | None, expected: SecretStr) -> bool:
    """Constant-time comparison of the presented token against the configured token."""
    if presented is None:
        return False
    return hmac.compare_digest(presented.encode("utf-8"), expected.get_secret_value().encode("utf-8"))


class BearerAuthMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        token: SecretStr | None,
        *,
        enabled: bool = True,
        public_docs: bool = True,
        extra_public_paths: frozenset[str] | None = None,
    ):
        if enabled and token is None:
            raise ValueError("an auth token is required when authentication is enabled")
        self.app = app
        self.token = token
        self.enabled = enabled
        self.public_paths = (
            PUBLIC_PATHS | (DOCS_PATHS if public_docs else frozenset()) | (extra_public_paths or frozenset())
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.enabled or scope["path"] in self.public_paths:
            await self.app(scope, receive, send)
            return

        authorization = None
        for name, value in scope.get("headers", []):
            if name == b"authorization":
                authorization = value.decode("latin-1")
                break

        assert self.token is not None
        if token_matches(extract_bearer_token(authorization), self.token):
            await self.app(scope, receive, send)
            return

        logger.info("rejected unauthenticated %s request to %s", scope.get("method"), scope["path"])
        await self._unauthorized(send)

    @staticmethod
    async def _unauthorized(send: Send) -> None:
        body = json.dumps({"detail": "Missing or invalid bearer token"}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"www-authenticate", b'Bearer realm="engineering-skills-mcp"'),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
