"""The recap as a PDF (fpdf2, Poppins, brand colours). Same content as the email."""

from io import BytesIO
from pathlib import Path

from fpdf import FPDF
from PIL import UnidentifiedImageError

from showpath_api.mailer.templates import Recap

FONTS = Path(__file__).parent / "fonts"
VIOLET, INK = (91, 71, 251), (20, 18, 43)
MINT = (10, 115, 87)  # dark mint #0A7357: the brand mint is too pale for small text


class _Doc(FPDF):
    def __init__(self, product: str) -> None:
        super().__init__(format="A4")
        self.product = product
        self.add_font("Poppins", "", str(FONTS / "Poppins-Regular.ttf"))
        self.add_font("Poppins", "B", str(FONTS / "Poppins-SemiBold.ttf"))
        self.set_auto_page_break(True, margin=18)
        self.set_margins(18, 18, 18)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Poppins", "", 8)
        self.set_text_color(95, 92, 120)
        self.cell(0, 6, f"{self.product} - page {self.page_no()}", align="C")


def _heading(doc: _Doc, text: str) -> None:
    doc.ln(4)
    doc.set_font("Poppins", "B", 13)
    doc.set_text_color(*INK)
    doc.multi_cell(0, 8, text, new_x="LMARGIN", new_y="NEXT")


def _text(doc: _Doc, text: str, size: int = 10, bold: bool = False) -> None:
    doc.set_font("Poppins", "B" if bold else "", size)
    doc.set_text_color(*INK)
    doc.multi_cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")


def recap_pdf(recap: Recap, pictures: dict[str, bytes]) -> bytes:
    doc = _Doc(recap.product)
    doc.add_page()
    doc.set_fill_color(*VIOLET)
    doc.rect(0, 0, doc.w, 34, style="F")
    doc.set_xy(18, 9)
    doc.set_text_color(255, 255, 255)
    doc.set_font("Poppins", "", 10)
    doc.cell(0, 6, recap.product)
    doc.set_xy(18, 16)
    doc.set_font("Poppins", "B", 18)
    doc.cell(0, 10, "Your meeting summary")
    doc.set_xy(18, 42)
    _text(doc, f"{recap.customer} - {recap.date}")

    if recap.tasks:
        _heading(doc, "What you learned")
    for task in recap.tasks:
        doc.ln(2)
        _text(doc, task.title, 11, bold=True)
        doc.set_font("Poppins", "", 8)
        doc.set_text_color(*MINT)
        label = "You did it yourself" if task.state == "done" else "Shown to you"
        doc.cell(0, 5, label, new_x="LMARGIN", new_y="NEXT")
        for number, step in enumerate(task.steps, 1):
            _text(doc, f"{number}. {step.text}")
            picture = pictures.get(step.picture_id or "")
            if picture:
                try:
                    doc.image(BytesIO(picture), w=min(150, doc.epw))
                    doc.ln(2)
                except (OSError, ValueError, UnidentifiedImageError):
                    pass  # a broken picture is left out; the text is enough

    if recap.questions:
        _heading(doc, "Your questions")
        for question, answer in recap.questions:
            _text(doc, question, bold=True)
            _text(doc, answer)
            doc.ln(2)

    if recap.total:
        _heading(doc, "Your learning plan")
        _text(doc, f"{recap.done} of {recap.total} tasks done.")
    if recap.next_topics:
        _text(doc, "Next time: " + ", ".join(recap.next_topics))
    if recap.book_url:
        doc.ln(3)
        doc.set_font("Poppins", "B", 10)
        doc.set_text_color(*VIOLET)
        doc.cell(0, 6, "Book your next session", link=recap.book_url)
    return bytes(doc.output())
