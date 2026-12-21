import pytest

from app.detect.wording import find_addresses, find_names


@pytest.mark.parametrize("text, names", [
    ("Subsemnatul POPESCU ION, domiciliat în", ["POPESCU ION"]),
    ("Domnul Cosmin-Radu Ilie, cu reședința în", ["Cosmin-Radu Ilie"]),
    ("și soția sa, Elena IORDACHE, născută la", ["Elena IORDACHE"]),
    ("succesiunea defunctului meu tată, Enăchescu Petre, decedat", ["Enăchescu Petre"]),
    ("Martori: Lupu Simona și Nistor Paul.", ["Lupu Simona", "Nistor Paul"]),
    ("- RUSU Adriana, domiciliată în Italia", ["RUSU Adriana"]),
    ("interpretul autorizat Sârbu Teodora.", ["Sârbu Teodora"]),
    ("Popes-\vcu Ion, cetățean român", ["Popescu Ion"]),
])
def test_names(text, names):
    assert find_names(text) == names


@pytest.mark.parametrize("text", [
    "Notar public, Popa Mihaela.",
    "Redactat la Biroul Individual Notarial Dumitrescu Adrian, cu sediul în Cluj-Napoca.",
    "în fața notarului public Vlad Sorina, cu sediul în Timişoara.",
    "la Agenția Națională de Administrare Fiscală, în calitate de autoritate",
    "Donatorii Iordache transmit",  # one word alone is not taken for a name
])
def test_not_names(text):
    assert find_names(text) == []


@pytest.mark.parametrize("text, address", [
    ("domiciliat în mun. Cluj-Napoca, str. Fântânelor nr. 12, bl. A3, ap. 17, jud. Cluj, "
     "identificat cu C.I.", "mun. Cluj-Napoca, str. Fântânelor nr. 12, bl. A3, ap. 17, jud. Cluj"),
    ("domiciliată în Italia, Torino, Via Roma nr. 12, CNP 1", "Italia, Torino, Via Roma nr. 12"),
    ("cu ultimul domiciliu în satul Corbeanca, str. Morii nr. 31, județul Ilfov, se constată",
     "satul Corbeanca, str. Morii nr. 31, județul Ilfov"),
    ("cu domiciliul în comuna Giroc, str. Viilor nr. 6, judeţul Timiş. Declar că",
     "comuna Giroc, str. Viilor nr. 6, judeţul Timiş"),
    ("domiciliat în orașul Cluj-\vNapoca, Str. Lungă nr. 5; iar", "orașul Cluj-Napoca, Str. Lungă nr. 5"),
])
def test_addresses(text, address):
    assert find_addresses(text) == [address]


@pytest.mark.parametrize("text", [
    "apartamentul situat în mun. Turda, str. Salinelor nr. 8, ap. 3, jud. Cluj",
    "cu sediul în Cluj-Napoca, bd. Eroilor nr. 1",
    "domiciliat în fapt la o rudă",
])
def test_not_addresses(text):
    assert find_addresses(text) == []
