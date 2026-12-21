"""Reads a .pdf and removes the hidden text under each black box.

The text is read character by character with its position, so a string broken over
two lines or pages is found in the text and mapped back to exact places on the page.
Scanned pages are read with Tesseract (OCR); their black boxes erase the picture itself.
"""

import csv
import io
import os
import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pymupdf

from .. import config, paths
from ..detect.merge import LINE_BREAK, cut, normal, resolve_spans
from ..detect.rules import RULE_TYPES
from ..errors import AppError

_FLAGS = pymupdf.TEXT_PRESERVE_WHITESPACE
# Only the middle of a line is used to delete characters. The full height would also
# delete letters from the lines above and below when they are set close together.
_BAND = 0.35
_OCR_LANGUAGE = "ron"
_OCR_DPI = 300
# Tesseract measures each word tightly around its ink, but not each letter inside
# it. So on a scanned page every word touched by a hidden string gets its own bar,
# the size of the word plus this margin in points, for the blur of the scan.
_OCR_MARGIN = 0.6
# The usual place of the Windows installer, which does not always set PATH.
_WINDOWS_TESSERACT = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
_HIDDEN_TEXT = re.compile(
    rb"/(?:ActualText|Alt)\s*"
    rb"(?:<[0-9A-Fa-f\s]*>|\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\))",
    re.DOTALL,
)


@dataclass
class _Char:
    page: int
    line: int
    box: pymupdf.Rect
    horizontal: bool
    word: int | None = None  # set on scanned pages: each word gets its own bar


def _open(data: bytes) -> pymupdf.Document:
    try:
        document = pymupdf.open("pdf", data)
        if document.needs_pass or not document.page_count:
            raise AppError("err_open")
        # Turns form fields and notes into plain page content, so their text is
        # read and removed like any other, and the originals disappear.
        document.bake()
        return document
    except AppError:
        raise
    except Exception as exc:
        raise AppError("err_open") from exc


@lru_cache(maxsize=1)
def _tesseract() -> str | None:
    """The Tesseract program, if it is installed with Romanian.

    The Windows build carries its own copy, with its language files beside it.
    """
    bundled = paths.bundled_tesseract()
    program = str(bundled) if bundled else shutil.which("tesseract") or (
        str(_WINDOWS_TESSERACT) if _WINDOWS_TESSERACT.is_file() else None)
    if program is None:
        return None
    try:
        languages = subprocess.run(
            [program, "--list-langs"], capture_output=True, text=True, timeout=30,
            env=_tesseract_env(), creationflags=_NO_WINDOW).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return None
    return program if _OCR_LANGUAGE in languages else None


_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _tesseract_env() -> dict | None:
    bundled = paths.bundled_tesseract()
    if bundled is None:
        return None
    return {**os.environ, "TESSDATA_PREFIX": str(bundled.parent / "tessdata")}


@dataclass
class _Word:
    line: tuple[int, int, int]  # block, paragraph, line
    box: pymupdf.Rect
    text: str


def _ocr(page: pymupdf.Page) -> list[_Word]:
    """The words Tesseract reads on the page, in reading order, with tight boxes."""
    program = _tesseract()
    if program is None:
        raise AppError("err_ocr_missing")
    picture = page.get_pixmap(dpi=_OCR_DPI, colorspace=pymupdf.csGRAY).tobytes("png")
    try:
        result = subprocess.run(
            [program, "stdin", "stdout", "-l", _OCR_LANGUAGE, "--dpi", str(_OCR_DPI), "tsv"],
            input=picture, capture_output=True, timeout=300, check=True,
            env=_tesseract_env(), creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AppError("err_ocr_missing") from exc

    # The picture shows the page as displayed; boxes go back to the page's own
    # coordinates, which is what redaction uses.
    to_page = pymupdf.Matrix(72 / _OCR_DPI, 72 / _OCR_DPI) * page.derotation_matrix
    words = []
    answer = result.stdout.decode("utf-8", "replace")
    if not answer.startswith("level"):
        raise AppError("err_ocr_missing")  # Tesseract without its word-table format
    rows = csv.DictReader(io.StringIO(answer),
                          delimiter="\t", quoting=csv.QUOTE_NONE)
    for row in rows:
        if row.get("level") != "5" or not (row.get("text") or "").strip():
            continue
        left, top = int(row["left"]), int(row["top"])
        box = pymupdf.Rect(left, top, left + int(row["width"]), top + int(row["height"]))
        box = (box * to_page).normalize()
        line = (int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))
        words.append(_Word(line, box, unicodedata.normalize("NFC", row["text"].strip())))
    return words


def _scanned_pages(document: pymupdf.Document) -> set[int]:
    return {page.number for page in document if _is_scan(page)}


def _read(document: pymupdf.Document) -> tuple[str, list[_Char | None]]:
    """The whole text, and for each character its place (None for added breaks)."""
    text: list[str] = []
    places: list[_Char | None] = []
    line_no = 0

    def add(ch: str, place: _Char | None = None) -> None:
        text.append(ch)
        places.append(place)

    scans = _scanned_pages(document)
    word_no = 0
    for page in document:
        if page.number in scans:
            previous_line = None
            for word in _ocr(page):
                if previous_line is not None:
                    if word.line[:2] != previous_line[:2]:
                        add("\n")
                    elif word.line != previous_line:
                        add(LINE_BREAK)
                    else:
                        add(" ")
                if word.line != previous_line:
                    line_no += 1
                previous_line = word.line
                word_no += 1
                box = word.box + (-_OCR_MARGIN, -_OCR_MARGIN, _OCR_MARGIN, _OCR_MARGIN)
                place = _Char(page.number, line_no, box, True, word_no)
                for ch in word.text:
                    add(ch, place)
            add("\n\n")
            continue
        for block in page.get_text("rawdict", flags=_FLAGS)["blocks"]:
            previous = None
            for line in block.get("lines", []):
                box = pymupdf.Rect(line["bbox"])
                if previous is not None:
                    overlap = min(box.y1, previous.y1) - max(box.y0, previous.y0)
                    same_row = overlap > 0.5 * min(box.height, previous.height)
                    add(" " if same_row else LINE_BREAK)
                previous = box
                line_no += 1
                horizontal = abs(line["dir"][1]) < 0.01
                for span in line["spans"]:
                    for char in span["chars"]:
                        place = _Char(page.number, line_no, pymupdf.Rect(char["bbox"]), horizontal)
                        for ch in char["c"]:
                            add(ch, place)
            add("\n")
        add("\n")
    return "".join(text), places


def _boxes(spans: list[tuple[int, int]], places: list[_Char | None]) -> dict[int, list[_Char]]:
    """One box per page and line for each span; on a scanned page, one per word."""
    pages: dict[int, list[_Char]] = {}
    for start, end in spans:
        lines: dict[tuple[int, int, int | None], _Char] = {}
        for place in places[start:end]:
            if place is None:
                continue
            key = (place.page, place.line, place.word)
            if key in lines:
                lines[key].box |= place.box
            else:
                lines[key] = _Char(place.page, place.line, pymupdf.Rect(place.box),
                                   place.horizontal, place.word)
        for box in lines.values():
            pages.setdefault(box.page, []).append(box)
    return pages


def _hidden_spans(page: pymupdf.Page) -> list[dict]:
    """Text that is not drawn: the layer a scanner's own OCR puts over the picture."""
    return [span for span in page.get_texttrace()
            if span["type"] == 3 or span.get("opacity", 1) == 0]


def _is_scan(page: pymupdf.Page) -> bool:
    """A page that is mostly one picture, with at most a page number as visible text.

    A scanner that makes "searchable" PDFs adds its own text under the picture. That
    text is not used: its letters do not sit exactly on the letters of the picture,
    so boxes made from it leave parts of words showing. The page is read with OCR
    like any other scan.
    """
    hidden = sum(1 for span in _hidden_spans(page) for char in span["chars"]
                 if not chr(char[0]).isspace())
    visible = len("".join(page.get_text(flags=_FLAGS).split())) - hidden
    if visible > 60:
        return False
    area = abs(page.rect)
    return any(abs(pymupdf.Rect(i["bbox"])) > 0.4 * area for i in page.get_image_info())


def _remove_scanner_text(document: pymupdf.Document) -> None:
    """Deletes the hidden text a scanner put on scanned pages; it may hold a name."""
    for page in document:
        spans = _hidden_spans(page)
        if not spans or not _is_scan(page):
            continue
        for span in spans:
            page.add_redact_annot(span["bbox"], fill=False)
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
            text=pymupdf.PDF_REDACT_TEXT_REMOVE)


def extract(data: bytes) -> tuple[str, list[dict]]:
    """The document's text and any warnings for the review screen."""
    document = _open(data)
    text, _ = _read(document)
    letters = [c for c in text if not c.isspace()]
    if not any(c.isalpha() for c in letters):
        raise AppError("err_scan")
    # Some fonts do not say which letter a shape stands for. The text then comes out
    # as noise, nothing would be found, and the file would look clean.
    noise = sum(c == "\ufffd" or unicodedata.category(c) in ("Co", "Cn", "Cc") for c in letters)
    if noise > 0.1 * len(letters):
        raise AppError("err_unreadable")

    warnings = []
    if scans := sorted(_scanned_pages(document)):
        pages = ", ".join(str(n + 1) for n in scans)
        warnings.append({"key": "warn_ocr", "params": {"pagini": pages}})
    if document.embfile_count():
        warnings.append({"key": "warn_attachments", "params": {}})
    return text, warnings


def _check_wanted() -> bool:
    """The final check reads the finished file again and refuses it if a hidden
    string can still be read. It is always on, except on a PC whose settings file
    says "skip_final_check": true, to inspect a file that fails it."""
    return not config.load()["skip_final_check"]


def redact(data: bytes, items: list[dict]) -> bytes:
    document = _open(data)
    _remove_scanner_text(document)
    # OCR can read a scanned page differently once parts of it are black, and find a
    # string it misread the first time. So the page is read again and redacted again.
    for _ in range(3):
        text, places = _read(document)
        spans = resolve_spans(text, items)
        if not spans:
            break
        _black_out(document, spans, places)
        document = pymupdf.open("pdf", document.tobytes())

    _remove_hidden_copies(document, items)
    result = document.tobytes(garbage=4, deflate=True)
    if _check_wanted():
        _verify(result, items)
    return result


def _black_out(document: pymupdf.Document, spans: list[tuple[int, int]],
               places: list[_Char | None]) -> None:
    for number, boxes in _boxes(spans, places).items():
        page = document[number]
        # First the characters, through the thin band.
        for item in boxes:
            box = item.box
            if item.horizontal:
                margin = _BAND * box.height
                box = pymupdf.Rect(box.x0 + 0.1, box.y0 + margin, box.x1 - 0.1, box.y1 - margin)
            page.add_redact_annot(box, fill=False)
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
            text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        # Then the black box at full height, with any picture pixels under it.
        for item in boxes:
            page.add_redact_annot(item.box, fill=(0, 0, 0))
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
            text=pymupdf.PDF_REDACT_TEXT_NONE)


def _remove_hidden_copies(document: pymupdf.Document, items: list[dict]) -> None:
    """Places that repeat the page's text without showing it."""
    toc = document.get_toc(simple=True)
    cleaned = [[level, cut(title, items) or "-", page] for level, title, page in toc]
    if cleaned != toc:
        document.set_toc(cleaned)

    for page in document:
        for link in page.get_links():
            if link.get("uri") and cut(link["uri"], items) != link["uri"]:
                page.delete_link(link)

    document.scrub(
        attached_files=True, embedded_files=True, javascript=True, metadata=True,
        xml_metadata=True, thumbnails=True, clean_pages=False, hidden_text=False,
        redactions=False, remove_links=False, reset_fields=False, reset_responses=False)

    # Word stores a tagged copy of the text for screen readers; redaction skips it.
    catalog = document.pdf_catalog()
    for key in ("StructTreeRoot", "MarkInfo"):
        document.xref_set_key(catalog, key, "null")
    content = {xref for page in document for xref in page.get_contents()}
    for xref in range(1, document.xref_length()):
        source = document.xref_object(xref, compressed=True).encode()
        if _HIDDEN_TEXT.search(source):
            if document.xref_is_stream(xref):
                document.xref_set_key(xref, "Resources/Properties", "null")
            else:
                document.update_object(xref, _HIDDEN_TEXT.sub(b"", source).decode())
        is_form = document.xref_get_key(xref, "Subtype")[1] == "/Form"
        if xref in content or is_form:
            stream = document.xref_stream(xref) or b""
            if (stripped := _HIDDEN_TEXT.sub(b"", stream)) != stream:
                document.update_stream(xref, stripped)


def _squeeze(text: str) -> str:
    return "".join(normal(text).replace("-", "").split())


def _verify(data: bytes, items: list[dict]) -> None:
    """Reads the finished file again. A file that still has a hidden string is not given out."""
    document = _open(data)
    texts = [_read(document)[0], *(title for _, title, _ in document.get_toc(simple=True))]
    if any(resolve_spans(text, items) for text in texts):
        raise AppError("err_verify")
    # After redaction the PDF may give its text back without some spaces, which the
    # search above would read past. Names and addresses are long enough to compare
    # with no spaces at all.
    squeezed = "".join(_squeeze(text) for text in texts)
    for item in items:
        if item["type"] not in RULE_TYPES and len(needle := _squeeze(item["text"])) >= 6:
            if needle in squeezed:
                raise AppError("err_verify")
