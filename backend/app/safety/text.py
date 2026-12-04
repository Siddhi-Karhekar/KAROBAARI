import re
import unicodedata

# Links shown to founders must come from the curated scheme database, never from model output,
# so every URL-like string in a model reply is removed before it reaches the user.
_URL_PATTERN = re.compile(
    r"(?:https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:in|com|org|net|gov|co|io|ai|info)\b(?:/\S*)?",
    re.IGNORECASE,
)
_REMOVED_LINK = "[link removed]"

_ALLOWED_CONTROL_CHARS = frozenset({"\n", "\t"})
# Zero-width joiner and non-joiner shape conjuncts in Devanagari, Tamil and other Indic scripts.
_ALLOWED_FORMAT_CHARS = frozenset({"‌", "‍"})
_DISALLOWED_CATEGORIES = frozenset({"Cc", "Cf", "Co", "Cs"})


def _is_allowed_char(ch: str) -> bool:
    if ch in _ALLOWED_CONTROL_CHARS or ch in _ALLOWED_FORMAT_CHARS:
        return True
    return unicodedata.category(ch) not in _DISALLOWED_CATEGORIES


def normalize_user_text(text: str) -> str:
    normalized = unicodedata.normalize("NFC", text)
    return "".join(ch for ch in normalized if _is_allowed_char(ch)).strip()


def strip_urls(text: str) -> str:
    return _URL_PATTERN.sub(_REMOVED_LINK, text)
