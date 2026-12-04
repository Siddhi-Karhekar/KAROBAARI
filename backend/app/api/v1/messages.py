from fastapi import APIRouter, HTTPException, Request, Response, status

from app.api.dependencies import AssistantDep, SettingsDep
from app.auth.dependencies import CurrentUser
from app.core.rate_limit import limiter, messages_rate_limit
from app.safety.text import normalize_user_text
from app.schemas.messages import MessageRequest, MessageResponse

router = APIRouter(prefix="/messages", tags=["messages"])


@router.post("", response_model=MessageResponse)
@limiter.limit(messages_rate_limit)
async def send_message(
    request: Request,
    response: Response,
    body: MessageRequest,
    user: CurrentUser,
    assistant: AssistantDep,
    settings: SettingsDep,
) -> MessageResponse:
    text = normalize_user_text(body.text)
    if not text:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Message is empty.")
    if len(text) > settings.max_message_chars:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Message is too long. Keep it under {settings.max_message_chars} characters.",
        )
    return await assistant.reply(user, text, body.language)
