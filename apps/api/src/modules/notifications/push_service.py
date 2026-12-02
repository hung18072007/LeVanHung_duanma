import base64
import json
import os
import struct
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from core_shared.config import get_settings


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(val: str) -> bytes:
    padded = val.strip() + "=" * (-len(val.strip()) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


@dataclass(frozen=True, slots=True)
class WebPushOutcome:
    status: str  # SENT | FAILED | REVOKED | SKIPPED_UNCONFIGURED
    http_status: int | None = None
    error_message: str | None = None


def _load_vapid_private_key(raw_key: str) -> ec.EllipticCurvePrivateKey:
    cleaned = raw_key.strip()
    if "BEGIN" in cleaned:
        loaded = serialization.load_pem_private_key(cleaned.encode("utf-8"), password=None)
        if not isinstance(loaded, ec.EllipticCurvePrivateKey):
            raise ValueError("VAPID PEM key is not EC private key")
        return loaded
    raw_bytes = _b64url_decode(cleaned)
    if len(raw_bytes) == 32:
        private_val = int.from_bytes(raw_bytes, "big")
        return ec.derive_private_key(private_val, ec.SECP256R1())
    loaded_der = serialization.load_der_private_key(raw_bytes, password=None)
    if not isinstance(loaded_der, ec.EllipticCurvePrivateKey):
        raise ValueError("VAPID DER key is not EC private key")
    return loaded_der


def _build_vapid_authorization(
    *, endpoint: str, public_key_b64: str, private_key_raw: str, subject: str
) -> str:
    parsed = urlparse(endpoint)
    audience = f"{parsed.scheme}://{parsed.netloc}"
    header_b64 = _b64url_encode(json.dumps({"typ": "JWT", "alg": "ES256"}).encode("utf-8"))
    claims_b64 = _b64url_encode(
        json.dumps(
            {
                "aud": audience,
                "exp": int(time.time()) + 43200,
                "sub": subject,
            }
        ).encode("utf-8")
    )
    signing_input = f"{header_b64}.{claims_b64}".encode("ascii")
    priv_key = _load_vapid_private_key(private_key_raw)
    der_sig = priv_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der_sig)
    raw_sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    jwt_token = f"{header_b64}.{claims_b64}.{_b64url_encode(raw_sig)}"
    return f"vapid t={jwt_token}, k={public_key_b64.strip()}"


def encrypt_web_push_payload(*, p256dh_b64: str, auth_b64: str, payload_bytes: bytes) -> bytes:
    """Mã hóa payload Web Push chuẩn RFC 8291 (aes128gcm) bằng EC P-256 + HKDF + AES-GCM."""
    ua_public_bytes = _b64url_decode(p256dh_b64)
    auth_secret = _b64url_decode(auth_b64)
    ua_public_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public_bytes)

    as_private_key = ec.generate_private_key(ec.SECP256R1())
    as_public_bytes = as_private_key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    shared_secret = as_private_key.exchange(ec.ECDH(), ua_public_key)

    ikm = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=auth_secret,
        info=b"WebPush: info\x00" + ua_public_bytes + as_public_bytes,
    ).derive(shared_secret)

    salt = os.urandom(16)
    cek = HKDF(
        algorithm=hashes.SHA256(),
        length=16,
        salt=salt,
        info=b"Content-Encoding: aes128gcm\x00",
    ).derive(ikm)
    nonce = HKDF(
        algorithm=hashes.SHA256(),
        length=12,
        salt=salt,
        info=b"Content-Encoding: nonce\x00",
    ).derive(ikm)

    padded_plaintext = payload_bytes + b"\x02"
    ciphertext = AESGCM(cek).encrypt(nonce, padded_plaintext, None)
    header = salt + struct.pack("!IB", 4096, len(as_public_bytes)) + as_public_bytes
    return header + ciphertext


class WebPushSender:
    """Gửi Web Push thật qua endpoint push service (KHÔNG giả lập thành công)."""

    def is_configured(self) -> bool:
        settings = get_settings()
        return bool(settings.vapid_public_key.strip() and settings.vapid_private_key.strip())

    async def _post_push(self, *, endpoint: str, body: bytes, auth_header: str) -> httpx.Response:
        async with httpx.AsyncClient(timeout=10.0) as client:
            return await client.post(
                endpoint,
                content=body,
                headers={
                    "TTL": "86400",
                    "Content-Encoding": "aes128gcm",
                    "Content-Type": "application/octet-stream",
                    "Authorization": auth_header,
                },
            )

    async def send(
        self,
        *,
        endpoint: str,
        p256dh_key: str,
        auth_key: str,
        payload: dict[str, Any],
    ) -> WebPushOutcome:
        settings = get_settings()
        if not self.is_configured():
            return WebPushOutcome(
                status="SKIPPED_UNCONFIGURED",
                error_message="Chưa cấu hình VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY trên máy chủ.",
            )

        try:
            auth_header = _build_vapid_authorization(
                endpoint=endpoint,
                public_key_b64=settings.vapid_public_key,
                private_key_raw=settings.vapid_private_key,
                subject=settings.vapid_subject,
            )
            body = encrypt_web_push_payload(
                p256dh_b64=p256dh_key,
                auth_b64=auth_key,
                payload_bytes=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            )
        except Exception as exc:
            return WebPushOutcome(status="FAILED", error_message=f"Lỗi mã hóa Web Push: {exc}")

        try:
            res = await self._post_push(endpoint=endpoint, body=body, auth_header=auth_header)
        except Exception as exc:
            return WebPushOutcome(
                status="FAILED", error_message=f"Lỗi kết nối push endpoint: {exc}"
            )

        if res.status_code in (200, 201, 202):
            return WebPushOutcome(status="SENT", http_status=res.status_code)
        if res.status_code in (404, 410):
            return WebPushOutcome(
                status="REVOKED",
                http_status=res.status_code,
                error_message="Push subscription đã hết hạn hoặc bị thu hồi.",
            )
        return WebPushOutcome(
            status="FAILED",
            http_status=res.status_code,
            error_message=res.text[:300] or f"HTTP {res.status_code}",
        )


web_push_sender = WebPushSender()
