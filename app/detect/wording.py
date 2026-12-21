"""Names and addresses found from the fixed wording of deeds, with no AI.

Deeds introduce people the same way every time: "Subsemnatul POPESCU ION, domiciliat
în ...", "soția sa, Elena Pop", "Martori: ... și ...". These rules catch those forms,
so finding a party does not depend on one model answer. They miss what is written
freely; the model and the review screen cover the rest.
"""

import re

from .merge import ADDRESS, NAME, LINE_BREAK

_UPPER = "A-ZĂÂÎȘȚŞŢ"
_LOWER = "a-zăâîșțşţ"
_WORD = rf"(?:[{_UPPER}][{_LOWER}]+|[{_UPPER}]{{2,}})"
# A word split at a line end ("Popes-" + "cu") still counts as one.
_TOKEN = rf"{_WORD}(?:-{LINE_BREAK}?{_WORD}|-{LINE_BREAK}[{_LOWER}]+)*"
# Two to four capitalised words: "POPESCU ION", "Mihnea-Andrei Pavel".
_FULL_NAME = rf"{_TOKEN}(?:[ \t{LINE_BREAK}]+{_TOKEN}){{1,3}}(?![{_UPPER}{_LOWER}-])"

# Capitalised words that start the name of an office, a place or a document.
_NOT_A_NAME = {
    "agenția", "agentia", "banca", "biroul", "camera", "camerei", "cnp", "codul",
    "comuna", "consiliul", "direcția", "județul", "judecătoria", "municipiul", "notar",
    "notarial", "notarului", "oficiul", "orașul", "primăria", "public", "publici",
    "românia", "satul", "seria", "societatea", "spclep", "statul", "str", "tribunalul",
}

_POSSESSIVE = r"(?:meu|mea|său|sa|nostru|noastră|lor|lui|ei|tată|mamă|bunic|bunica)"
_ROLE = (
    r"(?:subsemna(?:tul|ta|ții|tele|ţii)|d-?l\.?|d-lui|domn(?:ul|ului)|doamn(?:a|ei)"
    r"|d-?na\.?|d-nei|numit(?:ul|a)|defunct(?:ul|a|ului|ei)|so[țţ](?:ul|ia|ului|iei)"
    r"|fi(?:ul|ica|ului|icei)|fratele|sora|mama|tat[ăa]l|nepo(?:tul|ata)"
    r"|martor(?:ul|a|ii|i)?(?:\s+asistent)?|mandatar(?:ul|a|ului)?|mandant(?:ul|a|ului|ei)"
    r"|[îi]mputernicit(?:ul|a|ului)|v[âa]nz[ăa]to(?:rul|area|rului)"
    r"|cump[ăa]r[ăa]to(?:rul|area|rului)|donato(?:rul|area|rului|rii)|donatar(?:ul|a|ului)"
    r"|mo[șş]tenitor(?:ul|ii|ul)?|[îi]ntre[țţ]inut(?:ul|a)|[îi]ntre[țţ]in[ăa]to(?:rul|area)"
    r"|[îi]mprumut[ăa]to(?:rul|area|rului)|[îi]mprumutat(?:ul|a|ului)"
    r"|interpret(?:ul|a)?|traduc[ăa]to(?:rul|area)|doctor(?:ul|ului)?|medic(?:ul|ului)?|dr\.)"
)
_AFTER_ROLE = rf"(?:\s+(?:autorizat[ăa]?|{_POSSESSIVE}))*\s*[,:]?\s*"
# What follows the name of a party in the paragraph that introduces it.
_INTRODUCES = (
    r"(?:cet[ăa][țţ]ean[ăa]?|n[ăa]scut[ăa]?|domicilia(?:t|tă|ți|ţi)|cu\s+domiciliul"
    r"|cu\s+re[șş]edin[țţ]a|CNP|fiul|fiica|fiu|fiic[ăa]|so[țţ]i[ea]?|so[țţ]|identificat[ăa]?"
    r"|legitimat[ăa]?|posesor|posesoare|[îi]n\s+calitate|de\s+cet[ăa][țţ]enie"
    r"|v[ăa]duv[ăa]?|c[ăa]s[ăa]torit[ăa]?|necăsătorit[ăa]?)"
)
_ROLE_ONLY = re.compile(rf"(?i:{_ROLE})")

_BY_ROLE = re.compile(rf"(?<![^\W_])(?i:{_ROLE}){_AFTER_ROLE}(?P<name>{_FULL_NAME})")
_BY_INTRODUCTION = re.compile(rf"(?P<name>{_FULL_NAME})\s*,\s*(?i:{_INTRODUCES})\b")
_AND_THEN = re.compile(
    rf"\s*(?:,|[șş]i)\s*(?:(?i:{_ROLE}){_AFTER_ROLE})?(?P<name>{_FULL_NAME})")

_HOME = re.compile(
    r"(?<![^\W_])(?i:domicilia(?:t|tă|ți|te|ţi)|cu\s+domiciliul|av[âa]nd\s+domiciliul"
    r"|cu\s+re[șş]edin[țţ]a|av[âa]nd\s+re[șş]edin[țţ]a|cu\s+ultimul\s+domiciliu"
    r"|domiciliul\s+(?:actual|stabil|ales))\s+(?i:[îi]n|la)\s+"
)
# A part of an address, between two commas.
_ADDRESS_WORDS = (
    r"(?:str(?:ada)?|bd|b-dul|bulevardul|calea|aleea|[șş]os(?:eaua)?|pia[țţ]a|intrarea|splaiul"
    r"|nr|num[ăa]rul|bl(?:oc(?:ul)?)?|sc(?:ara)?|et(?:aj(?:ul)?)?|ap(?:artament(?:ul)?)?"
    r"|sector(?:ul)?|jud(?:e[țţ]ul)?|mun(?:icipiul)?|ora[șş](?:ul)?|or|com(?:una)?|sat(?:ul)?"
    r"|loc(?:alitatea)?|cod\s+po[șş]tal|cartier(?:ul)?|via|rue|stra[sß]e)"
)
_ADDRESS_PART = re.compile(
    rf"(?i:{_ADDRESS_WORDS})\b.*"
    rf"|{_TOKEN}(?:\s+{_TOKEN}){{0,2}}(?:\s+(?i:nr\.?|num[ăa]rul)\s*\S+)?"
)
_NOT_ADDRESS = re.compile(r"(?i:cnp|c\.?\s?i\.?|b\.?\s?i\.?|cei|seria)\b")
_ABBREVIATIONS = {"str", "nr", "bl", "sc", "et", "ap", "jud", "mun", "com", "or", "loc",
                  "bd", "sect", "sos", "șos", "int", "al", "cart"}


def _clean(text: str) -> str:
    """One line of text; a word split at a line end is joined again."""
    text = re.sub(rf"-{LINE_BREAK}(?=[{_LOWER}])", "", text)
    text = text.replace(f"-{LINE_BREAK}", "-")
    return " ".join(text.split())


def _trim(name: str) -> str | None:
    """The name without a role word in front ("Domnul ..."), or None if not a name."""
    words = name.split()
    while words and _ROLE_ONLY.fullmatch(words[0]):
        words.pop(0)
    lowered = {w.lower() for w in re.split(r"[\s-]+", " ".join(words))}
    return " ".join(words) if len(words) >= 2 and not _NOT_A_NAME & lowered else None


def _starts_a_part(text: str, at: int) -> bool:
    """Whether a name at `at` opens a paragraph, a list item or a clause."""
    before = text[:at].rstrip(" \t")
    return (not before or before[-1] in ",;:(\n" + LINE_BREAK
            or re.search(r"(?:^|\s)(?:[șş]i|\d+[.)]|[a-z][.)]|[-–•])$", before) is not None)


def find_names(text: str) -> list[str]:
    names: dict[str, None] = {}  # in order, once each
    for pattern in (_BY_ROLE, _BY_INTRODUCTION):
        for match in pattern.finditer(text):
            if pattern is _BY_INTRODUCTION and not _starts_a_part(text, match.start()):
                continue
            found, end = [match.group("name")], match.end("name")
            # "Martori: Lupu Simona și Nistor Paul"
            while (more := _AND_THEN.match(text, end)) is not None:
                found.append(more.group("name"))
                end = more.end("name")
            names.update((n, None) for n in (_trim(_clean(f)) for f in found) if n)
    return list(names)


def _sentence_end(part: str) -> int | None:
    """Where a sentence ends inside an address part, if it does."""
    for match in re.finditer(r"\.\s+(?=[A-ZĂÂÎȘȚŞŢ])", part):
        before = re.findall(r"[\w]+$", part[:match.start()])
        if not before or before[0].lower() not in _ABBREVIATIONS:
            return match.start()
    return None


def find_addresses(text: str) -> list[str]:
    addresses = []
    for match in _HOME.finditer(text):
        tail = text[match.end():match.end() + 300]
        tail = re.split(r"[;:\n(]", tail, maxsplit=1)[0]
        kept: list[str] = []
        for part in tail.split(","):
            stop = _sentence_end(part)
            piece = _clean(part[:stop] if stop is not None else part)
            if not piece or _NOT_ADDRESS.match(piece) or not _ADDRESS_PART.fullmatch(piece):
                break
            kept.append(piece)
            if stop is not None:
                break
        address = ", ".join(kept).rstrip(".")
        if kept and re.search(r"\d", address) or len(kept) >= 2:
            addresses.append(address)
    return addresses


def detect(text: str, switches: dict[str, bool]) -> list[dict]:
    hits = []
    if switches.get(NAME):
        hits += [{"type": NAME, "text": name} for name in find_names(text)]
    if switches.get(ADDRESS):
        hits += [{"type": ADDRESS, "text": a} for a in find_addresses(text)]
    return hits
