from fastapi import APIRouter, Request

from app.core.rate_limit import exempt_from_rate_limit

router = APIRouter(tags=["health"])


@router.get("/health")
@exempt_from_rate_limit
async def health(request: Request) -> dict[str, str]:
    return {"status": "ok"}
