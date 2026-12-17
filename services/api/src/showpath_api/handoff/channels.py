"""Where the "a customer needs a person" alert goes, behind one interface (golden rule 6).

- SlackChannel: posts to a Slack "Incoming Webhook" URL (secret, only in .env).
- EmailChannel: one email per team member, with OUR page-card picture inside (never the
  customer's screen).
- MemoryChannel: keeps alerts in a list, for tests.

Add a new channel (Teams, WhatsApp, ...) by writing one more class with `name` and `send()`.
"""

from dataclasses import dataclass, field
from html import escape
from typing import Protocol

import httpx

from showpath_api.config import Settings
from showpath_api.mailer.provider import Attachment, Email, EmailError, EmailProvider
from showpath_api.mailer.templates import _button, _layout

PICTURE_ID = "handoff-page@showpath"


class ChannelError(Exception):
    """The alert could not be sent on one channel (plain words, no secrets)."""


@dataclass
class HandoffAlert:
    product: str
    customer: str
    reason: str  # plain words, e.g. "The customer asked for a person"
    summary: str
    last_question: str
    page_title: str | None
    page_picture: bytes | None  # OUR page card screenshot, if the page is known
    join_url: str  # the admin Live meetings page
    recipients: list[str] = field(default_factory=list)  # emails (EmailChannel only)

    @property
    def title(self) -> str:
        return f"{self.customer} needs a person ({self.product})"


class HandoffChannel(Protocol):
    name: str

    async def send(self, alert: HandoffAlert) -> None: ...


class SlackChannel:
    name = "slack"

    def __init__(self, webhook_url: str, client: httpx.AsyncClient | None = None) -> None:
        self._url = webhook_url
        self._client = client

    @staticmethod
    def body(alert: HandoffAlert) -> dict[str, object]:
        lines = [
            f"*{alert.title}*",
            f"Why: {alert.reason}",
            f"Summary: {alert.summary}",
        ]
        if alert.last_question:
            lines.append(f"Last question: {alert.last_question}")
        if alert.page_title:
            lines.append(f"Page: {alert.page_title}")
        lines.append(f"<{alert.join_url}|Open Live meetings and press Join>")
        text = "\n".join(lines)
        return {
            "text": text,
            "blocks": [{"type": "section", "text": {"type": "mrkdwn", "text": text}}],
        }

    async def send(self, alert: HandoffAlert) -> None:
        if not self._url:
            raise ChannelError("Slack webhook URL is not set")
        try:
            if self._client is not None:
                response = await self._client.post(self._url, json=self.body(alert))
            else:
                async with httpx.AsyncClient(timeout=10) as client:
                    response = await client.post(self._url, json=self.body(alert))
        except httpx.HTTPError as error:
            raise ChannelError(f"Slack not reached ({type(error).__name__})") from None
        if response.status_code != 200:
            raise ChannelError(f"Slack answered {response.status_code}")


def alert_email(alert: HandoffAlert, to: str) -> Email:
    rows = [
        f"<p><strong>Why:</strong> {escape(alert.reason)}</p>",
        f"<p><strong>Summary:</strong> {escape(alert.summary)}</p>",
    ]
    if alert.last_question:
        rows.append(f"<p><strong>Last question:</strong> {escape(alert.last_question)}</p>")
    if alert.page_title:
        rows.append(f"<p><strong>Page:</strong> {escape(alert.page_title)}</p>")
    attachments: list[Attachment] = []
    if alert.page_picture:
        kind = "png" if alert.page_picture.startswith(b"\x89PNG") else "jpeg"
        attachments.append(
            Attachment(f"page.{kind}", alert.page_picture, f"image/{kind}", inline_id=PICTURE_ID)
        )
        rows.append(
            f'<p><img src="cid:{PICTURE_ID}" alt="{escape(alert.page_title or "Page")}" '
            'width="540" style="max-width:100%;border-radius:8px;border:1px solid #e4e1f5;"></p>'
        )
    rows.append(_button(alert.join_url, "Open Live meetings"))
    text = "\n".join(
        [
            alert.title,
            f"Why: {alert.reason}",
            f"Summary: {alert.summary}",
            f"Last question: {alert.last_question}" if alert.last_question else "",
            f"Page: {alert.page_title}" if alert.page_title else "",
            f"Join: {alert.join_url}",
        ]
    )
    return Email(
        to=to,
        subject=alert.title,
        html=_layout("A customer needs a person", "".join(rows), alert.product),
        text=text,
        attachments=attachments,
    )


class EmailChannel:
    name = "email"

    def __init__(self, mailer: EmailProvider) -> None:
        self._mailer = mailer

    async def send(self, alert: HandoffAlert) -> None:
        if not alert.recipients:
            raise ChannelError("no team email to send to")
        failed = 0
        for to in alert.recipients:
            try:
                await self._mailer.send(alert_email(alert, to))
            except EmailError:
                failed += 1
        if failed:
            raise ChannelError(f"{failed} of {len(alert.recipients)} emails not sent")


class MemoryChannel:
    def __init__(self, name: str = "memory") -> None:
        self.name = name
        self.sent: list[HandoffAlert] = []

    async def send(self, alert: HandoffAlert) -> None:
        self.sent.append(alert)


def build_channels(settings: Settings, mailer: EmailProvider) -> list[HandoffChannel]:
    channels: list[HandoffChannel] = []
    for name in settings.handoff_channels:
        if name == "email":
            channels.append(EmailChannel(mailer))
        elif name == "slack":
            channels.append(SlackChannel(settings.slack_webhook_url.get_secret_value()))
    return channels
