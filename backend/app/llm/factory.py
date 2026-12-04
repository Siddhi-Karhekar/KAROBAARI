import httpx

from app.core.config import Settings
from app.llm.base import LLMProvider
from app.llm.sarvam import SarvamChatProvider


def build_http_client(settings: Settings) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=str(settings.sarvam_base_url),
        timeout=httpx.Timeout(settings.llm_timeout_seconds, connect=10.0),
    )


def build_llm_provider(settings: Settings, client: httpx.AsyncClient) -> LLMProvider:
    match settings.llm_provider:
        case "sarvam":
            return SarvamChatProvider(
                client,
                api_key=settings.sarvam_api_key.get_secret_value(),
                model=settings.sarvam_model,
                max_tokens=settings.llm_max_tokens,
                reasoning_effort=settings.sarvam_reasoning_effort,
            )
