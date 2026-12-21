import shutil
import subprocess

import pymupdf
import pytest

from app.errors import AppError
from app.handlers import pdf_handler

from .deeds import DEEDS, hidden_strings, items_for
from .make_fixtures import FIXTURES

NAME = [{"type": "nume", "text": "POPESCU ION"}]


def squeeze(text: str) -> str:
    """Without spaces, breaks and hyphens, so a string broken over lines is still seen."""
    text = text.lower().replace("ş", "ș").replace("ţ", "ț").replace("-", "")
    return "".join(text.split())


def everything_inside(data: bytes) -> bytes:
    """All objects and unpacked streams of the file."""
    document = pymupdf.open("pdf", data)
    out = [str(document.metadata).encode(), str(document.get_toc()).encode()]
    for xref in range(1, document.xref_length()):
        out.append(document.xref_object(xref).encode())
        if document.xref_is_stream(xref):
            out.append(document.xref_stream(xref) or b"")
    return b"\n".join(out)


def assert_no_trace(data: bytes, string: str) -> None:
    raw = everything_inside(data).lower()
    for form in (string.encode(), string.encode("utf-16-be"),
                 string.encode("utf-16-be").hex().encode(), string.encode("latin-1").hex().encode()):
        assert form.lower() not in raw


def simple(*lines: str, gap: float = 16, rotation: int = 0) -> pymupdf.Document:
    document = pymupdf.open()
    page = document.new_page()
    for i, line in enumerate(lines):
        page.insert_text((72, 100 + i * gap), line, fontsize=12)
    page.set_rotation(rotation)
    return document


@pytest.mark.parametrize("name", DEEDS)
def test_deed_loses_every_hidden_string_and_nothing_else(name, tmp_path):
    deed = DEEDS[name]
    original = (FIXTURES / f"{name}.pdf").read_bytes()
    before = squeeze(pdf_handler.extract(original)[0])
    result = pdf_handler.redact(original, items_for(deed))
    after = squeeze("".join(p.get_text() for p in pymupdf.open("pdf", result)))
    for string in hidden_strings(deed):
        assert squeeze(string) in before and squeeze(string) not in after
    for string in deed["keep"]:
        assert squeeze(string) in after
    rest = iter(before)
    assert all(ch in rest for ch in after)

    if shutil.which("pdftotext"):  # a second, unrelated extractor
        file = tmp_path / "out.pdf"
        file.write_bytes(result)
        other = squeeze(subprocess.run(
            ["pdftotext", str(file), "-"], capture_output=True, text=True, check=True).stdout)
        assert squeeze(deed["keep"][0]) in other
        assert not [s for s in hidden_strings(deed) if squeeze(s) in other]


def test_black_box_is_drawn_and_nothing_can_be_copied_from_it():
    source = simple("Subsemnatul POPESCU ION, major")
    place = source[0].search_for("POPESCU ION")[0]
    page = pymupdf.open("pdf", pdf_handler.redact(source.tobytes(), NAME))[0]
    assert page.get_textbox(place).strip() == ""
    centre = (int(place.x0 + place.width / 2), int(place.y0 + place.height / 2))
    assert page.get_pixmap().pixel(*centre) == (0, 0, 0)


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_lines_above_and_below_are_kept_when_set_close(rotation):
    source = simple("rand de sus gjpqy", "Dl. POPESCU ION, major", "rand de jos bdfhk",
                    gap=10, rotation=rotation)
    text = pymupdf.open("pdf", pdf_handler.redact(source.tobytes(), NAME))[0].get_text()
    assert [line.split() for line in text.splitlines()] == [
        "rand de sus gjpqy".split(), ["Dl."], [",", "major"], "rand de jos bdfhk".split()]


def test_vertical_text():
    source = pymupdf.open()
    source.new_page().insert_text((200, 400), "Dl. POPESCU ION", rotate=90)
    result = pdf_handler.redact(source.tobytes(), NAME)
    assert pymupdf.open("pdf", result)[0].get_text().strip() == "Dl."


def test_name_broken_over_two_pages():
    source = simple("a declarat dl. POPESCU")
    source.new_page().insert_text((72, 72), "ION, major")
    result = pymupdf.open("pdf", pdf_handler.redact(source.tobytes(), NAME))
    assert [p.get_text().strip() for p in result] == ["a declarat dl.", ", major"]


def test_hidden_copy_for_screen_readers_is_removed():
    source = simple("Subsemnatul", "POPESCU ION")
    xref = source[0].get_contents()[1]
    code = ("feff" + "POPESCU ION".encode("utf-16-be").hex()).encode()
    source.update_stream(xref, b"/Span <</ActualText <" + code + b">>> BDC\n"
                         + source.xref_stream(xref) + b"\nEMC")
    data = source.tobytes()
    with pytest.raises(AssertionError):
        assert_no_trace(data, "POPESCU ION")
    assert_no_trace(pdf_handler.redact(data, NAME), "POPESCU ION")


def test_form_fields_notes_bookmarks_properties_attachments_and_links():
    source = simple("Act")
    page = source[0]
    field = pymupdf.Widget()
    field.field_name, field.field_type = "nume", pymupdf.PDF_WIDGET_TYPE_TEXT
    field.rect, field.field_value = pymupdf.Rect(72, 200, 300, 220), "POPESCU ION"
    page.add_widget(field)
    page.add_text_annot((300, 300), "POPESCU ION")
    page.add_freetext_annot((72, 250, 300, 270), "POPESCU ION")
    page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(72, 90, 99, 110),
                      "uri": "http://x.ro/?n=POPESCU ION"})
    source.set_toc([[1, "Act POPESCU ION", 1]])
    source.set_metadata({"title": "POPESCU ION", "author": "POPESCU ION"})
    source.embfile_add("a.txt", b"POPESCU ION")
    data = source.tobytes()
    assert {w["key"] for w in pdf_handler.extract(data)[1]} == {"warn_attachments"}
    assert pdf_handler.extract(data)[0].count("POPESCU ION") == 2
    assert_no_trace(pdf_handler.redact(data, NAME), "POPESCU ION")


def picture(page: pymupdf.Page) -> None:
    pixels = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 140))
    pixels.clear_with(200)
    page.insert_image(page.rect, pixmap=pixels)


def test_picture_under_the_box_is_erased():
    source = pymupdf.open()
    page = source.new_page()
    picture(page)
    page.insert_text((72, 100), "POPESCU ION", render_mode=3)  # like a scan with OCR text
    page.insert_text((72, 300), "un text vizibil destul de lung ca pagina sa nu fie socotita scanata, deci trece")
    place = page.search_for("POPESCU ION")[0]
    result = pymupdf.open("pdf", pdf_handler.redact(source.tobytes(), NAME))
    image = pymupdf.Pixmap(result, result[0].get_images()[0][0])
    scale = image.width / result[0].rect.width
    middle = (int((place.x0 + place.width / 2) * scale), int((place.y0 + place.height / 2) * scale))
    assert image.pixel(*middle) != (200, 200, 200)
    assert image.pixel(5, 5) == (200, 200, 200)


needs_ocr = pytest.mark.skipif(pdf_handler._tesseract() is None,
                               reason="Tesseract with Romanian is not installed")


@needs_ocr
def test_scan_with_nothing_readable_is_refused():
    source = pymupdf.open()
    for number in (1, 2):
        page = source.new_page()
        picture(page)
        page.insert_text((300, 800), f"{number}/2")  # a stamped page number is not text
    with pytest.raises(AppError) as error:
        pdf_handler.extract(source.tobytes())
    assert error.value.key == "err_scan"


@needs_ocr
def test_scanned_page_inside_a_text_file_gives_a_warning():
    source = simple("Contract")
    picture(source.new_page())
    _, warnings = pdf_handler.extract(source.tobytes())
    assert warnings == [{"key": "warn_ocr", "params": {"pagini": "2"}}]


def test_scan_without_tesseract_says_so(monkeypatch):
    monkeypatch.setattr(pdf_handler, "_tesseract", lambda: None)
    source = pymupdf.open()
    picture(source.new_page())
    with pytest.raises(AppError) as error:
        pdf_handler.extract(source.tobytes())
    assert error.value.key == "err_ocr_missing"


def ocr_text(data: bytes) -> str:
    document = pymupdf.open("pdf", data)
    return "\n".join(" ".join(w.text for w in pdf_handler._ocr(p)) for p in document)


@needs_ocr
@pytest.mark.parametrize("name", ["contract_vanzare", "procura_speciala"])
def test_scanned_deed_is_read_and_its_picture_is_erased(name):
    deed = DEEDS[name]
    original = (FIXTURES / f"{name}_scanat.pdf").read_bytes()
    text, warnings = pdf_handler.extract(original)
    assert warnings[0]["key"] == "warn_ocr"
    for kind, value in deed["ids"]:
        assert value in text
    result = pdf_handler.redact(original, items_for(deed))
    assert not pymupdf.open("pdf", result)[0].get_text().strip()  # no text layer added
    after = squeeze(ocr_text(result))
    for string in hidden_strings(deed):
        assert squeeze(string) not in after
    for string in deed["keep"][:2]:  # the lines around the boxes are still readable
        assert squeeze(string) in after


@needs_ocr
def test_scan_gets_one_small_bar_per_word():
    original = (FIXTURES / "contract_vanzare_scanat.pdf").read_bytes()
    page = pymupdf.open("pdf", original)[0]
    words = pdf_handler._ocr(page)
    tallest = max(w.box.height for w in words)
    result = pdf_handler.redact(original, [{"type": "nume", "text": "Popescu Ion"}])
    bars = [d["rect"] for d in pymupdf.open("pdf", result)[0].get_drawings() if d.get("fill") == (0, 0, 0)]
    assert len(bars) >= 2
    for bar in bars:  # the size of a word, not of a line or a paragraph
        assert bar.height <= tallest + 2 * pdf_handler._OCR_MARGIN + 0.01
    surnames = [w.box for w in words if w.text.strip(",.").casefold() == "popescu"]
    for surname in surnames:  # the space after the surname stays uncovered
        mine = [b for b in bars if b.intersects(surname)]
        assert mine and max(b.x1 for b in mine) < surname.x1 + 1


@needs_ocr
def test_searchable_scan_is_read_with_own_ocr_and_loses_the_scanner_text(tmp_path):
    # A "searchable" scan: the picture with the scanner's OCR as hidden text over it.
    deed = DEEDS["contract_vanzare"]
    upright = pymupdf.open(FIXTURES / "contract_vanzare_scanat.pdf")[0]
    upright.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY).save(tmp_path / "page.png")
    subprocess.run([pdf_handler._tesseract(), str(tmp_path / "page.png"), str(tmp_path / "page"),
                    "-l", "ron", "--dpi", "300", "pdf"], check=True, capture_output=True)
    source = (tmp_path / "page.pdf").read_bytes()
    assert "POPESCU" in pymupdf.open("pdf", source)[0].get_text()
    text, warnings = pdf_handler.extract(source)
    assert warnings[0]["key"] == "warn_ocr"
    result = pdf_handler.redact(source, items_for(deed))
    assert not pymupdf.open("pdf", result)[0].get_text().strip()
    after = squeeze(ocr_text(result))
    for string in hidden_strings(deed):
        assert squeeze(string) not in after
    for string in deed["keep"][:2]:
        assert squeeze(string) in after


@needs_ocr
@pytest.mark.parametrize("rotation", [90, 270])
def test_rotated_scan(rotation):
    deed = DEEDS["procura_speciala"]
    # The scanner stored the picture sideways and the page is turned to show it upright.
    upright = pymupdf.open(FIXTURES / "procura_speciala_scanat.pdf")[0]
    scan = upright.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
    source = pymupdf.open()
    page = source.new_page(width=upright.rect.height, height=upright.rect.width)
    page.insert_image(page.rect, pixmap=scan, rotate=rotation, keep_proportion=False)
    page.set_rotation(rotation)
    assert squeeze("Enache Roxana") in squeeze(ocr_text(source.tobytes()))
    result = pdf_handler.redact(source.tobytes(), items_for(deed))
    after = squeeze(ocr_text(result))
    for string in hidden_strings(deed):
        assert squeeze(string) not in after
    for string in deed["keep"][:2]:
        assert squeeze(string) in after


def test_damaged_and_locked_files_are_refused():
    locked = simple("x").tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")
    for data in (b"", b"not a pdf", locked):
        with pytest.raises(AppError) as error:
            pdf_handler.extract(data)
        assert error.value.key == "err_open"


def test_check_refuses_a_name_that_came_back_without_spaces(monkeypatch):
    source = simple("Dl. POPESCUION, major")
    monkeypatch.setattr(pdf_handler, "_check_wanted", lambda: True)
    monkeypatch.setattr(pdf_handler, "resolve_spans", lambda text, items: [])
    with pytest.raises(AppError) as error:
        pdf_handler.redact(source.tobytes(), NAME)
    assert error.value.key == "err_verify"
