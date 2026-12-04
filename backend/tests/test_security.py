from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Environment, Settings
from app.main import create_app

MESSAGES_URL = "/api/v1/messages"


def test_health_is_public_and_has_security_headers(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    headers = response.headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "no-referrer"
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert headers["Cache-Control"] == "no-store"
    assert "Strict-Transport-Security" not in headers
    assert len(headers["X-Request-ID"]) == 32


def test_safe_incoming_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "mobile-abc_123"})

    assert response.headers["X-Request-ID"] == "mobile-abc_123"


def test_unsafe_incoming_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "<script>alert(1)</script>"})

    assert response.headers["X-Request-ID"] != "<script>alert(1)</script>"


def test_unknown_host_is_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Host": "evil.example.com"})

    assert response.status_code == 400


def test_cors_allows_only_configured_origin(client: TestClient) -> None:
    preflight = {"Access-Control-Request-Method": "POST"}
    allowed = client.options(
        MESSAGES_URL, headers={"Origin": "https://app.karobaari.test", **preflight}
    )
    blocked = client.options(MESSAGES_URL, headers={"Origin": "https://evil.example", **preflight})

    assert allowed.headers["Access-Control-Allow-Origin"] == "https://app.karobaari.test"
    assert "Access-Control-Allow-Credentials" not in allowed.headers
    assert "Access-Control-Allow-Origin" not in blocked.headers


def test_messages_endpoint_is_rate_limited(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    statuses = [
        client.post(MESSAGES_URL, json={"text": "hi"}, headers=auth_headers).status_code
        for _ in range(6)
    ]

    assert statuses == [200, 200, 200, 200, 200, 429]


def test_rate_limited_response_uses_standard_error_shape(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    for _ in range(5):
        client.post(MESSAGES_URL, json={"text": "hi"}, headers=auth_headers)

    response = client.post(MESSAGES_URL, json={"text": "hi"}, headers=auth_headers)

    assert response.json()["error"]["code"] == "rate_limited"
    assert "Retry-After" in response.headers


def test_docs_are_served_outside_production(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200


def _production_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"environment": Environment.PRODUCTION})


def test_docs_and_schema_are_hidden_in_production(settings: Settings) -> None:
    with TestClient(create_app(_production_settings(settings))) as production_client:
        assert production_client.get("/docs").status_code == 404
        assert production_client.get("/openapi.json").status_code == 404


def test_hsts_is_sent_in_production(settings: Settings) -> None:
    with TestClient(create_app(_production_settings(settings))) as production_client:
        response = production_client.get("/api/v1/health")

    assert "max-age=" in response.headers["Strict-Transport-Security"]


def test_unexpected_errors_do_not_leak_details(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/boom")
    async def boom() -> Any:
        raise RuntimeError("database password is hunter2")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.get("/boom")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]


@pytest.mark.parametrize("path", ["/api/v1/messages/../../etc/passwd", "/admin", "/debug"])
def test_no_hidden_routes_are_exposed(client: TestClient, path: str) -> None:
    assert client.get(path).status_code in {404, 405}


def test_error_responses_declare_utf8(client: TestClient) -> None:
    response = client.post(MESSAGES_URL, json={"text": "hi"})

    assert response.status_code == 401
    assert response.headers["Content-Type"] == "application/json; charset=utf-8"
