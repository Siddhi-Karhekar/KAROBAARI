from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.llm.base import LLMProvider
from app.services.assistant import AssistantService


def get_llm_provider(request: Request) -> LLMProvider:
    provider: LLMProvider = request.app.state.llm_provider
    return provider


def get_assistant_service(
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> AssistantService:
    return AssistantService(llm)


SettingsDep = Annotated[Settings, Depends(get_settings)]
AssistantDep = Annotated[AssistantService, Depends(get_assistant_service)]
