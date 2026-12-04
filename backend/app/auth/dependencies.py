from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.tokens import (
    AuthenticatedUser,
    InvalidTokenError,
    JwksSigningKeyResolver,
    SupabaseTokenVerifier,
)
from app.core.config import get_settings

_bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache
def get_token_verifier() -> SupabaseTokenVerifier:
    settings = get_settings()
    return SupabaseTokenVerifier(
        JwksSigningKeyResolver(settings.supabase_jwks_url),
        issuer=settings.supabase_issuer,
        audience=settings.supabase_jwt_audience,
        algorithms=settings.supabase_jwt_algorithms,
    )


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    verifier: Annotated[SupabaseTokenVerifier, Depends(get_token_verifier)],
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()
    try:
        return verifier.verify(credentials.credentials)
    except InvalidTokenError as exc:
        raise _unauthorized() from exc


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
