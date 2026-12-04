import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from tests.conftest import FakeLLM

MESSAGES_URL = "/api/v1/messages"
BODY = {"text": "Mujhe achaar ka business shuru karna hai"}


def _post(client: TestClient, headers: dict[str, str] | None = None) -> Any:
    return client.post(MESSAGES_URL, json=BODY, headers=headers or {})


def test_missing_token_is_rejected(client: TestClient, fake_llm: FakeLLM) -> None:
    response = _post(client)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert fake_llm.calls == []


def test_valid_token_is_accepted(client: TestClient, auth_headers: dict[str, str]) -> None:
    assert _post(client, auth_headers).status_code == 200


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": int(time.time()) - 3600},
        {"iss": "https://attacker.example/auth/v1"},
        {"aud": "anon"},
        {"role": "anon"},
        {"role": "service_role"},
        {"sub": "not-a-uuid"},
        {"sub": None},
        {"exp": None},
    ],
    ids=[
        "expired",
        "wrong-issuer",
        "wrong-audience",
        "anon-role",
        "service-role",
        "non-uuid-subject",
        "missing-subject",
        "missing-expiry",
    ],
)
def test_invalid_claims_are_rejected(
    client: TestClient, make_token: Any, overrides: dict[str, Any], fake_llm: FakeLLM
) -> None:
    token = make_token(**overrides)

    assert _post(client, {"Authorization": f"Bearer {token}"}).status_code == 401
    assert fake_llm.calls == []


def test_token_signed_by_another_key_is_rejected(
    client: TestClient, make_token: Any, other_signing_key: ec.EllipticCurvePrivateKey
) -> None:
    token = make_token(key=other_signing_key)

    assert _post(client, {"Authorization": f"Bearer {token}"}).status_code == 401


def test_symmetric_token_is_rejected(client: TestClient, make_token: Any) -> None:
    token = make_token(key="guessable-shared-secret-of-32-bytes!", algorithm="HS256")

    assert _post(client, {"Authorization": f"Bearer {token}"}).status_code == 401


def test_unsigned_token_is_rejected(client: TestClient, user_id: Any) -> None:
    now = int(time.time())
    claims = {
        "sub": str(user_id),
        "aud": "authenticated",
        "iss": "https://test-project.supabase.co/auth/v1",
        "role": "authenticated",
        "iat": now,
        "exp": now + 3600,
    }
    token = jwt.encode(claims, key="", algorithm="none")

    assert _post(client, {"Authorization": f"Bearer {token}"}).status_code == 401


def test_tampered_payload_is_rejected(client: TestClient, make_token: Any) -> None:
    header, _, signature = make_token().split(".")
    forged_payload = jwt.utils.base64url_encode(
        b'{"sub":"00000000-0000-0000-0000-000000000001","role":"authenticated"}'
    ).decode()

    response = _post(client, {"Authorization": f"Bearer {header}.{forged_payload}.{signature}"})

    assert response.status_code == 401


def test_non_bearer_scheme_is_rejected(client: TestClient, make_token: Any) -> None:
    assert _post(client, {"Authorization": f"Basic {make_token()}"}).status_code == 401


def test_garbage_token_is_rejected(client: TestClient) -> None:
    assert _post(client, {"Authorization": "Bearer not.a.jwt"}).status_code == 401
