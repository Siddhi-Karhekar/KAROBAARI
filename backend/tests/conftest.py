import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.dependencies import get_token_verifier
from app.auth.tokens import SupabaseTokenVerifier
from app.core.config import Settings, get_settings
from app.core.rate_limit import limiter
from app.llm.base import ChatMessage, Completion, LLMProviderError
from app.main import create_app

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
TEST_ENV = {
    "ENVIRONMENT": "test",
    "SUPABASE_URL": SUPABASE_URL,
    "SARVAM_API_KEY": "test-sarvam-key",
    "ALLOWED_HOSTS": "testserver",
    "CORS_ALLOWED_ORIGINS": "https://app.karobaari.test",
    "RATE_LIMIT_DEFAULT": "1000/minute",
    "RATE_LIMIT_MESSAGES": "5/minute",
    "MAX_MESSAGE_CHARS": "200",
    "LOG_LEVEL": "WARNING",
}


@dataclass
class FakeLLM:
    reply: str = "Namaste! Aapka business idea kya hai?"
    fail: bool = False
    calls: list[list[ChatMessage]] = field(default_factory=list)

    async def complete(self, messages: list[ChatMessage]) -> Completion:
        self.calls.append(messages)
        if self.fail:
            raise LLMProviderError("upstream exploded with secret details")
        return Completion(text=self.reply, model="fake-model")


class StaticKeyResolver:
    def __init__(self, public_key: Any) -> None:
        self._public_key = public_key

    def resolve(self, token: str) -> Any:
        return self._public_key


@pytest.fixture(scope="session")
def signing_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(scope="session")
def other_signing_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def make_token(signing_key: ec.EllipticCurvePrivateKey, user_id: uuid.UUID) -> Any:
    def _make(key: Any = None, algorithm: str = "ES256", **overrides: Any) -> str:
        now = int(time.time())
        claims: dict[str, Any] = {
            "sub": str(user_id),
            "aud": "authenticated",
            "iss": ISSUER,
            "role": "authenticated",
            "iat": now,
            "exp": now + 3600,
        }
        claims.update(overrides)
        claims = {k: v for k, v in claims.items() if v is not None}
        return jwt.encode(claims, key or signing_key, algorithm=algorithm)

    return _make


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    for name, value in TEST_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir("/")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def app(settings: Settings, signing_key: ec.EllipticCurvePrivateKey) -> FastAPI:
    application = create_app(settings)
    verifier = SupabaseTokenVerifier(
        StaticKeyResolver(signing_key.public_key()),
        issuer=settings.supabase_issuer,
        audience=settings.supabase_jwt_audience,
        algorithms=settings.supabase_jwt_algorithms,
    )
    application.dependency_overrides[get_token_verifier] = lambda: verifier
    return application


@pytest.fixture
def client(app: FastAPI, fake_llm: FakeLLM) -> Iterator[TestClient]:
    limiter.reset()
    with TestClient(app) as test_client:
        app.state.llm_provider = fake_llm
        yield test_client
    limiter.reset()


@pytest.fixture
def auth_headers(make_token: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token()}"}
