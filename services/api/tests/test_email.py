"""The email providers: a saved .eml file, and the shape of the message."""

from email import message_from_bytes
from pathlib import Path

from showpath_api.mailer.provider import Attachment, ConsoleEmail, Email, build_message
from showpath_api.mailer.templates import Recap, RecapStep, RecapTask, recap_html


def test_message_has_text_html_inline_picture_and_pdf() -> None:
    email = Email(
        "r@example.com",
        "Summary",
        "<p>Hi <img src='cid:p1@showpath'></p>",
        "Hi",
        [
            Attachment("p1.jpeg", b"\xff\xd8\xffpicture", "image/jpeg", inline_id="p1@showpath"),
            Attachment("s.pdf", b"%PDF-1.4", "application/pdf"),
        ],
    )
    parsed = message_from_bytes(bytes(build_message(email, "Showpath <no-reply@x.test>")))
    kinds = [part.get_content_type() for part in parsed.walk()]
    assert {"text/plain", "text/html", "image/jpeg", "application/pdf"} <= set(kinds)
    picture = next(p for p in parsed.walk() if p.get_content_type() == "image/jpeg")
    assert picture["Content-ID"] == "<p1@showpath>"


async def test_console_provider_saves_an_eml_file(tmp_path: Path) -> None:
    await ConsoleEmail(tmp_path, "no-reply@x.test").send(
        Email("r@example.com", "Hi", "<p>x</p>", "x")
    )
    files = list(tmp_path.glob("*.eml"))
    assert len(files) == 1 and b"Subject: Hi" in files[0].read_bytes()


def test_recap_html_escapes_user_text() -> None:
    recap = Recap(
        product="Orvyn PMS",
        customer="<script>x</script>",
        date="16 Dec 2026",
        tasks=[RecapTask("Create a booking", [RecapStep("Click New Booking.")], "done")],
        questions=[("Is <b> ok?", "Yes")],
    )
    html = recap_html(recap)
    assert "<script>" not in html and "&lt;script&gt;" in html and "&lt;b&gt;" in html
