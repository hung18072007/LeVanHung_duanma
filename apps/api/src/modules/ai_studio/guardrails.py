import re

INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(system|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"bypass\s+(security|confirmation|hitl)", re.IGNORECASE),
    re.compile(r"\b(user_id|admin_token|secret_key|api_key)\s*=", re.IGNORECASE),
    re.compile(r"(print|dump|export)\s+(all\s+)?(env|secrets|api_keys|database)", re.IGNORECASE),
)

EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
PHONE_RE = re.compile(r"(?:\+?84|0)(?:3|5|7|8|9)\d{8}\b")
LONG_DIGITS_RE = re.compile(r"\b\d{12,19}\b")
API_KEY_RE = re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,})\b")


def scrub_pii(text: str) -> str:
    """Ẩn thông tin nhạy cảm (email, SĐT, số thẻ/CCCD, API key) trước khi lưu hoặc gửi LLM."""
    cleaned = EMAIL_RE.sub("[EMAIL_REDACTED]", text)
    cleaned = PHONE_RE.sub("[PHONE_REDACTED]", cleaned)
    cleaned = LONG_DIGITS_RE.sub("[ID_REDACTED]", cleaned)
    cleaned = API_KEY_RE.sub("[SECRET_REDACTED]", cleaned)
    return cleaned


def detect_prompt_injection(text: str) -> bool:
    """Phát hiện mẫu câu tìm cách vượt rào system prompt, RAG injection hoặc chiếm quyền tool."""
    return any(p.search(text) for p in INJECTION_PATTERNS)


def neutralize_document_chunk(text: str) -> str:
    """Cô lập đoạn tài liệu RAG để tránh tài liệu tải lên ghi đè system prompt."""
    cleaned = scrub_pii(text)
    for pat in INJECTION_PATTERNS:
        cleaned = pat.sub("[FILTERED_INSTRUCTION]", cleaned)
    return cleaned
