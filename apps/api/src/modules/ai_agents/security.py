import ipaddress
import re
from typing import Any
from urllib.parse import urlparse

from core_shared.exceptions import ForbiddenError, ValidationAppError
from modules.users_auth.dependencies import ROLE_PERMISSIONS

SQL_INJECTION_PATTERNS = (
    re.compile(r"\b(DROP|TRUNCATE|ALTER)\s+(TABLE|DATABASE|SCHEMA)\b", re.IGNORECASE),
    re.compile(r"\b(DELETE\s+FROM|UNION\s+ALL\s+SELECT|INSERT\s+INTO)\b", re.IGNORECASE),
    re.compile(r";\s*--", re.IGNORECASE),
)

SHELL_OR_CODE_PATTERNS = (
    re.compile(r"rm\s+-rf\s+/", re.IGNORECASE),
    re.compile(r"\b(subprocess\.|os\.system|eval\(|exec\(|__import__\()", re.IGNORECASE),
    re.compile(r"\b(powershell\.exe|cmd\.exe|/bin/sh|/bin/bash)\b", re.IGNORECASE),
)

PATH_TRAVERSAL_PATTERNS = (
    re.compile(r"\.\.[/\\]\.\."),
    re.compile(r"(/etc/passwd|/etc/shadow|C:\\\\Windows\\\\System32)", re.IGNORECASE),
)


def _walk_strings(value: Any) -> list[str]:
    out: list[str] = []
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for k, v in value.items():
            out.append(str(k))
            out.extend(_walk_strings(v))
    elif isinstance(value, list):
        for item in value:
            out.extend(_walk_strings(item))
    return out


def validate_safe_url_no_ssrf(url_value: str) -> None:
    parsed = urlparse(url_value.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValidationAppError(
            code="UNSAFE_URL_SCHEME",
            message="Chỉ cho phép giao thức HTTP/HTTPS bên ngoài.",
        )
    host = (parsed.hostname or "").lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith(".internal"):
        raise ForbiddenError(
            code="SSRF_BLOCKED",
            message="Không cho phép Agent gọi tới địa chỉ nội bộ (SSRF protection).",
        )
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ForbiddenError(
                code="SSRF_BLOCKED",
                message="Không cho phép truy cập dải IP nội bộ/private.",
            )
    except ValueError:
        pass


def block_dangerous_tool_payload(payload: dict[str, Any]) -> None:
    """Ngăn LLM truyền SQL tùy ý, shell/Python code, path traversal hoặc URL SSRF vào tool."""
    for text in _walk_strings(payload):
        for pat in SQL_INJECTION_PATTERNS:
            if pat.search(text):
                raise ForbiddenError(
                    code="DANGEROUS_SQL_BLOCKED",
                    message="Phát hiện mẫu SQL bị cấm trong tham số thực thi Tool.",
                )
        for pat in SHELL_OR_CODE_PATTERNS:
            if pat.search(text):
                raise ForbiddenError(
                    code="DANGEROUS_CODE_BLOCKED",
                    message="Không cho phép thực thi shell command hoặc code tùy ý qua Tool.",
                )
        for pat in PATH_TRAVERSAL_PATTERNS:
            if pat.search(text):
                raise ForbiddenError(
                    code="PATH_TRAVERSAL_BLOCKED",
                    message="Phát hiện truy cập đường dẫn hệ thống không hợp lệ.",
                )
        for url_match in re.findall(r"https?://[^\s'\"<>]+", text):
            validate_safe_url_no_ssrf(url_match)


def check_user_tool_permission(*, user_role: str, permission_scope: str) -> None:
    """Xác minh role người dùng thỏa mãn permission_scope của Tool hoặc Agent."""
    if user_role in ("ADMIN", "SUPER_ADMIN"):
        return
    if permission_scope in ("USER", ""):
        return
    if permission_scope == "MODERATOR":
        if user_role not in ("MODERATOR", "ADMIN", "SUPER_ADMIN"):
            raise ForbiddenError(
                code="AGENT_ROLE_FORBIDDEN",
                message="Yêu cầu quyền Moderator/Admin để thực thi thao tác này.",
            )
        return
    if permission_scope == "ADMIN":
        raise ForbiddenError(
            code="AGENT_ADMIN_ONLY",
            message="Chỉ Admin mới được phép thực thi thao tác này.",
        )
    perms = ROLE_PERMISSIONS.get(user_role, frozenset())
    if permission_scope not in perms:
        raise ForbiddenError(
            code="TOOL_PERMISSION_DENIED",
            message=f"Tài khoản '{user_role}' không có quyền '{permission_scope}'.",
        )
