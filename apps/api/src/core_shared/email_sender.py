import asyncio
import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from core_shared.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OutboundEmail:
    to_email: str
    subject: str
    body_text: str
    code: str | None = None


class EmailSender:
    """Adapter gửi email giao dịch (SMTP khi được cấu hình, dev/test fallback outbox)."""

    def __init__(self) -> None:
        self.sent_outbox: list[OutboundEmail] = []

    @staticmethod
    def _send_smtp_sync(email: OutboundEmail) -> None:
        settings = get_settings()
        msg = EmailMessage()
        msg["Subject"] = email.subject
        msg["From"] = settings.smtp_from
        msg["To"] = email.to_email
        msg.set_content(email.body_text)

        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
            if settings.smtp_use_tls:
                client.starttls()
            if settings.smtp_user:
                client.login(settings.smtp_user, settings.smtp_password)
            client.send_message(msg)

    async def send(self, email: OutboundEmail) -> None:
        self.sent_outbox.append(email)
        settings = get_settings()
        if settings.smtp_host and settings.app_env != "test":
            try:
                await asyncio.to_thread(self._send_smtp_sync, email)
            except Exception:
                logger.warning(
                    "SMTP delivery failed; email retained in outbox",
                    extra={"extra_fields": {"to": email.to_email, "subject": email.subject}},
                )
        # Không log OTP thô trong production; chỉ log metadata gửi email
        logger.info(
            "Queued transactional email",
            extra={"extra_fields": {"to": email.to_email, "subject": email.subject}},
        )


email_sender = EmailSender()
