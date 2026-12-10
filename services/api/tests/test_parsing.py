import pytest

from showpath_api.knowledge.parsing import ParseError, Section, parse
from tests.files import make_blank_pdf, make_docx, make_pdf


def test_markdown_keeps_headings_with_their_text() -> None:
    md = (
        b"Intro line\n# Invoices\nCreate invoices here.\n"
        b"## New invoice\n1. Click Sales\n2. Click New"
    )
    assert parse("help.md", md) == [
        Section(None, "Intro line"),
        Section("Invoices", "Create invoices here."),
        Section("New invoice", "1. Click Sales\n2. Click New"),
    ]


def test_html_drops_scripts_and_menus_and_numbers_steps() -> None:
    html = b"""<html><head><script>alert(1)</script><style>p{}</style></head><body>
      <nav>Home | About</nav><h1>Create invoice</h1><p>Follow these steps.</p>
      <ol><li>Click Sales</li><li>Click New Invoice</li></ol></body></html>"""
    sections = parse("page.html", html)
    assert sections == [
        Section("Create invoice", "Follow these steps.\n1. Click Sales\n2. Click New Invoice")
    ]


def test_docx_headings_and_paragraphs() -> None:
    data = make_docx(
        [("Heading 1", "Payments"), (None, "Record a payment from Sales."), (None, "")]
    )
    assert parse("guide.docx", data) == [Section("Payments", "Record a payment from Sales.")]


def test_pdf_text_by_page() -> None:
    sections = parse("manual.pdf", make_pdf(["Invoices help", "Click New Invoice to start."]))
    assert sections[0].heading == "Page 1"
    assert "Click New Invoice" in sections[0].text


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("scan.pdf", make_blank_pdf(), "No text found"),
        ("broken.pdf", b"not a pdf", "could not be opened"),
        ("broken.docx", b"not a docx", "could not be opened"),
        ("notes.txt", b"hello", "not supported"),
        ("empty.md", b"   \n\n", "No text found"),
    ],
)
def test_problems_give_plain_messages(name: str, data: bytes, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse(name, data)
