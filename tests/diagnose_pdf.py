"""Why a PDF cannot be anonymized. Prints only the file's structure, never its text.

    python -m tests.diagnose_pdf "fisier.pdf"            # names and addresses with the local model
    python -m tests.diagnose_pdf "fisier.pdf" none       # rules only, no model

The output can be shared: it holds page sizes, counts, types and lengths, but no
words, names or numbers from the document.
"""

import re
import sys
from collections import Counter
from pathlib import Path

import pymupdf

from app.detect.merge import TYPES, build_items, normal, resolve_spans
from app.detect.rules import RULE_TYPES
from app.detect.people import detect_people
from app.errors import AppError
from app.handlers import pdf_handler
from app.main import make_provider


def kind_of(char: str) -> str:
    if not char:
        return "edge"
    if char.isalpha():
        return "letter"
    if char.isdigit():
        return "digit"
    return "space" if char.isspace() else "punctuation"


def pages_of(spans, places) -> list[int]:
    found = set()
    for start, end in spans:
        found |= {p.page + 1 for p in places[start:end] if p is not None}
    return sorted(found)


def describe_pages(document: pymupdf.Document) -> None:
    print("Pages:")
    for page in document:
        trace = page.get_texttrace()
        chars = sum(len(span["chars"]) for span in trace)
        hidden = sum(len(span["chars"]) for span in trace if span["type"] == 3)
        images = page.get_image_info(xrefs=True)
        cover = max((abs(pymupdf.Rect(i["bbox"])) / abs(page.rect) for i in images), default=0)
        filters = sorted({document.xref_get_key(i["xref"], "Filter")[1] for i in images if i["xref"]})
        kind = ("text" if not pdf_handler._is_scan(page)
                else "scan with the scanner's hidden text (removed, read with OCR)" if hidden
                else "scan (read with OCR)")
        print(f"  page {page.number + 1}: {kind}; rotation {page.rotation}; "
              f"size {page.rect.width:.0f}x{page.rect.height:.0f}; "
              f"cropbox at {page.cropbox.x0:.0f},{page.cropbox.y0:.0f}; "
              f"text chars {chars} (hidden {hidden}); images {len(images)} "
              f"covering {cover:.0%}; filters {filters}")


def describe_item(item: dict) -> str:
    return f"{item['type']} ({len(item['text'])} chars, {len(item['text'].split())} words)"


def main() -> None:
    path = Path(sys.argv[1])
    model = sys.argv[2] if len(sys.argv) > 2 else "local"
    data = path.read_bytes()
    document = pdf_handler._open(data)
    describe_pages(document)

    text, warnings = pdf_handler.extract(data)
    print("Warnings:", [w["key"] for w in warnings])
    active = {t: True for t in TYPES}
    hits = detect_people(text, active, None if model == "none" else make_provider(model))
    items = [{"type": i["type"], "text": i["text"]} for i in build_items(text, active, hits)]
    print("Items found:", dict(Counter(i["type"] for i in items)))

    for round_no in range(1, 4):
        read, places = pdf_handler._read(document)
        spans = resolve_spans(read, items)
        print(f"Round {round_no}: {len(spans)} places to black out")
        if not spans:
            break
        if round_no > 1:
            for item in items:
                again = resolve_spans(read, [item])
                if again:
                    print(f"  found again: {describe_item(item)} on pages {pages_of(again, places)}")
        pdf_handler._black_out(document, spans, places)
        document = pymupdf.open("pdf", document.tobytes())

    pdf_handler._remove_hidden_copies(document, items)
    result = pymupdf.open("pdf", document.tobytes(garbage=4, deflate=True))
    read, places = pdf_handler._read(result)
    squeezed = pdf_handler._squeeze(read)
    plain = normal(read)
    problems = 0
    print("Final check:")
    for item in items:
        left = resolve_spans(read, [item])
        if left:
            problems += 1
            print(f"  STILL READABLE: {describe_item(item)} on pages {pages_of(left, places)}")
            continue
        needle = pdf_handler._squeeze(item["text"])
        if item["type"] in RULE_TYPES or len(needle) < 6 or needle not in squeezed:
            continue
        problems += 1
        # Where the same letters stand in the text with spaces, and what touches them.
        pattern = r"[\s-]*".join(re.escape(c) for c in needle)
        for match in re.finditer(pattern, plain):
            before = plain[match.start() - 1] if match.start() else ""
            after = plain[match.end()] if match.end() < len(plain) else ""
            print(f"  NO-SPACE CHECK: {describe_item(item)} on pages "
                  f"{pages_of([match.span()], places)}; touched before by {kind_of(before)}, "
                  f"after by {kind_of(after)}")
    for title in (t for _, t, _ in result.get_toc(simple=True)):
        if resolve_spans(title, items):
            problems += 1
            print("  STILL READABLE in a bookmark title")
    print("Result:", "the file would be refused" if problems else "the file would be accepted")


if __name__ == "__main__":
    try:
        main()
    except AppError as exc:
        print("Error:", exc.as_dict())
