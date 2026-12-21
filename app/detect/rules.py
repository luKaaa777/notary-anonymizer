"""Finds CNP, ID series and ID number with plain rules, no AI.

Six-digit numbers are everywhere in deeds (land book, cadastral, file numbers), so
a number only counts when it is tied to a series or to the name of an ID document.
"""

import re
from dataclasses import dataclass

CNP, SERIES, NUMBER = "cnp", "serie", "numar"
RULE_TYPES = (CNP, SERIES, NUMBER)

_WEIGHTS = (2, 7, 9, 1, 4, 6, 3, 5, 8, 2, 7, 9)


@dataclass(frozen=True)
class Hit:
    type: str
    start: int
    end: int
    text: str


def is_valid_cnp(digits: str) -> bool:
    if not re.fullmatch(r"[0-9]{13}", digits):
        return False
    if not (1 <= int(digits[3:5]) <= 12 and 1 <= int(digits[5:7]) <= 31):
        return False
    r = sum(int(d) * w for d, w in zip(digits, _WEIGHTS)) % 11
    return int(digits[12]) == (1 if r == 10 else r)


# "nr.", "nr", "număr", "numărul"; ă may be decomposed (a + U+0306)
_NR = r"(?i:nr|num(?:ă|a\u0306|a)r(?:ul)?)(?![^\W\d_])\s*[.:]?"
_AND = r"(?i:[sșş]i|cu|av[âa]nd)\b"
_SEP = r"[\s,;:/|\u2013-]*"
_DIGITS = r"(?P<n>[0-9]{6,7})(?![0-9])"
_TAIL = rf"{_SEP}(?:{_AND}{_SEP})?(?:{_NR}{_SEP})?{_DIGITS}"
_LETTERS = r"(?P<s>(?!(?i:nr|no))[A-Z]{2})"
_ANY_LETTERS = r"(?P<s>(?!(?i:nr|no))[A-Za-z]{2})"
_SERIA = r"(?<![^\W_])(?i:seri[ae]i?)\b"
# Abbreviations must be capitals: "ci" is a common Romanian word.
_CARD = (
    r"(?<![^\W_])(?:C\.\s?I\.?|CI|B\.\s?I\.?|BI|CIS|CEI"
    r"|(?i:c[ăa]r[țţt]i?(?:i|ea)?\s+(?:electronic[ăa]\s+)?de\s+identitate)"
    r"|(?i:cartea\s+(?:electronic[ăa]\s+)?de\s+identitate)"
    r"|(?i:carte\s+(?:electronic[ăa]\s+)?de\s+identitate)"
    r"|(?i:act(?:ul|ului)?\s+de\s+identitate)"
    r"|(?i:buletin(?:ul|ului)?(?:\s+de\s+identitate)?))"
    r"(?:\s+(?i:electronic[ăa]|simpl[ăa]|provizorie))?(?![^\W_])"
)

_PATTERNS = [
    # seria XV nr. 123456 / seria xv 123456
    re.compile(rf"{_SERIA}{_SEP}{_ANY_LETTERS}{_TAIL}"),
    # seria și numărul XV 123456 / Seria | Nr. | XV | 123456
    re.compile(rf"{_SERIA}{_SEP}(?:{_AND}{_SEP})?{_NR}{_SEP}{_ANY_LETTERS}{_TAIL}"),
    # seria XV with the number elsewhere or missing
    re.compile(rf"{_SERIA}{_SEP}{_LETTERS}(?![^\W_])"),
    # C.I. XV 123456 / CEI nr. XB1234567
    re.compile(rf"{_CARD}{_SEP}(?:{_AND}{_SEP})?(?:{_NR}{_SEP})?{_LETTERS}{_TAIL}"),
    # carte de identitate nr. 123456
    re.compile(rf"{_CARD}{_SEP}(?:{_AND}{_SEP})?{_NR}{_SEP}{_DIGITS}"),
    # XB1234567 with no words around it. RO+digits is a tax code, CF a land book.
    re.compile(r"(?<![^\W_])(?P<s>(?!RO|CF|NR)[A-Z]{2})(?P<n>[0-9]{7})(?![^\W_])"),
]


def find_hits(text: str) -> list[Hit]:
    hits: set[Hit] = set()

    def add(type_: str, start: int, end: int) -> None:
        hits.add(Hit(type_, start, end, text[start:end]))

    for m in re.finditer(r"(?<![0-9])[0-9]{13}(?![0-9])", text):
        if is_valid_cnp(m.group()):
            add(CNP, *m.span())

    pairs: set[tuple[str, str]] = set()
    for pattern in _PATTERNS:
        for m in pattern.finditer(text):
            groups = m.groupdict()
            if groups.get("s"):
                add(SERIES, *m.span("s"))
            if groups.get("n"):
                add(NUMBER, *m.span("n"))
            if groups.get("s") and groups.get("n"):
                pairs.add((groups["s"], groups["n"]))

    # The same card mentioned again without "seria" or "C.I." in front of it.
    for series, number in pairs:
        again = re.compile(
            rf"(?<![^\W_])(?P<s>(?i:{series})){_SEP}(?:{_NR}{_SEP})?(?P<n>{number})(?![0-9])"
        )
        for m in again.finditer(text):
            add(SERIES, *m.span("s"))
            add(NUMBER, *m.span("n"))

    return sorted(hits, key=lambda h: (h.start, h.end, h.type))


def mask(text: str) -> str:
    """Replaces every ID found by the rules with a token such as [CNP_1]."""
    names = {CNP: "CNP", SERIES: "SERIE", NUMBER: "NUMAR"}
    tokens: dict[tuple[str, str], str] = {}
    counts = dict.fromkeys(names, 0)
    out, pos = [], 0
    for hit in find_hits(text):
        if hit.start < pos:
            continue
        key = (hit.type, hit.text.upper())
        if key not in tokens:
            counts[hit.type] += 1
            tokens[key] = f"[{names[hit.type]}_{counts[hit.type]}]"
        out += [text[pos:hit.start], tokens[key]]
        pos = hit.end
    return "".join(out) + text[pos:]
