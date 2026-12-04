from fastapi.testclient import TestClient

from tests.conftest import FakeLLM

MESSAGES_URL = "/api/v1/messages"


def test_reply_is_returned_in_requested_language(
    client: TestClient, auth_headers: dict[str, str], fake_llm: FakeLLM
) -> None:
    response = client.post(
        MESSAGES_URL,
        json={"text": "Achaar ki keemat kaise tay karun?", "language": "hi-IN"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "reply": fake_llm.reply,
        "language": "hi-IN",
        "model": "fake-model",
    }
    system, user = fake_llm.calls[0]
    assert system.role == "system"
    assert "Reply in Hindi" in system.content
    assert user.role == "user"
    assert user.content == "Achaar ki keemat kaise tay karun?"


def test_tamil_request_uses_tamil_prompt(
    client: TestClient, auth_headers: dict[str, str], fake_llm: FakeLLM
) -> None:
    client.post(MESSAGES_URL, json={"text": "வணக்கம்", "language": "ta-IN"}, headers=auth_headers)

    assert "Reply in Tamil" in fake_llm.calls[0][0].content


def test_urls_in_model_reply_are_removed(
    client: TestClient, auth_headers: dict[str, str], fake_llm: FakeLLM
) -> None:
    fake_llm.reply = "Apply at https://fake-udyam.example.com/apply or www.scam.in today."

    reply = client.post(MESSAGES_URL, json={"text": "Udyam?"}, headers=auth_headers).json()

    assert "http" not in reply["reply"]
    assert "scam.in" not in reply["reply"]
    assert reply["reply"].count("[link removed]") == 2


def test_control_characters_are_stripped_before_reaching_model(
    client: TestClient, auth_headers: dict[str, str], fake_llm: FakeLLM
) -> None:
    client.post(MESSAGES_URL, json={"text": "Hello\u0000‮world"}, headers=auth_headers)

    assert fake_llm.calls[0][1].content == "Helloworld"


def test_message_that_is_empty_after_cleaning_is_rejected(
    client: TestClient, auth_headers: dict[str, str], fake_llm: FakeLLM
) -> None:
    response = client.post(MESSAGES_URL, json={"text": "​\u0007"}, headers=auth_headers)

    assert response.status_code == 422
    assert fake_llm.calls == []


def test_message_over_configured_limit_is_rejected(
    client: TestClient, auth_headers: dict[str, str], fake_llm: FakeLLM
) -> None:
    response = client.post(MESSAGES_URL, json={"text": "a" * 201}, headers=auth_headers)

    assert response.status_code == 422
    assert "200 characters" in response.json()["error"]["message"]
    assert fake_llm.calls == []


def test_unknown_fields_are_rejected(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.post(
        MESSAGES_URL, json={"text": "hi", "user_id": "someone-else"}, headers=auth_headers
    )

    assert response.status_code == 422
    assert response.json()["fields"] == ["user_id"]


def test_unsupported_language_is_rejected(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.post(
        MESSAGES_URL, json={"text": "hi", "language": "fr-FR"}, headers=auth_headers
    )

    assert response.status_code == 422


def test_llm_failure_returns_generic_503(
    client: TestClient, auth_headers: dict[str, str], fake_llm: FakeLLM
) -> None:
    fake_llm.fail = True

    response = client.post(MESSAGES_URL, json={"text": "hi"}, headers=auth_headers)

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "assistant_unavailable"
    assert "secret" not in response.text
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_indic_reply_is_sent_as_declared_utf8(
    client: TestClient, auth_headers: dict[str, str], fake_llm: FakeLLM
) -> None:
    fake_llm.reply = "बहुत अच्छी बात है। வணக்கம்"

    response = client.post(MESSAGES_URL, json={"text": "hi"}, headers=auth_headers)

    assert response.headers["Content-Type"] == "application/json; charset=utf-8"
    assert "बहुत अच्छी बात है। வணக்கம்".encode() in response.content
