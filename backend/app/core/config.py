from enum import StrEnum
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Karobaari API"
    environment: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"

    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1"]
    )

    supabase_url: HttpUrl
    supabase_jwt_audience: str = "authenticated"
    supabase_jwt_algorithms: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["ES256", "RS256"]
    )

    llm_provider: Literal["sarvam"] = "sarvam"
    sarvam_api_key: SecretStr
    sarvam_base_url: HttpUrl = HttpUrl("https://api.sarvam.ai")
    sarvam_model: str = "sarvam-105b-conversations"
    sarvam_reasoning_effort: Literal["none", "low", "medium", "high", "max"] | None = None
    llm_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    llm_max_tokens: int = Field(default=1024, gt=0, le=8192)

    rate_limit_default: str = "60/minute"
    rate_limit_messages: str = "20/minute"
    max_message_chars: int = Field(default=2000, gt=0, le=10_000)

    @field_validator(
        "cors_allowed_origins", "allowed_hosts", "supabase_jwt_algorithms", mode="before"
    )
    @classmethod
    def split_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def reject_wildcard_origin(cls, origins: list[str]) -> list[str]:
        if "*" in origins:
            raise ValueError("Wildcard CORS origin is not allowed; list explicit origins.")
        return origins

    @field_validator("supabase_jwt_algorithms")
    @classmethod
    def reject_symmetric_or_none_algorithms(cls, algorithms: list[str]) -> list[str]:
        allowed = {"ES256", "RS256", "EdDSA"}
        invalid = set(algorithms) - allowed
        if invalid:
            raise ValueError(f"Unsupported JWT algorithms: {sorted(invalid)}")
        return algorithms

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @property
    def supabase_issuer(self) -> str:
        return f"{str(self.supabase_url).rstrip('/')}/auth/v1"

    @property
    def supabase_jwks_url(self) -> str:
        return f"{self.supabase_issuer}/.well-known/jwks.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
