"""Joins the hits from rules and model, and finds every occurrence of a hidden string.

The same `resolve_spans` decides what gets cut and checks afterwards that nothing is
left, so both file handlers and their final check always agree.
"""

import re
import unicodedata
from functools import lru_cache

from . import rules

NAME, ADDRESS, MANUAL = "nume", "adresa", "manual"
TYPES = (NAME, ADDRESS, rules.CNP, rules.SERIES, rules.NUMBER)

Span = tuple[int, int]

# In extracted text "\n" ends a paragraph and this marks a line break inside one.
# Both count as white space in a pattern.
LINE_BREAK = "\v"

# Letters that count as the same: Romanian text mixes comma-below and cedilla, and
# names are often typed, or read by OCR, without diacritics.
_SAME_LETTERS = [set("aăâ"), set("iî"), set("sșş"), set("tțţ")]
_SAME = {ch: group for group in _SAME_LETTERS for ch in group}
_PLAIN = str.maketrans({ch: sorted(group)[0] for group in _SAME_LETTERS for ch in group})
_HYPHENS = "-\u2010\u2011\u2013"
_INVISIBLE = r"[\u00ad\u200b-\u200d\u2060\ufeff]*"
# Inside a word: invisible characters, or a hyphen added at the end of a line.
_JOIN = rf"{_INVISIBLE}(?:[-\u2010\u00ad]\s*[\n\v]\s*)?"
_CONTEXT = 90


def _char_pattern(ch: str) -> str:
    lower = ch.lower()
    variants = {ch, lower, ch.upper()}
    for letter in _SAME.get(lower, ()):
        variants |= {letter, letter.upper()}
    variants |= {unicodedata.normalize("NFD", v) for v in variants}
    ordered = sorted(variants, key=lambda v: (-len(v), v))
    return ordered[0] if len(ordered) == 1 and ch.isalnum() else (
        "(?:" + "|".join(map(re.escape, ordered)) + ")"
    )


@lru_cache(maxsize=2048)
def _compile(needle: str, bounded: bool) -> re.Pattern | None:
    needle = " ".join(unicodedata.normalize("NFC", needle).split())
    if not needle:
        return None
    parts: list[str] = []
    for i, ch in enumerate(needle):
        prev = needle[i - 1] if i else ""
        if ch == " ":
            if prev not in ".,;:":  # the punctuation already allows spaces after it
                parts.append(r"\s+")
        elif ch in _HYPHENS:
            parts.append(rf"\s*[{_HYPHENS}]\s*")
        elif ch in ".,;:":
            parts.append(re.escape(ch) + r"\s*")
        else:
            if prev.isalnum() and ch.isalnum():
                parts.append(_JOIN)
            parts.append(_char_pattern(ch))
    pattern = "".join(parts)
    if needle[-1] in ".,;:":
        pattern = pattern.removesuffix(r"\s*")
    if bounded:
        # "_" does not count as a letter: forms often have "____POPESCU ION____".
        if needle[0].isalnum():
            pattern = r"(?<![^\W_])" + pattern
        if needle[-1].isalnum():
            pattern += r"(?![^\W_]|[\u0300-\u036f])"
    return re.compile(pattern)


def find_spans(text: str, needle: str, bounded: bool = True) -> list[Span]:
    pattern = _compile(needle, bounded)
    return [m.span() for m in pattern.finditer(text)] if pattern else []


def find_manual(text: str, needle: str) -> list[Span]:
    """Whole words first; if there are none, any place the characters appear."""
    return find_spans(text, needle) or find_spans(text, needle, bounded=False)


def normal(text: str) -> str:
    """One form for strings that differ only in case, spacing or diacritics."""
    text = unicodedata.normalize("NFC", text).lower().translate(_PLAIN)
    return " ".join(text.split())


# Words that can come back inside a name but do not identify anyone on their own.
_NOT_A_NAME_PART = {
    "domnul", "domnului", "doamna", "doamnei", "subsemnatul", "subsemnata", "numitul",
    "numita", "defunctul", "defuncta", "defunctului", "defunctei", "sotul", "sotia",
    "notar", "public", "cetatean", "cetateana", "biroul", "individual", "notarial",
    "banca", "comuna", "judetul", "municipiul", "orasul", "satul", "romania", "strada",
}


def name_parts(name: str) -> list[str]:
    """The surname and each first name alone: deeds also say "domnul Popescu"."""
    whole = normal(name)
    parts = []
    for word in re.findall(rf"[^\W\d_]+(?:[{_HYPHENS}][^\W\d_]+)*", name):
        for part in [word, *re.split(f"[{_HYPHENS}]", word)]:
            plain = normal(part)
            if (len(plain) >= 3 and plain != whole and plain not in _NOT_A_NAME_PART
                    and part not in parts):
                parts.append(part)
    return parts


def _parts_alone(text: str, name: str) -> list[Span]:
    """Places where a part of the name stands alone, written as a name.

    It must start with a capital, and the words beside it must not be other
    capitalised words: "domnul Popescu," is the client, "str. Ion Creangă" is not.
    """
    parts = name_parts(name)
    allowed = {normal(p) for p in parts} | _NOT_A_NAME_PART
    found = []
    for part in parts:
        for start, end in find_spans(text, part):
            if not text[start].isupper():
                continue
            before = re.search(rf"([^\W\d_]+)(?:[ \t]+|[{_HYPHENS}])$", text[max(0, start - 40):start])
            after = re.match(rf"(?:[ \t]+|[{_HYPHENS}])([^\W\d_]+)", text[end:end + 40])
            beside = [m.group(1) for m in (before, after) if m]
            if not any(w[0].isupper() and normal(w) not in allowed for w in beside):
                found.append((start, end))
    return found


def resolve_spans(text: str, items: list[dict]) -> list[Span]:
    """Every place in `text` to hide for the given items, overlaps joined."""
    spans: list[Span] = []
    rule_hits = rules.find_hits(text)
    for item in items:
        type_, value = item["type"], item["text"]
        if type_ in rules.RULE_TYPES:
            spans += [
                (h.start, h.end)
                for h in rule_hits
                if h.type == type_ and h.text.upper() == value.upper()
            ]
            # Digits are safe to search for anywhere. A two-letter series is not:
            # "XV" is also the Roman numeral in "Capitolul XV".
            if type_ != rules.SERIES:
                spans += [
                    m.span()
                    for m in re.finditer(rf"(?<![0-9]){re.escape(value)}(?![0-9])", text)
                ]
        elif type_ == MANUAL:
            spans += find_manual(text, value)
        else:
            spans += find_spans(text, value)
            if type_ == NAME:
                spans += _parts_alone(text, value)
    return join_spans(spans)


def join_spans(spans: list[Span]) -> list[Span]:
    joined: list[Span] = []
    for start, end in sorted(spans):
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(end, joined[-1][1]))
        else:
            joined.append((start, end))
    return joined


def cut(text: str, items: list[dict]) -> str:
    """`text` without any hidden string."""
    # Cutting can bring two halves together into a new match, hence the loop.
    while spans := resolve_spans(text, items):
        for start, end in reversed(spans):
            text = text[:start] + text[end:]
    return text


def context(text: str, span: Span) -> dict:
    """The sentence around a hit, shortened to fit one line or two."""
    start, end = span
    left = text.rfind("\n", 0, start) + 1
    right = text.find("\n", end)
    right = len(text) if right < 0 else right
    before, after = (re.sub(r"\s+", " ", part) for part in (text[left:start], text[end:right]))
    if len(before) > _CONTEXT:
        before = "…" + before[-_CONTEXT:].split(" ", 1)[-1]
    if len(after) > _CONTEXT:
        after = after[:_CONTEXT].rsplit(" ", 1)[0] + "…"
    return {"before": before, "match": " ".join(text[start:end].split()), "after": after}


def build_items(text: str, switches: dict[str, bool], model_hits: list[dict]) -> list[dict]:
    """One entry per distinct string, with a count and the first place it appears."""
    found: dict[tuple[str, str], dict] = {}
    for hit in rules.find_hits(text):
        if switches.get(hit.type):
            found.setdefault((hit.type, hit.text.upper()), {"type": hit.type, "text": hit.text})
    for hit in model_hits:
        if switches.get(hit["type"]):
            found.setdefault((hit["type"], normal(hit["text"])), hit)

    items = []
    for item in found.values():
        spans = resolve_spans(text, [item])
        if spans:
            items.append({**item, "count": len(spans), "context": context(text, spans[0]),
                          "_at": spans[0][0]})
    items.sort(key=lambda i: (TYPES.index(i["type"]), i.pop("_at")))
    return items
