"""Writes the fake deeds to tests/fixtures. Run: python -m tests.make_fixtures

Needs the Liberation Serif font, for ș and ț in the PDFs.
"""

import io
import sys
from html import escape
from pathlib import Path

import docx
import pymupdf
from docx.oxml import parse_xml

from .deeds import DEEDS

FIXTURES = Path(__file__).parent / "fixtures"
FONTS = Path("/usr/share/fonts/liberation")

_TEXT_BOX = """
<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
     xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
     xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
     xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
     xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
     xmlns:v="urn:schemas-microsoft-com:vml">
  <mc:AlternateContent>
    <mc:Choice Requires="wps"><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">
      <wp:extent cx="3000000" cy="400000"/><wp:docPr id="77" name="Caseta 1" descr="Caseta {text}"/>
      <a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">
        <wps:wsp><wps:cNvSpPr txBox="1"/><wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="3000000" cy="400000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></wps:spPr>
          <wps:txbx><w:txbxContent><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:txbxContent></wps:txbx>
          <wps:bodyPr/></wps:wsp>
      </a:graphicData></a:graphic></wp:inline></w:drawing></mc:Choice>
    <mc:Fallback><w:pict><v:rect style="width:236pt;height:31pt"><v:textbox>
      <w:txbxContent><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:txbxContent>
    </v:textbox></v:rect></w:pict></mc:Fallback>
  </mc:AlternateContent>
</w:r>"""


def make_docx(deed: dict) -> bytes:
    document = docx.Document()
    document.core_properties.title = f"{deed['title']} {deed['names'][0]}"
    document.core_properties.subject = deed["names"][0]
    document.core_properties.keywords = deed["names"][-1]
    document.add_heading(deed["title"], 1)
    if deed["header"]:
        document.sections[0].header.paragraphs[0].text = deed["header"]
        document.sections[0].footer.paragraphs[0].text = deed["header"]
    for text in deed["paragraphs"]:
        paragraph = document.add_paragraph()
        # Word splits text into runs at any point; every 7 characters cuts through
        # names, addresses and CNPs alike.
        for i in range(0, len(text), 7):
            paragraph.add_run(text[i:i + 7]).bold = i % 2 == 1
    document.add_paragraph()._p.append(parse_xml(_TEXT_BOX.format(text=deed["names"][0])))
    if deed["table"]:
        table = document.add_table(rows=0, cols=2)
        for row in deed["table"]:
            for cell, text in zip(table.add_row().cells, row):
                cell.text = text
    first = document.paragraphs[1]
    document.add_comment(first.runs[0], text=f"De verificat cu {deed['names'][0]}", author="Secretar")
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def make_pdf(deed: dict) -> bytes:
    css = """
    @font-face {font-family: deed; src: url(LiberationSerif-Regular.ttf);}
    @font-face {font-family: deed; font-weight: bold; src: url(LiberationSerif-Bold.ttf);}
    * {font-family: deed; font-size: 12px; line-height: 1.05;} h1 {font-size: 16px;}
    p {text-align: justify; margin: 6px 0;}
    table {width: 100%; table-layout: fixed;} td {width: 50%; vertical-align: top;}
    """
    html = f"<p>{escape(deed['header'])}</p>" if deed["header"] else ""
    html += f"<h1>{escape(deed['title'])}</h1>"
    html += "".join(f"<p>{escape(p)}</p>" for p in deed["paragraphs"])
    if deed["table"]:
        html += "<table>" + "".join(
            "<tr>" + "".join(f"<td>{escape(c)}</td>" for c in row) + "</tr>"
            for row in deed["table"]) + "</table>"
    story = pymupdf.Story(html=html, user_css=css, archive=pymupdf.Archive(str(FONTS)))
    out = io.BytesIO()
    writer = pymupdf.DocumentWriter(out)
    more = True
    while more:
        device = writer.begin_page(pymupdf.paper_rect("a5"))
        more, _ = story.place(pymupdf.paper_rect("a5") + (45, 45, -45, -45))
        story.draw(device)
        writer.end_page()
    writer.close()
    document = pymupdf.open("pdf", out.getvalue())
    document.set_metadata({"title": f"{deed['title']} {deed['names'][0]}"})
    document.set_toc([[1, f"Act {deed['names'][0]}", 1]])
    document.subset_fonts()
    return document.tobytes(garbage=4, deflate=True)


def make_scan(pdf: bytes) -> bytes:
    """The PDF as an office scanner would give it: a slightly tilted grey picture."""
    source = pymupdf.open("pdf", pdf)
    scan = pymupdf.open()
    for page in source:
        picture = page.get_pixmap(
            matrix=pymupdf.Matrix(200 / 72, 200 / 72).prerotate(0.6), colorspace=pymupdf.csGRAY)
        target = scan.new_page(width=page.rect.width, height=page.rect.height)
        target.insert_image(target.rect, stream=picture.tobytes("jpeg", jpg_quality=50))
    return scan.tobytes(garbage=4, deflate=True)


def main() -> None:
    if not FONTS.exists():
        sys.exit(f"Missing fonts: {FONTS}")
    FIXTURES.mkdir(exist_ok=True)
    for name, deed in DEEDS.items():
        (FIXTURES / f"{name}.docx").write_bytes(make_docx(deed))
        pdf = make_pdf(deed)
        (FIXTURES / f"{name}.pdf").write_bytes(pdf)
        (FIXTURES / f"{name}_scanat.pdf").write_bytes(make_scan(pdf))


if __name__ == "__main__":
    main()
