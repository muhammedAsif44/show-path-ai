"""A calendar invite (.ics file, RFC 5545). Plain text, so no package is needed.

Mail programs (Gmail, Outlook, Apple Mail) show it with an "Add to calendar" button.
"""

from datetime import UTC, datetime


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _time(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _fold(line: str) -> str:
    """Lines longer than 75 characters continue on the next line, starting with a space."""
    parts = [line[i : i + 73] for i in range(0, len(line), 73)] or [""]
    return "\r\n ".join(parts)


def calendar_invite(
    uid: str,
    start: datetime,
    end: datetime,
    title: str,
    description: str,
    url: str,
    organizer: str,
    attendee: str,
) -> bytes:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Showpath//Booking//EN",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:{uid}@showpath",
        f"DTSTAMP:{_time(datetime.now(UTC))}",
        f"DTSTART:{_time(start)}",
        f"DTEND:{_time(end)}",
        f"SUMMARY:{_escape(title)}",
        f"DESCRIPTION:{_escape(description)}",
        f"URL:{url}",
        f"LOCATION:{_escape(url)}",
        f"ORGANIZER:mailto:{organizer}",
        f"ATTENDEE;ROLE=REQ-PARTICIPANT;RSVP=FALSE:mailto:{attendee}",
        "BEGIN:VALARM",
        "TRIGGER:-PT15M",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{_escape(title)}",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return ("\r\n".join(_fold(line) for line in lines) + "\r\n").encode("utf-8")
