"""Sending email, behind one small interface (golden rule 6: providers behind interfaces).

- ConsoleEmail: saves each email as a .eml file (open it with any mail program). Sends nothing.
- SmtpEmail: sends through SMTP. Mailpit locally, Amazon SES in production (SES gives SMTP
  passwords, so no AWS library is needed).
- MemoryEmail: keeps emails in a list, for tests.
"""

import asyncio
import smtplib
import uuid
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path
from typing import Protocol

from showpath_api.config import Settings, get_settings


@dataclass
class Attachment:
    filename: str
    content: bytes
    mime: str  # e.g. "application/pdf"
    inline_id: str | None = None  # set for pictures shown inside the HTML (<img src="cid:...">)


@dataclass
class Email:
    to: str
    subject: str
    html: str
    text: str
    attachments: list[Attachment] = field(default_factory=list)


class EmailError(Exception):
    pass


class EmailProvider(Protocol):
    async def send(self, email: Email) -> None: ...


def build_message(email: Email, sender: str) -> EmailMessage:
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = sender, email.to, email.subject
    message["Message-ID"] = make_msgid(domain="showpath.local")
    message.set_content(email.text)
    message.add_alternative(email.html, subtype="html")
    html_part = message.get_payload()[-1]  # type: ignore[index]
    assert isinstance(html_part, EmailMessage)
    for item in email.attachments:
        main, sub = item.mime.split("/", 1)
        if item.inline_id:
            html_part.add_related(item.content, main, sub, cid=f"<{item.inline_id}>")
        else:
            message.add_attachment(item.content, maintype=main, subtype=sub, filename=item.filename)
    return message


class ConsoleEmail:
    def __init__(self, folder: Path, sender: str) -> None:
        self._folder, self._sender = folder, sender

    async def send(self, email: Email) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / f"{uuid.uuid4().hex}.eml"
        path.write_bytes(bytes(build_message(email, self._sender)))


class SmtpEmail:
    def __init__(self, settings: Settings) -> None:
        self._s = settings

    def _send_now(self, message: EmailMessage) -> None:
        s = self._s
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_username:
                smtp.login(s.smtp_username, s.smtp_password.get_secret_value())
            smtp.send_message(message)

    async def send(self, email: Email) -> None:
        message = build_message(email, self._s.email_from)
        try:
            await asyncio.to_thread(self._send_now, message)  # smtplib is not async
        except (OSError, smtplib.SMTPException) as error:
            raise EmailError(type(error).__name__) from None


class MemoryEmail:
    def __init__(self) -> None:
        self.sent: list[Email] = []

    async def send(self, email: Email) -> None:
        self.sent.append(email)


_override: EmailProvider | None = None


def set_email_provider(provider: EmailProvider | None) -> None:
    """Tests put a MemoryEmail here."""
    global _override
    _override = provider


def get_email_provider() -> EmailProvider:
    if _override is not None:
        return _override
    s = get_settings()
    if s.email_provider == "smtp":
        return SmtpEmail(s)
    return ConsoleEmail(Path(s.email_outbox_dir), s.email_from)
