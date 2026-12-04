import logging
import uuid
from dataclasses import dataclass
from typing import Any, Protocol

import jwt

logger = logging.getLogger(__name__)


class InvalidTokenError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    id: uuid.UUID
    role: str


class SigningKeyResolver(Protocol):
    def resolve(self, token: str) -> Any: ...


class JwksSigningKeyResolver:
    """Fetches and caches Supabase's public signing keys; rotated keys are picked up by kid."""

    def __init__(self, jwks_url: str) -> None:
        self._client = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=600, timeout=5)

    def resolve(self, token: str) -> Any:
        return self._client.get_signing_key_from_jwt(token).key


class SupabaseTokenVerifier:
    def __init__(
        self,
        key_resolver: SigningKeyResolver,
        *,
        issuer: str,
        audience: str,
        algorithms: list[str],
    ) -> None:
        self._key_resolver = key_resolver
        self._issuer = issuer
        self._audience = audience
        self._algorithms = algorithms

    def verify(self, token: str) -> AuthenticatedUser:
        try:
            signing_key = self._key_resolver.resolve(token)
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=self._algorithms,
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
                leeway=30,
            )
        except (jwt.PyJWTError, ValueError) as exc:
            logger.info("Rejected access token", extra={"reason": type(exc).__name__})
            raise InvalidTokenError from exc

        if claims.get("role") != "authenticated":
            raise InvalidTokenError

        try:
            user_id = uuid.UUID(str(claims["sub"]))
        except ValueError as exc:
            raise InvalidTokenError from exc

        return AuthenticatedUser(id=user_id, role=str(claims["role"]))
