"""The HTML of every email Showpath sends. Brand: Poppins, violet #5B47FB, ink #14122B,
coral #FF6B4A, mint #14B88F, background #F7F6FD.

Emails use tables and inline styles because many mail programs ignore <style> blocks.
Every value put into the HTML goes through html.escape (names and answers are user data).
"""

from dataclasses import dataclass, field
from html import escape

VIOLET, INK, BG = "#5B47FB", "#14122B", "#F7F6FD"
MINT = "#0A7357"  # dark mint: the brand mint is too pale for small text (WCAG AA)
FONT = "Poppins, 'Segoe UI', Arial, sans-serif"


def _layout(title: str, body: str, product: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{escape(title)}</title></head>
<body style="margin:0;background:{BG};font-family:{FONT};color:{INK};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{BG};">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0"
 style="max-width:600px;width:100%;background:#ffffff;border-radius:16px;">
<tr><td style="background:{VIOLET};border-radius:16px 16px 0 0;padding:20px 28px;color:#fff;">
<p style="margin:0;font-size:13px;opacity:.85;">{escape(product)}</p>
<h1 style="margin:4px 0 0;font-size:22px;font-weight:600;">{escape(title)}</h1></td></tr>
<tr><td style="padding:24px 28px;font-size:15px;line-height:1.6;">{body}</td></tr>
<tr><td style="padding:16px 28px 24px;font-size:12px;color:#5f5c78;">
Sent by Showpath for {escape(product)}.</td></tr>
</table></td></tr></table></body></html>"""


def _button(url: str, label: str) -> str:
    return (
        f'<p style="margin:20px 0;"><a href="{escape(url)}" style="background:{VIOLET};'
        f"color:#fff;text-decoration:none;padding:12px 22px;border-radius:10px;"
        f'font-weight:600;display:inline-block;">{escape(label)}</a></p>'
    )


@dataclass
class RecapStep:
    text: str
    picture_id: str | None = (
        None  # inline picture (from OUR page card), never the customer's screen
    )


@dataclass
class RecapTask:
    title: str
    steps: list[RecapStep]
    state: str  # "taught" or "done"


@dataclass
class Recap:
    product: str
    customer: str
    date: str
    tasks: list[RecapTask] = field(default_factory=list)
    questions: list[tuple[str, str]] = field(default_factory=list)
    done: int = 0
    total: int = 0
    next_topics: list[str] = field(default_factory=list)
    book_url: str = ""


def recap_html(recap: Recap) -> str:
    parts = [
        f"<p>Hi {escape(recap.customer)}, here is what you covered on {escape(recap.date)}.</p>"
    ]
    if recap.tasks:
        parts.append('<h2 style="font-size:17px;margin:24px 0 8px;">What you learned</h2>')
    for task in recap.tasks:
        badge = "You did it yourself" if task.state == "done" else "Shown to you"
        parts.append(
            f'<h3 style="font-size:15px;margin:16px 0 4px;">{escape(task.title)} '
            f'<span style="color:{MINT};font-size:12px;">{badge}</span></h3>'
            '<ol style="padding-left:20px;">'
        )
        for step in task.steps:
            picture = (
                f'<br><img src="cid:{step.picture_id}" alt="" width="520" '
                'style="max-width:100%;border:1px solid #e4e2f3;border-radius:8px;margin-top:6px;">'
                if step.picture_id
                else ""
            )
            parts.append(f"<li style='margin-bottom:8px;'>{escape(step.text)}{picture}</li>")
        parts.append("</ol>")
    if recap.questions:
        parts.append('<h2 style="font-size:17px;margin:24px 0 8px;">Your questions</h2>')
        for question, answer in recap.questions:
            parts.append(
                f"<p style='margin:0 0 12px;'><strong>{escape(question)}</strong>"
                f"<br>{escape(answer)}</p>"
            )
    if recap.total:
        parts.append(
            '<h2 style="font-size:17px;margin:24px 0 8px;">Your learning plan</h2>'
            f"<p>{recap.done} of {recap.total} tasks done.</p>"
        )
    if recap.next_topics:
        items = "".join(f"<li>{escape(t)}</li>" for t in recap.next_topics)
        parts.append(f"<p style='margin-bottom:4px;'>Next time:</p><ul>{items}</ul>")
    if recap.book_url:
        parts.append(_button(recap.book_url, "Book your next session"))
    parts.append("<p>The full summary is also attached as a PDF.</p>")
    return _layout("Your meeting summary", "".join(parts), recap.product)


def recap_text(recap: Recap) -> str:
    lines = [f"Hi {recap.customer}, here is what you covered on {recap.date}.", ""]
    for task in recap.tasks:
        lines.append(f"* {task.title}")
        lines += [f"  {n}. {s.text}" for n, s in enumerate(task.steps, 1)]
    for question, answer in recap.questions:
        lines += ["", f"Q: {question}", f"A: {answer}"]
    if recap.total:
        lines += ["", f"Learning plan: {recap.done} of {recap.total} tasks done."]
    if recap.book_url:
        lines += ["", f"Book your next session: {recap.book_url}"]
    return "\n".join(lines)


def code_email(product: str, name: str, code: str, minutes: int) -> tuple[str, str]:
    body = (
        f"<p>Hi {escape(name)}, your code to confirm the booking is:</p>"
        f'<p style="font-size:30px;font-weight:600;letter-spacing:6px;color:{VIOLET};">'
        f"{escape(code)}</p>"
        f"<p>It works for {minutes} minutes. If you did not ask for it, ignore this email.</p>"
    )
    text = f"Your code: {code} (valid {minutes} minutes)."
    return _layout("Confirm your booking", body, product), text


def booked_email(product: str, name: str, when: str, url: str, opens: str) -> tuple[str, str]:
    body = (
        f"<p>Hi {escape(name)}, your onboarding meeting is booked for "
        f"<strong>{escape(when)}</strong>.</p>"
        f"{_button(url, 'Join the meeting')}"
        f"<p>The link opens at {escape(opens)}. The calendar invite is attached.</p>"
    )
    text = f"Your meeting is booked for {when}. Join: {url} (opens at {opens})."
    return _layout("Your meeting is booked", body, product), text


def reminder_email(product: str, name: str, when: str, soon: bool) -> tuple[str, str]:
    """No link here: we only keep a hash of the personal link, so it cannot be shown again.
    The link is in the booking email and in the calendar invite."""
    lead = "starts in 15 minutes" if soon else "is tomorrow"
    body = (
        f"<p>Hi {escape(name)}, your onboarding meeting {lead}: "
        f"<strong>{escape(when)}</strong>.</p>"
        "<p>Join with the <strong>Join the meeting</strong> link in your booking email, or from "
        "the event in your calendar.</p>"
        "<p>Have the product open in Chrome, and the Showpath Helper installed.</p>"
    )
    text = f"Your meeting {lead}: {when}. Use the Join link in your booking email or calendar."
    return _layout("Meeting reminder", body, product), text


@dataclass
class WeeklySummary:
    product: str
    period: str  # e.g. "14 Dec to 20 Dec"
    meetings: int
    finished: int
    rating: str  # e.g. "4.5 (6 ratings)" or "no ratings yet"
    hours_saved: float
    handoffs: int
    top_questions: list[tuple[str, int]] = field(default_factory=list)
    confusing_page: str = ""
    gaps: int = 0
    outdated: int = 0
    url: str = ""


def weekly_email(summary: WeeklySummary) -> tuple[str, str, str]:
    """(subject, html, text) of the weekly Insights summary for company admins."""
    s = summary
    facts = [
        ("Meetings", f"{s.meetings} ({s.finished} finished)"),
        ("Rating", s.rating),
        ("Estimated human hours saved", f"{s.hours_saved:g}"),
        ("Times a person had to join", str(s.handoffs)),
    ]
    rows = "".join(
        f'<tr><td style="padding:6px 0;color:#5f5c78;">{escape(k)}</td>'
        f'<td style="padding:6px 0;text-align:right;font-weight:600;">{escape(v)}</td></tr>'
        for k, v in facts
    )
    body = f'<table role="presentation" width="100%" cellspacing="0">{rows}</table>'
    text = [f"{s.product}: week {s.period}", ""] + [f"{k}: {v}" for k, v in facts]
    if s.top_questions:
        items = "".join(f"<li>{escape(n)} ({c})</li>" for n, c in s.top_questions)
        body += f"<h3 style='margin:20px 0 6px;font-size:16px;'>Top questions</h3><ul>{items}</ul>"
        text += ["", "Top questions:"] + [f"- {n} ({c})" for n, c in s.top_questions]
    todo = []
    if s.confusing_page:
        todo.append(f"Most confusing page: {s.confusing_page}")
    if s.gaps:
        todo.append(f"{s.gaps} question topic(s) the AI could not answer. Add them to knowledge.")
    if s.outdated:
        todo.append(f"{s.outdated} workflow step(s) are outdated. Fix them.")
    if todo:
        items = "".join(f"<li>{escape(t)}</li>" for t in todo)
        body += f"<h3 style='margin:20px 0 6px;font-size:16px;'>To do</h3><ul>{items}</ul>"
        text += ["", "To do:"] + [f"- {t}" for t in todo]
    if s.url:
        body += _button(s.url, "Open Insights")
        text += ["", f"Open Insights: {s.url}"]
    return (
        f"Weekly summary: {s.product}",
        _layout("Your week with Showpath", body, s.product),
        "\n".join(text),
    )
