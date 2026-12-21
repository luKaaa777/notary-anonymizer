"""Reads a .docx and deletes the hidden text from every XML part of it.

python-docx opens and saves the package. The text itself is edited through lxml,
because python-docx does not reach text boxes, footnotes or field codes.
"""

import io
from dataclasses import dataclass, field

import docx
from lxml import etree

from ..detect.merge import LINE_BREAK, cut, resolve_spans
from ..errors import AppError

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def _w(name: str) -> str:
    return f"{{{_W}}}{name}"


_PARAGRAPHS = {_w("p"), f"{{{_A}}}p"}
_TEXTS = {_w("t"), f"{{{_A}}}t"}
_SIGNS = {  # elements that stand for one character
    _w("tab"): "\t", _w("ptab"): "\t", _w("br"): LINE_BREAK, _w("cr"): LINE_BREAK,
    _w("noBreakHyphen"): "-", _w("softHyphen"): "\u00ad", f"{{{_A}}}br": LINE_BREAK,
}
_FIELD_CODE = _w("instrText")
_SKIP = {_w("pPr"), _w("rPr"), _w("sectPr"), f"{{{_A}}}pPr", f"{{{_A}}}rPr"}

_TRACKED = {_w(n) for n in (
    "ins", "del", "moveFrom", "moveTo", "cellIns", "cellDel", "cellMerge", "delText",
    "rPrChange", "pPrChange", "sectPrChange", "tblPrChange", "tblGridChange",
    "trPrChange", "tcPrChange", "tblPrExChange", "numberingChange",
)}
_COMMENT_MARKS = {_w(n) for n in ("commentRangeStart", "commentRangeEnd", "commentReference")}

# Attributes that can hold typed text. Others are left alone: a client called
# "Roman" must not break the font name "Times New Roman".
_TEXT_ATTRS = {"descr", "title", _w("tooltip"), _w("instr"), _w("displayText"), _w("value"),
               _w("author"), _w("initials")}
_TEXT_VAL_OWNERS = {_w(n) for n in (
    "default", "listEntry", "alias", "tag", "docVar", "helpText", "statusText",
)}


@dataclass
class _Stream:
    """A run of text and the XML nodes its characters came from."""

    parts: list[str] = field(default_factory=list)
    nodes: list[tuple[int, int, etree._Element]] = field(default_factory=list)
    size: int = 0

    def add(self, text: str, node: etree._Element | None = None) -> None:
        if node is not None and text:
            self.nodes.append((self.size, self.size + len(text), node))
        self.parts.append(text)
        self.size += len(text)

    @property
    def text(self) -> str:
        return "".join(self.parts)

    def delete(self, spans: list[tuple[int, int]]) -> None:
        for start, end, node in self.nodes:
            inside = [(max(a, start) - start, min(b, end) - start)
                      for a, b in spans if a < end and b > start]
            if not inside:
                continue
            if node.tag in _SIGNS:
                node.getparent().remove(node)
                continue
            text = node.text
            for a, b in reversed(inside):
                text = text[:a] + text[b:]
            node.text = text
            if node.tag == _w("t"):
                node.set(_XML_SPACE, "preserve")


class _Package:
    """The opened file: its XML parts, editable, plus what else is inside."""

    def __init__(self, data: bytes):
        try:
            self.document = docx.Document(io.BytesIO(data))
            self.drop_hidden_parts()
            self.parts = list(self.document.part.package.iter_parts())
            self.roots = []  # (element, part to write back to or None)
            for part in self.parts:
                if hasattr(part, "element"):
                    self.roots.append((part.element, None))
                elif part.content_type.endswith("xml"):
                    parser = etree.XMLParser(resolve_entities=False, no_network=True)
                    self.roots.append((etree.fromstring(part.blob, parser), part))
        except AppError:
            raise
        except Exception as exc:  # damaged, password-protected or not really a .docx
            raise AppError("err_open") from exc

        for root, _ in self.roots:
            if next(root.iter(*_TRACKED), None) is not None:
                raise AppError("err_tracked")

    def drop_hidden_parts(self) -> None:
        """Comments, and the preview picture of page one that Word may store."""
        for rels in (self.document.part.rels, self.document.part.package.rels):
            for rid, rel in list(rels.items()):
                kind = rel.reltype.rsplit("/", 1)[-1].lower()
                if kind.startswith("comments") or kind in ("people", "thumbnail"):
                    del rels[rid]

    def has_unread_content(self) -> bool:
        """Pictures and embedded files, which the app does not look into."""
        return any(
            part.content_type.startswith("image/")
            or "/embeddings/" in str(part.partname)
            or "afchunk" in str(part.partname).lower()
            for part in self.parts
        )

    def streams(self) -> tuple[_Stream, list[_Stream]]:
        """The text a reader sees, then the copies and field codes behind it."""
        main, hidden = _Stream(), []
        for root, _ in self.roots:
            for paragraph in root.iter(*_PARAGRAPHS):
                codes = _Stream()
                if next(paragraph.iterancestors(f"{{{_MC}}}Fallback"), None) is None:
                    target = main
                else:  # Word's second copy of a text box, for old versions
                    target = _Stream()
                    hidden.append(target)
                _collect(paragraph, target, codes)
                target.add("\n")
                if codes.size:
                    hidden.append(codes)
        return main, hidden

    def save(self) -> bytes:
        for root, part in self.roots:
            if part is not None:
                part._blob = etree.tostring(
                    root, xml_declaration=True, encoding="UTF-8", standalone=True)
        out = io.BytesIO()
        self.document.save(out)
        return out.getvalue()


def _collect(element: etree._Element, stream: _Stream, codes: _Stream) -> None:
    for child in element:
        tag = child.tag
        if tag in _TEXTS:
            stream.add(child.text or "", child)
        elif tag in _SIGNS:
            stream.add(_SIGNS[tag], child)
        elif tag == _FIELD_CODE:
            codes.add(child.text or "", child)
        elif tag not in _SKIP and tag not in _PARAGRAPHS:
            _collect(child, stream, codes)


def _loose_texts(root: etree._Element):
    """Text outside paragraphs: properties, custom XML, picture descriptions."""
    for element in root.iter(etree.Element):
        if element.tag not in _TEXTS and element.text and element.text.strip():
            yield element.text, lambda v, e=element: setattr(e, "text", v)
        if element.tail and element.tail.strip():
            yield element.tail, lambda v, e=element: setattr(e, "tail", v)
        for name, value in element.attrib.items():
            if name in _TEXT_ATTRS or (name == _w("val") and element.tag in _TEXT_VAL_OWNERS):
                yield value, lambda v, e=element, n=name: e.set(n, v)


def extract(data: bytes) -> tuple[str, list[dict]]:
    """The document's text and any warnings for the review screen."""
    package = _Package(data)
    main, _ = package.streams()
    return main.text, [{"key": "warn_images", "params": {}}] if package.has_unread_content() else []


def redact(data: bytes, items: list[dict]) -> bytes:
    package = _Package(data)

    for root, _ in package.roots:
        for mark in list(root.iter(*_COMMENT_MARKS)):
            mark.getparent().remove(mark)

    properties = package.document.core_properties
    for name in ("title", "subject", "keywords", "comments", "category"):
        setattr(properties, name, "")

    # Cutting can bring two halves together into a new match, hence the loop.
    for _ in range(10):
        main, hidden = package.streams()
        work = [(s, spans) for s in (main, *hidden) if (spans := resolve_spans(s.text, items))]
        if not work:
            break
        for stream, spans in work:
            stream.delete(spans)

    for root, _ in package.roots:
        for value, assign in list(_loose_texts(root)):
            if (cleaned := cut(value, items)) != value:
                assign(cleaned)

    for part in package.parts:  # link targets
        for rel in part.rels.values():
            if rel.is_external and (cleaned := cut(rel.target_ref, items)) != rel.target_ref:
                rel._target = cleaned

    result = package.save()
    _verify(result, items)
    return result


def _verify(data: bytes, items: list[dict]) -> None:
    """Reads the finished file again. A file that still has a hidden string is not given out."""
    package = _Package(data)
    main, hidden = package.streams()
    texts = [s.text for s in (main, *hidden)]
    texts += [value for root, _ in package.roots for value, _ in _loose_texts(root)]
    if any(resolve_spans(text, items) for text in texts):
        raise AppError("err_verify")
