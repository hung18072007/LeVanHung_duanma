import re
import unicodedata
from dataclasses import dataclass

_MULTI_SPACE_RE = re.compile(r"\s+")
_TOKEN_SPLIT_RE = re.compile(r"[a-zA-Z0-9_\u00C0-\u1EF9]+", re.UNICODE)


def strip_vietnamese_diacritics(text: str) -> str:
    """Chuyển chuỗi tiếng Việt có dấu sang không dấu nhưng giữ nguyên khoảng trắng & cấu trúc từ."""
    nfd = unicodedata.normalize("NFD", text)
    no_marks = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return no_marks.replace("đ", "d").replace("Đ", "D")


def normalize_unicode(text: str) -> str:
    """Chuẩn hóa NFC, cắt khoảng trắng dư thừa."""
    cleaned = unicodedata.normalize("NFC", text or "")
    return _MULTI_SPACE_RE.sub(" ", cleaned).strip()


def fold_for_matching(text: str) -> str:
    """Chuẩn hóa không dấu + lowercase để so khớp tiếng Việt có dấu / không dấu."""
    return _MULTI_SPACE_RE.sub(
        " ", strip_vietnamese_diacritics(normalize_unicode(text)).lower()
    ).strip()


def extract_tokens(text: str) -> list[str]:
    """Tách token duy nhất giữ thứ tự cho indexing & multi-term ranking."""
    seen: list[str] = []
    seen_set: set[str] = set()
    for raw in _TOKEN_SPLIT_RE.findall(fold_for_matching(text)):
        if raw and raw not in seen_set:
            seen_set.add(raw)
            seen.append(raw)
    return seen


def edit_distance_le_one(a: str, b: str) -> bool:
    """Kiểm tra nhanh lỗi gõ nhầm tối đa 1 ký tự (an toàn với từ >= 4 ký tự)."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if min(la, lb) < 4 or abs(la - lb) > 1:
        return False
    if la == lb:
        return sum(1 for ca, cb in zip(a, b, strict=True) if ca != cb) <= 1
    shorter, longer = (a, b) if la < lb else (b, a)
    i = j = diffs = 0
    while i < len(shorter) and j < len(longer):
        if shorter[i] == longer[j]:
            i += 1
            j += 1
        else:
            diffs += 1
            if diffs > 1:
                return False
            j += 1
    return True


@dataclass(frozen=True, slots=True)
class ProcessedQuery:
    raw: str
    normalized_nfc: str
    exact_lower: str
    folded: str
    folded_no_hash: str
    tokens: list[str]
    is_hashtag_query: bool
    is_handle_query: bool


def process_search_query(raw_query: str) -> ProcessedQuery:
    """Xử lý truy vấn tìm kiếm chuẩn hóa Unicode, tiếng Việt và tiền tố #/@."""
    trimmed = normalize_unicode(raw_query)[:120]
    exact_lower = trimmed.lower()
    is_hashtag = exact_lower.startswith("#")
    is_handle = exact_lower.startswith("@")
    clean_no_prefix = trimmed.lstrip("#@").strip()
    folded = fold_for_matching(trimmed)
    folded_no_hash = fold_for_matching(clean_no_prefix)
    tokens = extract_tokens(clean_no_prefix)
    return ProcessedQuery(
        raw=trimmed,
        normalized_nfc=trimmed,
        exact_lower=exact_lower,
        folded=folded,
        folded_no_hash=folded_no_hash,
        tokens=tokens,
        is_hashtag_query=is_hashtag,
        is_handle_query=is_handle,
    )
