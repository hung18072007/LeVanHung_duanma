import math
import socket
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from core_shared.config import get_settings

TERMINAL_REJECTED_STATES = frozenset({"FAILED", "REJECTED", "DELETED"})

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "INITIATED": frozenset({"PENDING_UPLOAD", "UPLOADING", "FAILED", "REJECTED", "DELETED"}),
    "PENDING_UPLOAD": frozenset({"UPLOADING", "QUEUED", "FAILED", "REJECTED", "DELETED"}),
    "UPLOADING": frozenset({"UPLOADED", "QUEUED", "VALIDATING", "FAILED", "REJECTED", "DELETED"}),
    "UPLOADED": frozenset({"QUEUED", "VALIDATING", "PROCESSING", "FAILED", "REJECTED", "DELETED"}),
    "QUEUED": frozenset({"VALIDATING", "PROCESSING", "FAILED", "REJECTED", "DELETED"}),
    "VALIDATING": frozenset({"PROCESSING", "FAILED", "REJECTED", "DELETED"}),
    "PROCESSING": frozenset({"READY", "FAILED", "REJECTED", "DELETED"}),
    "READY": frozenset({"DELETED"}),
    "FAILED": frozenset({"DELETED"}),
    "REJECTED": frozenset({"DELETED"}),
    "DELETED": frozenset(),
}


def validate_media_transition(current_status: str, next_status: str) -> None:
    if current_status == next_status:
        return
    allowed = ALLOWED_TRANSITIONS.get(current_status, frozenset())
    if next_status not in allowed:
        raise ValueError(f"Invalid media state transition: {current_status} -> {next_status}")


ALLOWED_AUDIO_MIMES = frozenset(
    {"audio/webm", "audio/ogg", "audio/mpeg", "audio/wav", "audio/mp4", "audio/x-m4a"}
)
ALLOWED_DOCUMENT_MIMES = frozenset(
    {
        "application/pdf",
        "text/plain",
        "text/csv",
        "text/markdown",
        "application/json",
        "application/zip",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    }
)
ALLOWED_DOCUMENT_EXTS = frozenset(
    {".pdf", ".txt", ".csv", ".md", ".json", ".zip", ".docx", ".xlsx", ".pptx"}
)
DANGEROUS_EXTENSIONS = frozenset(
    {
        ".exe",
        ".bat",
        ".cmd",
        ".sh",
        ".ps1",
        ".vbs",
        ".js",
        ".mjs",
        ".cjs",
        ".html",
        ".htm",
        ".svg",
        ".msi",
        ".dll",
        ".php",
        ".py",
        ".jar",
    }
)


def is_safe_document_filename(filename: str) -> bool:
    name_lower = filename.strip().lower()
    if not name_lower:
        return False
    parts = [p for p in name_lower.split(".") if p]
    if len(parts) < 2:
        return False
    for part in parts[1:]:
        if f".{part}" in DANGEROUS_EXTENSIONS:
            return False
    return f".{parts[-1]}" in ALLOWED_DOCUMENT_EXTS


def detect_magic_mime(header: bytes) -> str | None:
    """Nhận diện MIME thực tế qua Magic Bytes (không tin phần mở rộng hay header client)."""
    if len(header) < 4:
        return None
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE":
        return "audio/wav"
    if header.startswith(b"OggS"):
        return "audio/ogg"
    if header.startswith(b"ID3") or (
        len(header) >= 2 and header[0] == 0xFF and (header[1] & 0xE0) == 0xE0
    ):
        return "audio/mpeg"
    if header[:4] == b"\x1a\x45\xdf\xa3":
        return "video/webm"
    if len(header) >= 12 and header[4:8] == b"ftyp":
        brand = header[8:12]
        if brand == b"qt  ":
            return "video/quicktime"
        if brand == b"M4A ":
            return "audio/mp4"
        return "video/mp4"
    return None


def compute_aspect_ratio(width: int | None, height: int | None) -> str | None:
    if not width or not height or width <= 0 or height <= 0:
        return None
    divisor = math.gcd(width, height)
    return f"{width // divisor}:{height // divisor}"


@dataclass(frozen=True, slots=True)
class MalwareScanResult:
    status: Literal["CLEAN", "INFECTED", "SKIPPED_UNAVAILABLE", "ERROR"]
    detail: str | None = None


def scan_file_for_malware(file_path: Path) -> MalwareScanResult:
    """Quét file trong vùng cách ly qua ClamAV clamd INSTREAM nếu được cấu hình.

    Chính sách trung thực & fail-safe:
    - Nếu chưa cấu hình CLAMAV_HOST: trả `SKIPPED_UNAVAILABLE` (hoặc chặn nếu fail-closed=True).
    - Nếu ClamAV phát hiện virus hoặc gặp lỗi kết nối khi đã bật: không cho công khai file.
    """
    settings = get_settings()
    if not settings.clamav_host:
        if settings.media_fail_closed_on_missing_scanner:
            return MalwareScanResult(
                status="ERROR",
                detail="Trình quét mã độc chưa sẵn sàng (chế độ fail-closed).",
            )
        return MalwareScanResult(
            status="SKIPPED_UNAVAILABLE",
            detail="ClamAV chưa được cấu hình trong môi trường hiện tại.",
        )

    try:
        with socket.create_connection(
            (settings.clamav_host, settings.clamav_port), timeout=15
        ) as sock:
            sock.sendall(b"zINSTREAM\0")
            with file_path.open("rb") as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
                    sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(struct.pack("!I", 0))
            response = sock.recv(1024).decode("utf-8", errors="ignore").strip("\x00\n ")
        if "FOUND" in response:
            return MalwareScanResult(status="INFECTED", detail=response)
        if response.endswith("OK"):
            return MalwareScanResult(status="CLEAN", detail=response)
        return MalwareScanResult(status="ERROR", detail=response or "Phản hồi scanner không hợp lệ")
    except Exception as exc:
        return MalwareScanResult(status="ERROR", detail=f"Lỗi kết nối ClamAV: {exc}")
