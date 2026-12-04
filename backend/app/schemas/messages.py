from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LanguageCode = Literal["hi-IN", "ta-IN", "en-IN"]


class MessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=10_000)
    language: LanguageCode = "hi-IN"


class MessageResponse(BaseModel):
    reply: str
    language: LanguageCode
    model: str
