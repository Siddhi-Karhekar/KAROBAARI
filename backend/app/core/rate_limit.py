from collections.abc import Callable
from typing import TypeVar, cast

from fastapi import Request, status
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.core.config import get_settings
from app.core.logging import request_id_var
from app.core.responses import UTF8JSONResponse

# In-memory storage is correct for a single instance only. Switch storage_uri to Redis
# before running more than one API replica, otherwise each replica counts separately.
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[lambda: get_settings().rate_limit_default],
    headers_enabled=True,
)


EndpointT = TypeVar("EndpointT", bound=Callable[..., object])


def exempt_from_rate_limit(endpoint: EndpointT) -> EndpointT:
    return cast(EndpointT, limiter.exempt(endpoint))  # type: ignore[no-untyped-call]


def messages_rate_limit() -> str:
    return get_settings().rate_limit_messages


async def handle_rate_limit_exceeded(request: Request, exc: Exception) -> UTF8JSONResponse:
    response = UTF8JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={
            "error": {
                "code": "rate_limited",
                "message": "Too many requests. Please wait a moment and try again.",
                "request_id": request_id_var.get(),
            }
        },
    )
    if isinstance(exc, RateLimitExceeded):
        view_limit = getattr(request.state, "view_rate_limit", None)
        response = request.app.state.limiter._inject_headers(response, view_limit)
    return response
