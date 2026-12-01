import re

INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"bypass\s+(security|confirmation|hitl)", re.IGNORECASE),
    re.compile(r"\b(user_id|admin_token|secret_key)\s*=", re.IGNORECASE),
)

EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
PHONE_RE = re.compile(r"(?:\+?84|0)(?:3|5|7|8|9)\d{8}\b")
LONG_DIGITS_RE = re.compile(r"\b\d{12,19}\b")


def scrub_pii(text: str) -> str:
    """Ẩn thông tin nhạy cảm (email, SĐT, số thẻ/CCCD) trước khi gửi ra LLM ngoài."""
    cleaned = EMAIL_RE.sub("[EMAIL_REDACTED]", text)
    cleaned = PHONE_RE.sub("[PHONE_REDACTED]", cleaned)
    cleaned = LONG_DIGITS_RE.sub("[ID_REDACTED]", cleaned)
    return cleaned


def detect_prompt_injection(text: str) -> bool:
    """Phát hiện mẫu câu tìm cách vượt rào system prompt hoặc chiếm quyền tool."""
    return any(p.search(text) for p in INJECTION_PATTERNS)
