import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 15


class EmailSendError(Exception):
    """The email could not be sent. The message is safe to show and never holds secrets."""


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    body: str
    reply_to: str | None = None


class EmailSender(Protocol):
    def send(self, email: OutgoingEmail) -> None:
        """Send the email, or raise EmailSendError."""


def _validate(email: OutgoingEmail) -> None:
    """Line breaks in a header would let someone inject extra headers such as Bcc."""
    for value in (email.to, email.subject, email.reply_to):
        if value and ("\n" in value or "\r" in value):
            raise EmailSendError("The email contains invalid characters")


class ConsoleEmailSender:
    """Development backend. It only logs the email, so nothing is ever really sent."""

    def send(self, email: OutgoingEmail) -> None:
        _validate(email)
        logger.info(
            "Email not sent (console backend). To: %s | Subject: %s", email.to, email.subject
        )
        


class SmtpEmailSender:
    """Sends through any SMTP server using STARTTLS, which is normally port 587."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str,
        password: str,
        from_address: str,
        use_tls: bool,
    ) -> None:
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._from_address = from_address
        self._use_tls = use_tls

    def send(self, email: OutgoingEmail) -> None:
        _validate(email)
        message = EmailMessage()
        message["From"] = self._from_address
        message["To"] = email.to
        message["Subject"] = email.subject
        if email.reply_to:
            message["Reply-To"] = email.reply_to
        message.set_content(email.body)

        try:
            with smtplib.SMTP(self._host, self._port, timeout=SMTP_TIMEOUT_SECONDS) as server:
                if self._use_tls:
                    server.starttls(context=ssl.create_default_context())
                if self._username:
                    server.login(self._username, self._password)
                server.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            # Log only the error type. The text of the error can contain credentials.
            logger.warning("SMTP send failed: %s", type(exc).__name__)
            raise EmailSendError(
                f"The mail server could not deliver the email ({type(exc).__name__})"
            ) from None


def build_email_sender(settings: Settings) -> EmailSender:
    if settings.email_backend == "smtp":
        return SmtpEmailSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password.get_secret_value(),
            from_address=settings.email_from,
            use_tls=settings.smtp_use_tls,
        )
    return ConsoleEmailSender()