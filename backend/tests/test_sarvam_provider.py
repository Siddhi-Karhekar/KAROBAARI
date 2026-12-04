import json
from collections.abc import AsyncIterator

import httpx
import pytest
import respx

from app.llm.base import ChatMessage, LLMProviderError
from app.llm.sarvam import SarvamChatProvider

BASE_URL = "https://api.sarvam.ai"
COMPLETIONS_URL = f"{BASE_URL}/v1/chat/completions"
MESSAGES = [ChatMessage("system", "Be helpful."), ChatMessage("user", "Namaste")]


def _completion(content: object, finish_reason: str = "stop") -> dict[str, object]:
    return {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "model": "sarvam-105b",
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": content},
            }
        ],
    }


@pytest.fixture
async def provider() -> AsyncIterator[SarvamChatProvider]:
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=5) as client:
        yield SarvamChatProvider(
            client,
            api_key="sk_test",
            model="sarvam-105b",
            max_tokens=512,
            reasoning_effort="low",
        )


@respx.mock
async def test_sends_expected_request_and_returns_text(provider: SarvamChatProvider) -> None:
    route = respx.post(COMPLETIONS_URL).mock(
        return_value=httpx.Response(200, json=_completion("  Namaste ji!  "))
    )

    completion = await provider.complete(MESSAGES)

    assert completion.text == "Namaste ji!"
    assert completion.model == "sarvam-105b"
    request = route.calls.last.request
    assert request.headers["api-subscription-key"] == "sk_test"
    assert json.loads(request.content) == {
        "model": "sarvam-105b",
        "messages": [
            {"role": "system", "content": "Be helpful."},
            {"role": "user", "content": "Namaste"},
        ],
        "max_tokens": 512,
        "reasoning_effort": "low",
    }


@respx.mock
async def test_reasoning_tags_are_removed(provider: SarvamChatProvider) -> None:
    respx.post(COMPLETIONS_URL).mock(
        return_value=httpx.Response(200, json=_completion("<think>plan</think>Final answer"))
    )

    assert (await provider.complete(MESSAGES)).text == "Final answer"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(401, json={"error": "invalid key"}),
        httpx.Response(429, json={"error": "rate limited"}),
        httpx.Response(500, text="oops"),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json=_completion(None, finish_reason="length")),
        httpx.Response(200, json=_completion("   ")),
        httpx.Response(200, json=_completion("<think>only reasoning</think>")),
    ],
    ids=[
        "unauthorized",
        "rate-limited",
        "server-error",
        "non-json",
        "no-choices",
        "null-content",
        "blank-content",
        "reasoning-only",
    ],
)
@respx.mock
async def test_bad_responses_raise_provider_error(
    provider: SarvamChatProvider, response: httpx.Response
) -> None:
    respx.post(COMPLETIONS_URL).mock(return_value=response)

    with pytest.raises(LLMProviderError):
        await provider.complete(MESSAGES)


@respx.mock
async def test_network_failure_raises_provider_error(provider: SarvamChatProvider) -> None:
    respx.post(COMPLETIONS_URL).mock(side_effect=httpx.ConnectTimeout("timed out"))

    with pytest.raises(LLMProviderError):
        await provider.complete(MESSAGES)


@respx.mock
async def test_reasoning_effort_is_omitted_when_not_configured() -> None:
    route = respx.post(COMPLETIONS_URL).mock(
        return_value=httpx.Response(200, json=_completion("Namaste"))
    )
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=5) as client:
        provider = SarvamChatProvider(
            client,
            api_key="sk_test",
            model="sarvam-105b-conversations",
            max_tokens=1024,
            reasoning_effort=None,
        )
        await provider.complete(MESSAGES)

    sent = json.loads(route.calls.last.request.content)
    assert "reasoning_effort" not in sent
    assert sent["model"] == "sarvam-105b-conversations"


@respx.mock
async def test_error_detail_is_logged_without_the_api_key(
    provider: SarvamChatProvider, caplog: pytest.LogCaptureFixture
) -> None:
    respx.post(COMPLETIONS_URL).mock(
        return_value=httpx.Response(403, json={"error": {"message": "Insufficient credits"}})
    )

    with caplog.at_level("WARNING"), pytest.raises(LLMProviderError):
        await provider.complete(MESSAGES)

    record = next(r for r in caplog.records if r.getMessage() == "Sarvam returned an error")
    assert record.__dict__["status"] == 403
    assert "Insufficient credits" in record.__dict__["detail"]
    assert "sk_test" not in caplog.text


@respx.mock
async def test_logged_error_detail_is_truncated(
    provider: SarvamChatProvider, caplog: pytest.LogCaptureFixture
) -> None:
    respx.post(COMPLETIONS_URL).mock(return_value=httpx.Response(500, text="x" * 5000))

    with caplog.at_level("WARNING"), pytest.raises(LLMProviderError):
        await provider.complete(MESSAGES)

    record = next(r for r in caplog.records if r.getMessage() == "Sarvam returned an error")
    assert len(record.__dict__["detail"]) == 300


@respx.mock
async def test_reasoning_budget_exhaustion_is_logged(
    provider: SarvamChatProvider, caplog: pytest.LogCaptureFixture
) -> None:
    body = _completion(None, finish_reason="length")
    body["usage"] = {
        "prompt_tokens": 300,
        "completion_tokens": 512,
        "total_tokens": 812,
        "completion_tokens_details": {"reasoning_tokens": 512},
    }
    respx.post(COMPLETIONS_URL).mock(return_value=httpx.Response(200, json=body))

    with caplog.at_level("WARNING"), pytest.raises(LLMProviderError):
        await provider.complete(MESSAGES)

    record = next(r for r in caplog.records if r.getMessage() == "Sarvam returned no answer text")
    assert record.__dict__["finish_reason"] == "length"
    assert record.__dict__["reasoning_tokens"] == 512
    assert record.__dict__["completion_tokens"] == 512
