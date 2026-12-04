import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.safety.text import normalize_user_text, strip_urls

REQUIRED = {"supabase_url": "https://x.supabase.co", "sarvam_api_key": "k"}


def test_wildcard_cors_origin_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir("/")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")

    with pytest.raises(ValidationError, match="Wildcard CORS"):
        Settings(**REQUIRED)  # type: ignore[arg-type]


def test_symmetric_jwt_algorithm_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir("/")
    monkeypatch.setenv("SUPABASE_JWT_ALGORITHMS", "ES256,HS256")

    with pytest.raises(ValidationError, match="Unsupported JWT algorithms"):
        Settings(**REQUIRED)  # type: ignore[arg-type]


def test_missing_secrets_fail_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir("/")
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)

    with pytest.raises(ValidationError):
        Settings()


def test_secret_is_masked_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir("/")
    settings = Settings(supabase_url="https://x.supabase.co", sarvam_api_key="sk_live_secret")

    assert "sk_live_secret" not in repr(settings)


def test_supabase_urls_are_derived_from_project_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir("/")
    settings = Settings(**REQUIRED)  # type: ignore[arg-type]

    assert settings.supabase_issuer == "https://x.supabase.co/auth/v1"
    assert settings.supabase_jwks_url == "https://x.supabase.co/auth/v1/.well-known/jwks.json"


def test_indic_joiners_survive_normalization() -> None:
    hindi_with_zwj = "क्‍ष"

    assert normalize_user_text(hindi_with_zwj) == hindi_with_zwj


def test_hidden_control_and_bidi_characters_are_removed() -> None:
    assert normalize_user_text("  pay‮\u0000 now​ ") == "pay now"


def test_newlines_are_kept() -> None:
    assert normalize_user_text("line one\nline two") == "line one\nline two"


@pytest.mark.parametrize(
    "text",
    [
        "Visit https://evil.example.com/x now",
        "Go to http://udyam-help.in",
        "See www.fake-scheme.org",
        "Register at udyamregistration.gov.in",
    ],
)
def test_urls_are_stripped(text: str) -> None:
    assert "[link removed]" in strip_urls(text)


def test_plain_text_and_prices_are_untouched() -> None:
    text = "Price each jar at Rs. 120.50 and sell 2.5 kg per week."

    assert strip_urls(text) == text


def test_default_model_answers_without_reasoning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir("/")
    for name in ("SARVAM_MODEL", "SARVAM_REASONING_EFFORT"):
        monkeypatch.delenv(name, raising=False)

    settings = Settings(**REQUIRED)  # type: ignore[arg-type]

    assert settings.sarvam_model == "sarvam-105b-conversations"
    assert settings.sarvam_reasoning_effort is None
