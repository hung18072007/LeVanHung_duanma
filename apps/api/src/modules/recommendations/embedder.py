import hashlib
import math
import re

VECTOR_DIM = 64
_TOKEN_RE = re.compile(r"[a-zA-Z0-9À-ỹ_#]{2,40}")


def embed_text(text: str, *, post_type: str = "") -> list[float]:
    """Tạo vector nhúng 64 chiều chuẩn hóa L2 từ nội dung, hashtag và loại bài đăng."""
    vec = [0.0] * VECTOR_DIM
    tokens = _TOKEN_RE.findall(text.lower())
    if post_type:
        tokens.append(f"__type_{post_type.lower()}__")

    # Thêm bigram nhẹ để nắm bắt ngữ cảnh cụm từ tiếng Việt
    bigrams = [f"{tokens[i]}_{tokens[i + 1]}" for i in range(max(0, len(tokens) - 1))]
    all_features = tokens + bigrams
    if not all_features:
        vec[0] = 1.0
        return vec

    for feat in all_features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % VECTOR_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        weight = 2.0 if feat.startswith("#") else 1.0
        vec[bucket] += sign * weight

    return normalize_vector(vec)


def normalize_vector(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return [0.0] * len(vec)
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return float(sum(x * y for x, y in zip(a, b, strict=True)))


def merge_weighted_vectors(items: list[tuple[list[float], float]]) -> list[float]:
    if not items:
        return [0.0] * VECTOR_DIM
    acc = [0.0] * VECTOR_DIM
    for vec, weight in items:
        if len(vec) != VECTOR_DIM or weight <= 0:
            continue
        for i, val in enumerate(vec):
            acc[i] += val * weight
    return normalize_vector(acc)
