import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from core_shared.config import get_settings
from core_shared.exceptions import UnauthorizedError

_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=1,
)


def hash_password(plain_password: str) -> str:
    """Băm mật khẩu bằng Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Kiểm tra mật khẩu khớp Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False


def sha256_hex(value: str) -> str:
    """Tạo digest SHA-256 hex (64 ký tự) cho Refresh Token và Verification Token."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate_secure_token(num_bytes: int = 32) -> str:
    """Sinh chuỗi ngẫu nhiên mật mã học URL-safe."""
    return secrets.token_urlsafe(num_bytes)


def generate_otp_code(digits: int = 6) -> str:
    """Sinh mã OTP số ngẫu nhiên an toàn mật mã học."""
    upper = 10**digits
    value = secrets.randbelow(upper)
    return f"{value:0{digits}d}"


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: uuid.UUID
    role: str
    jti: str
    token_type: str = "access"
    session_id: uuid.UUID | None = None


def create_access_token(
    *, user_id: uuid.UUID, role: str, session_id: uuid.UUID | None = None
) -> tuple[str, int]:
    """Phát hành JWT Access Token ngắn hạn (mặc định 15 phút) kèm iss, aud, jti, sid."""
    settings = get_settings()
    ttl_seconds = settings.access_token_expire_minutes * 60
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "token_type": "access",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "jti": secrets.token_hex(12),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    if session_id is not None:
        payload["sid"] = str(session_id)
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, ttl_seconds


def decode_access_token(token: str) -> AccessTokenClaims:
    """Giải mã và xác thực chữ ký, issuer, audience, loại token và thời hạn Access Token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["sub", "exp", "iat", "jti", "role"]},
        )
        token_type = str(payload.get("token_type", "access"))
        if token_type != "access":
            raise ValueError("Invalid token_type")
        raw_sid = payload.get("sid")
        sid = uuid.UUID(str(raw_sid)) if raw_sid else None
        return AccessTokenClaims(
            user_id=uuid.UUID(str(payload["sub"])),
            role=str(payload["role"]),
            jti=str(payload["jti"]),
            token_type=token_type,
            session_id=sid,
        )
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise UnauthorizedError(
            code="INVALID_ACCESS_TOKEN",
            message="Phiên đăng nhập không hợp lệ hoặc đã hết hạn.",
        ) from exc
