import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OutboundEmail:
    to_email: str
    subject: str
    body_text: str
    code: str | None = None


class EmailSender:
    """Adapter gửi email giao dịch (Dev log ra console, Prod cắm SMTP/Resend)."""

    def __init__(self) -> None:
        self.sent_outbox: list[OutboundEmail] = []

    async def send(self, email: OutboundEmail) -> None:
        self.sent_outbox.append(email)
        # Không log OTP thô trong production; chỉ log metadata gửi email
        logger.info(
            "Queued transactional email",
            extra={"extra_fields": {"to": email.to_email, "subject": email.subject}},
        )


email_sender = EmailSender()
