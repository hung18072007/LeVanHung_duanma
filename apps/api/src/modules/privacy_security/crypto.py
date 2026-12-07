import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse

from cryptography.fernet import Fernet, InvalidToken

from core_shared.config import get_settings

_RECOVERY_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _mfa_fernet() -> Fernet:
    settings = get_settings()
    digest = hashlib.sha256(f"vyro-mfa-aead:{settings.jwt_secret_key}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_totp_secret(secret: str) -> str:
    """Mã hóa TOTP secret bằng Fernet AEAD trước khi lưu database."""
    return _mfa_fernet().encrypt(secret.encode("utf-8")).decode("ascii")


def decrypt_totp_secret(token: str) -> str | None:
    """Giải mã TOTP secret (trả None nếu token hỏng hoặc sai khóa)."""
    try:
        return _mfa_fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def generate_totp_secret() -> str:
    """Sinh bí mật TOTP 160-bit chuẩn RFC 4226 / RFC 6238 (Base32)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def build_otpauth_uri(*, secret: str, account_name: str, issuer: str = "VYRO") -> str:
    """Tạo otpauth URI tương thích Google Authenticator / Authy / 1Password."""
    label = urllib.parse.quote(f"{issuer}:{account_name}")
    params = urllib.parse.urlencode(
        {
            "secret": secret,
            "issuer": issuer,
            "algorithm": "SHA1",
            "digits": 6,
            "period": 30,
        }
    )
    return f"otpauth://totp/{label}?{params}"


def _totp_at(secret: str, counter: int) -> str:
    padded = secret.strip().upper()
    rem = len(padded) % 8
    if rem:
        padded += "=" * (8 - rem)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code_int:06d}"


def generate_totp_code(secret: str, *, for_time: float | None = None) -> str:
    """Sinh mã TOTP 6 chữ số tại thời điểm hiện tại (bước 30 giây)."""
    ts = time.time() if for_time is None else for_time
    return _totp_at(secret, int(ts // 30))


def verify_totp_code(secret: str, code: str, *, window: int = 1) -> bool:
    """Xác thực mã TOTP 6 chữ số an toàn (constant-time, lệch ±1 bước 30s)."""
    clean = code.strip().replace(" ", "")
    if len(clean) != 6 or not clean.isdigit():
        return False
    now_counter = int(time.time() // 30)
    for delta in range(-window, window + 1):
        expected = _totp_at(secret, now_counter + delta)
        if hmac.compare_digest(clean, expected):
            return True
    return False


def generate_recovery_codes(count: int = 8) -> list[str]:
    """Sinh bộ mã khôi phục dùng một lần dạng XXXX-XXXX."""
    codes: list[str] = []
    for _ in range(count):
        left = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(4))
        right = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(4))
        codes.append(f"{left}-{right}")
    return codes


def summarize_device(user_agent: str | None, device_info: str | None = None) -> str:
    """Tạo nhãn thiết bị tối giản (không lưu fingerprint xâm phạm quyền riêng tư)."""
    raw = (device_info or user_agent or "").strip()
    if not raw:
        return "Thiết bị không xác định"
    low = raw.lower()
    if "edg/" in low:
        browser = "Edge"
    elif "chrome/" in low and "safari/" in low:
        browser = "Chrome"
    elif "firefox/" in low:
        browser = "Firefox"
    elif "safari/" in low:
        browser = "Safari"
    elif "curl" in low or "httpx" in low or "python" in low:
        browser = "API Client"
    else:
        browser = raw[:40]

    if "windows" in low:
        os_name = "Windows"
    elif "iphone" in low or "ipad" in low or "ios" in low:
        os_name = "iOS"
    elif "android" in low:
        os_name = "Android"
    elif "mac os" in low or "macintosh" in low:
        os_name = "macOS"
    elif "linux" in low:
        os_name = "Linux"
    else:
        os_name = ""

    return f"{browser} · {os_name}" if os_name else browser


def sign_local_media_token(*, media_id: str, variant_type: str, expires_ts: int) -> str:
    """Ký HMAC-SHA256 cho URL tải media/export riêng tư có thời hạn."""
    settings = get_settings()
    msg = f"{media_id}:{variant_type}:{expires_ts}".encode()
    return hmac.new(settings.jwt_secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_local_media_token(
    *, media_id: str, variant_type: str, expires_ts: int, signature: str
) -> bool:
    """Kiểm tra chữ ký HMAC và thời hạn hết hạn của private download URL."""
    if expires_ts < int(time.time()):
        return False
    expected = sign_local_media_token(
        media_id=media_id, variant_type=variant_type, expires_ts=expires_ts
    )
    return hmac.compare_digest(expected, signature)
