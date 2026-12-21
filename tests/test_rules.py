import pytest

from app.detect import rules
from app.detect.merge import build_items, cut, find_spans, resolve_spans

from .deeds import DEEDS

ALL = {"nume": True, "adresa": True, "cnp": True, "serie": True, "numar": True}


def found(text):
    return [(h.type, h.text) for h in rules.find_hits(text)]


def test_valid_cnp_is_found():
    assert found("CNP 1630615123457, născut") == [("cnp", "1630615123457")]


@pytest.mark.parametrize("digits", [
    "1630615123456",   # wrong last digit
    "1631315123457",   # month 13
    "1630600123457",   # day 0
    "0000000000000",
])
def test_invalid_cnp_is_left_alone(digits):
    assert found(f"CNP {digits}") == []


def test_cnp_inside_a_longer_number_is_left_alone():
    assert found("cont 91630615123457") == []


def test_checksum_ten_becomes_one():
    base = next(
        b for b in (f"1630615{n:05d}" for n in range(1000))
        if sum(int(d) * w for d, w in zip(b, rules._WEIGHTS)) % 11 == 10
    )
    assert rules.is_valid_cnp(base + "1")
    assert not rules.is_valid_cnp(base + "0")


@pytest.mark.parametrize("text, series, number", [
    ("CI seria XV nr. 123456", "XV", "123456"),
    ("C.I. seria XV, numărul 123456, eliberat", "XV", "123456"),
    ("B.I. seria XV nr.123456", "XV", "123456"),
    ("SERIA XV NR. 123456", "XV", "123456"),
    ("seria xv nr 123456", "xv", "123456"),
    ("seria și numărul XV 123456", "XV", "123456"),
    ("seria şi nr. XV 123456", "XV", "123456"),
    ("Seria: XV\nNumăr: 123456", "XV", "123456"),
    ("Seria\nNr.\nXV\n123456", "XV", "123456"),
    ("seria XV, având nr. 123456", "XV", "123456"),
    ("C.I. XV 123456", "XV", "123456"),
    ("cartea de identitate XV nr. 123456", "XV", "123456"),
    ("carte electronică de identitate nr. XB1234567", "XB", "1234567"),
    ("seria XB nr. 1234567", "XB", "1234567"),
    ("identificat prin XB1234567, emis", "XB", "1234567"),
    ("seria XV numa\u0306rul 123456", "XV", "123456"),
])
def test_series_and_number(text, series, number):
    assert found(text) == [("serie", series), ("numar", number)]


def test_number_without_series():
    assert found("carte de identitate nr. 123456") == [("numar", "123456")]


def test_series_without_number():
    assert found("buletin seria XV, eliberat") == [("serie", "XV")]


@pytest.mark.parametrize("text", [
    "număr cadastral 123456, înscris în cartea funciară nr. 123456",
    "încheierea nr. 654321 din 2024",
    "C.I.F. nr. 1234567", "cod fiscal RO1234567", "CF1234567",
    "seria nr. ", "Capitolul XV nr. 123456", "ci se va preda nr. 123456",
    "O serie de acte nr. 123456", "telefon 0722123456",
    "IBAN RO49AAAA1B31007593840000",
])
def test_other_numbers_are_left_alone(text):
    assert found(text) == []


def test_same_card_again_without_keywords():
    text = "C.I. seria XV nr. 123456. Titularul actului XV 123456 declară."
    assert cut(text, [{"type": "serie", "text": "XV"}, {"type": "numar", "text": "123456"}]) == (
        "C.I. seria  nr. . Titularul actului   declară.")


@pytest.mark.parametrize("text", ["seria XV nr. 123456", "XB1234567", "seria XB nr. 1234567"])
@pytest.mark.parametrize("on", ["serie", "numar"])
def test_each_switch_hides_only_its_own_part(text, on):
    series, number = [h.text for h in rules.find_hits(text)]
    items = build_items(text, {on: True}, [])
    assert [i["type"] for i in items] == [on]
    gone, kept = (series, number) if on == "serie" else (number, series)
    result = cut(text, items)
    assert gone not in result and kept in result


def test_series_does_not_hide_roman_numerals():
    text = "Capitolul XV. C.I. seria XV nr. 123456"
    assert cut(text, [{"type": "serie", "text": "XV"}]) == "Capitolul XV. C.I. seria  nr. 123456"


def test_everything_off_finds_nothing():
    text = "POPESCU ION, CNP 1630615123457, seria XV nr. 123456"
    assert build_items(text, dict.fromkeys(ALL, False), [{"type": "nume", "text": "POPESCU ION"}]) == []


@pytest.mark.parametrize("written", [
    "POPESCU ȘTEFAN", "Popescu \u015etefan", "popescu \u015ftefan", "Popescu  Ștefan",
    "Popescu\u00a0Ștefan", "Popescu\nȘtefan", "Popes-\ncu Ștefan",
    "Popescu S\u0326tefan", "Popescu S\u0327tefan", "Popes\u00adcu Ștefan",
    "POPESCU STEFAN",  # typed, or read by OCR, without diacritics
])
def test_every_way_of_writing_a_name_is_found(written):
    assert len(find_spans(f"Dl. {written}, major", "Popescu Ștefan")) == 1
    assert len(find_spans(f"___{written}___", "Popescu Ștefan")) == 1


def test_names_do_not_match_inside_other_words():
    assert find_spans("Ionescu a acționat prin Ion.", "Ion") == [(24, 27)]


def test_address_spacing_and_line_breaks():
    text = "domiciliat în str.Lalelelor  nr.7,\nbl. C2, ap.4, județul Iași."
    assert len(find_spans(text, "str. Lalelelor nr. 7, bl. C2, ap. 4, județul Iași")) == 1


def test_double_name_broken_at_its_own_hyphen():
    assert len(find_spans("doamna Pop-\nIonescu Ana", "Pop-Ionescu Ana")) == 1


def test_manual_text_falls_back_to_part_of_a_word():
    text = "Ion și Ionescu"
    assert resolve_spans(text, [{"type": "manual", "text": "Ion"}]) == [(0, 3)]
    assert resolve_spans(text, [{"type": "manual", "text": "Iones"}]) == [(7, 12)]


@pytest.mark.parametrize("name", DEEDS)
def test_rules_find_exactly_the_ids_of_each_deed(name):
    deed = DEEDS[name]
    assert {(h.type, h.text) for h in rules.find_hits("\n".join(deed["paragraphs"]))} == set(deed["ids"])


def test_surname_or_first_name_alone_is_hidden_too():
    name = [{"type": "nume", "text": "Gheorghiu Ion-Cosmin"}]
    text = ("Vânzătorul, domnul Gheorghiu, garantează. Doamna Moldovan și Domnul Gheorghiu "
            "semnează. Locuiește pe str. Ion Creangă nr. 5. Ion a semnat. GHEORGHIU a semnat. "
            "un gheorghiu mic. Gheorghiu Maria este sora lui. Cosmin-Ionuț e vecin.")
    hidden = [text[a:b] for a, b in resolve_spans(text, name)]
    # The client alone; not a street named after someone else, a lowercase word,
    # another person with the same surname, or another double name.
    assert hidden == ["Gheorghiu", "Gheorghiu", "Ion", "GHEORGHIU"]
