"""HTTP caller metadata for audit (client IP / user-agent)."""

from __future__ import annotations

import contextvars
from dataclasses import dataclass

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp


@dataclass(frozen=True)
class RequestMeta:
    client_ip: str | None
    user_agent: str | None


_meta: contextvars.ContextVar[RequestMeta | None] = contextvars.ContextVar(
    "db_mcp_request_meta", default=None
)


def set_request_meta(meta: RequestMeta | None) -> contextvars.Token[RequestMeta | None]:
    return _meta.set(meta)


def reset_request_meta(token: contextvars.Token[RequestMeta | None]) -> None:
    _meta.reset(token)


def current_request_meta() -> RequestMeta | None:
    return _meta.get()


def client_ip_from_request(request: Request) -> str | None:
    """Peer address only (v1). Do not trust X-Forwarded-For without a known proxy."""
    if request.client and request.client.host:
        return request.client.host
    return None


class ClientIpMiddleware(BaseHTTPMiddleware):
    """Bind client IP / User-Agent into a contextvar for the request lifetime."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        ua = request.headers.get("user-agent")
        token = set_request_meta(
            RequestMeta(client_ip=client_ip_from_request(request), user_agent=ua)
        )
        try:
            return await call_next(request)
        finally:
            reset_request_meta(token)
