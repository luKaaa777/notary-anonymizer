import io
import re
import zipfile

import docx
import pytest
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from app.errors import AppError
from app.handlers import docx_handler

from .deeds import DEEDS, hidden_strings, items_for
from .make_fixtures import FIXTURES


def save(document) -> bytes:
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def xml_texts(data: bytes) -> dict[str, str]:
    """Every XML part with its tags removed, so split runs are read as one string."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {
            n: archive.read(n).decode("utf-8") for n in archive.namelist()
            if n.endswith((".xml", ".rels"))
        }


def assert_gone(data: bytes, strings: list[str]) -> None:
    for part, xml in xml_texts(data).items():
        flat = re.sub(r"<[^>]+>", "", xml).lower().replace("ş", "ș").replace("ţ", "ț")
        for string in strings:
            low = string.lower()
            assert low not in flat and low not in xml.lower(), (part, string)


@pytest.mark.parametrize("name", DEEDS)
def test_deed_loses_every_hidden_string_and_nothing_else(name):
    deed = DEEDS[name]
    original = (FIXTURES / f"{name}.docx").read_bytes()
    result = docx_handler.redact(original, items_for(deed))
    assert_gone(result, hidden_strings(deed))
    text, _ = docx_handler.extract(result)
    for string in deed["keep"]:
        assert string in text
    # The rest of the text is the original with only the hidden parts cut out.
    before = iter(docx_handler.extract(original)[0])
    assert all(ch in before for ch in text)


def test_fixture_really_contains_the_strings_in_every_place():
    """Guards the test above: it would pass on a fixture that lacked them."""
    with zipfile.ZipFile(FIXTURES / "contract_vanzare.docx") as archive:
        names = archive.namelist()
        document = archive.read("word/document.xml").decode()
        assert document.count("<w:t>POPESCU ION</w:t>") == 3  # text box twice, table
        assert "1630615123457" not in document  # split over runs
        assert "POPESCU ION" in archive.read("word/header1.xml").decode()
        assert "POPESCU ION" in archive.read("word/footer1.xml").decode()
        assert "POPESCU ION" in archive.read("word/comments.xml").decode()
        assert "POPESCU ION" in archive.read("docProps/core.xml").decode()
        assert "docProps/thumbnail.jpeg" in names


def test_cnp_split_across_runs():
    document = docx.Document()
    paragraph = document.add_paragraph("CNP ")
    for piece in ("16306", "1512", "3457", ", major"):
        paragraph.add_run(piece)
    result = docx_handler.redact(save(document), [{"type": "cnp", "text": "1630615123457"}])
    assert docx.Document(io.BytesIO(result)).paragraphs[0].text == "CNP , major"


def test_formatting_of_the_rest_is_kept():
    document = docx.Document()
    paragraph = document.add_paragraph()
    paragraph.add_run("Dl. Popescu ").bold = True
    paragraph.add_run("Ion, major").italic = True
    result = docx_handler.redact(save(document), [{"type": "nume", "text": "Popescu Ion"}])
    runs = docx.Document(io.BytesIO(result)).paragraphs[0].runs
    assert [(r.text, r.bold, r.italic) for r in runs] == [("Dl. ", True, None), (", major", None, True)]


def test_comments_thumbnail_and_properties_are_removed():
    original = (FIXTURES / "contract_vanzare.docx").read_bytes()
    result = docx_handler.redact(original, [])
    parts = xml_texts(result)
    assert not [p for p in parts if "comment" in p.lower()]
    assert "comment" not in parts["word/document.xml"]
    with zipfile.ZipFile(io.BytesIO(result)) as archive:
        assert not [n for n in archive.namelist() if "thumbnail" in n]
    properties = docx.Document(io.BytesIO(result)).core_properties
    assert (properties.title, properties.subject, properties.keywords) == ("", "", "")


@pytest.mark.parametrize("tag", ["w:ins", "w:del", "w:moveFrom", "w:rPrChange"])
def test_tracked_changes_are_refused(tag):
    document = docx.Document()
    document.add_paragraph("text")._p.append(OxmlElement(tag))
    with pytest.raises(AppError) as error:
        docx_handler.extract(save(document))
    assert error.value.key == "err_tracked"


@pytest.mark.parametrize("data", [b"", b"not a zip", b"PK\x03\x04broken"])
def test_damaged_file_is_refused(data):
    with pytest.raises(AppError) as error:
        docx_handler.extract(data)
    assert error.value.key == "err_open"


def test_field_codes_and_link_targets():
    document = docx.Document()
    paragraph = document.add_paragraph()
    for piece in (' TC "Popescu', ' Ion" '):
        code = OxmlElement("w:instrText")
        code.text = piece
        paragraph.add_run()._r.append(code)
    document.part.relate_to("http://x.ro/?n=Popescu Ion", "http://x/hyperlink", is_external=True)
    assert_gone(docx_handler.redact(save(document), [{"type": "nume", "text": "Popescu Ion"}]),
                ["Popescu Ion"])


def test_surname_roman_does_not_break_the_font():
    document = docx.Document()
    document.add_paragraph("Dl. Roman").runs[0].font.name = "Times New Roman"
    result = docx_handler.redact(save(document), [{"type": "nume", "text": "Roman"}])
    run = docx.Document(io.BytesIO(result)).paragraphs[0].runs[0]
    assert (run.text, run.font.name) == ("Dl. ", "Times New Roman")


def test_tab_settings_are_not_read_as_text():
    document = docx.Document()
    document.add_paragraph("Popescu\tIon").paragraph_format.tab_stops.add_tab_stop(1000)
    data = save(document)
    assert docx_handler.extract(data)[0].startswith("Popescu\tIon")
    result = docx_handler.redact(data, [{"type": "nume", "text": "Popescu Ion"}])
    paragraph = docx.Document(io.BytesIO(result)).paragraphs[0]
    assert paragraph.text == "" and paragraph._p.pPr.find(qn("w:tabs")) is not None
