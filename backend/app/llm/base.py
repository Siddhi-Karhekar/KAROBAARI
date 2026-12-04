from dataclasses import dataclass
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class Completion:
    text: str
    model: str


class LLMProviderError(Exception):
    pass


class LLMProvider(Protocol):
    async def complete(self, messages: list[ChatMessage]) -> Completion: ...
