import logging
import re
from typing import Any, Literal

import httpx

from app.llm.base import ChatMessage, Completion, LLMProviderError

logger = logging.getLogger(__name__)

ReasoningEffort = Literal["none", "low", "medium", "high", "max"]

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_MAX_LOGGED_ERROR_CHARS = 300


class SarvamChatProvider:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        api_key: str,
        model: str,
        max_tokens: int,
        reasoning_effort: ReasoningEffort | None,
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._model = model
        self._max_tokens = max_tokens
        self._reasoning_effort = reasoning_effort

    async def complete(self, messages: list[ChatMessage]) -> Completion:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": self._max_tokens,
        }
        if self._reasoning_effort is not None:
            payload["reasoning_effort"] = self._reasoning_effort

        try:
            response = await self._client.post(
                "/v1/chat/completions",
                json=payload,
                headers={"api-subscription-key": self._api_key},
            )
        except httpx.HTTPError as exc:
            logger.warning("Sarvam request failed", extra={"error_type": type(exc).__name__})
            raise LLMProviderError("Sarvam request failed") from exc

        if response.status_code != httpx.codes.OK:
            logger.warning(
                "Sarvam returned an error",
                extra={
                    "status": response.status_code,
                    "detail": response.text[:_MAX_LOGGED_ERROR_CHARS],
                },
            )
            raise LLMProviderError(f"Sarvam returned HTTP {response.status_code}")

        return Completion(text=self._extract_text(response), model=self._model)

    @staticmethod
    def _extract_text(response: httpx.Response) -> str:
        try:
            body: dict[str, Any] = response.json()
            choice = body["choices"][0]
            content = choice["message"].get("content")
            finish_reason = choice.get("finish_reason")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise LLMProviderError("Unexpected Sarvam response shape") from exc

        text = _THINK_BLOCK.sub("", content).strip() if isinstance(content, str) else ""
        if not text:
            logger.warning(
                "Sarvam returned no answer text",
                extra={"finish_reason": finish_reason, **_token_usage(body)},
            )
            raise LLMProviderError("Sarvam returned an empty reply")
        return text


def _token_usage(body: dict[str, Any]) -> dict[str, object]:
    usage = body.get("usage")
    if not isinstance(usage, dict):
        return {}
    details = usage.get("completion_tokens_details")
    reasoning_tokens = details.get("reasoning_tokens") if isinstance(details, dict) else None
    return {
        "completion_tokens": usage.get("completion_tokens"),
        "reasoning_tokens": reasoning_tokens,
    }
