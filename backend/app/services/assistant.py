import logging

from app.auth.tokens import AuthenticatedUser
from app.core.errors import ServiceUnavailableError
from app.llm.base import ChatMessage, LLMProvider, LLMProviderError
from app.safety.text import strip_urls
from app.schemas.messages import LanguageCode, MessageResponse
from app.services.prompts import build_system_prompt

logger = logging.getLogger(__name__)


class AssistantService:
    def __init__(self, llm: LLMProvider) -> None:
        self._llm = llm

    async def reply(
        self, user: AuthenticatedUser, text: str, language: LanguageCode
    ) -> MessageResponse:
        messages = [
            ChatMessage(role="system", content=build_system_prompt(language)),
            ChatMessage(role="user", content=text),
        ]
        try:
            completion = await self._llm.complete(messages)
        except LLMProviderError as exc:
            raise ServiceUnavailableError from exc

        logger.info(
            "assistant replied",
            extra={"user_id": str(user.id), "input_chars": len(text), "model": completion.model},
        )
        return MessageResponse(
            reply=strip_urls(completion.text), language=language, model=completion.model
        )
