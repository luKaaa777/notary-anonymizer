"""Invented deeds. No person, address or ID here belongs to anyone real.

`names` and `addresses` must disappear, `keep` must survive.
"""

from app.detect.rules import is_valid_cnp


def cnp(first_twelve: str) -> str:
    return next(first_twelve + d for d in "0123456789" if is_valid_cnp(first_twelve + d))


CNP_A, CNP_B, CNP_C, CNP_D = (
    "1630615123457", cnp("268041722891"), cnp("185112340117"), cnp("291022615432"))
CNP_E, CNP_F, CNP_G, CNP_H, CNP_I, CNP_J, CNP_K, CNP_L = (
    cnp("158090308123"), cnp("262111508765"), cnp("500030308111"), cnp("241050329876"),
    cnp("178072029334"), cnp("169121335002"), cnp("280060140019"), cnp("287041912345"))
CNP_M, CNP_N, CNP_O = cnp("190082512344"), cnp("273031046120"), cnp("165010252226")

DEEDS = {
    "contract_vanzare": {
        "title": "CONTRACT DE VÂNZARE",
        "header": "Dosar privind pe POPESCU ION",
        "paragraphs": [
            "Între subsemnații:",
            f"1. POPESCU ION, cetățean român, domiciliat în mun. Cluj-Napoca, str. Fântânelor nr. 12, bl. A3, sc. 2, ap. 17, jud. Cluj, identificat cu C.I. seria XV nr. 482913, eliberată de SPCLEP Cluj-Napoca la data de 12.03.2019, CNP {CNP_A}, în calitate de vânzător, și",
            f"2. ȘTEFĂNESCU MARIA-ELENA, cetățean român, domiciliată în orașul Florești, str. Teilor nr. 4, județul Cluj, identificată cu cartea electronică de identitate nr. XB1234567, CNP {CNP_B}, în calitate de cumpărător,",
            "a intervenit prezentul contract, în următoarele condiții:",
            "Capitolul XV. Obiectul contractului. Subsemnatul Popescu Ion vând doamnei Ştefănescu Maria-Elena apartamentul situat în mun. Turda, str. Salinelor nr. 8, ap. 3, jud. Cluj, având număr cadastral 654321, înscris în cartea funciară nr. 654321 Turda.",
            "Prețul vânzării este de 95.000 euro, plătit prin transfer bancar în contul RO49AAAA1B31007593840000.",
            "Impozitul a fost achitat cu chitanța nr. 778899. Numărul de înregistrare 1630615123456 nu este un CNP.",
            "Redactat și autentificat la Biroul Individual Notarial Dumitrescu Adrian, cu sediul în Cluj-Napoca, bd. Eroilor nr. 1, astăzi, 14.12.2026.",
            "Notar public, Dumitrescu Adrian",
        ],
        "table": [["Vânzător", "Cumpărător"], ["POPESCU ION", "ȘTEFĂNESCU MARIA-ELENA"]],
        "names": ["POPESCU ION", "ȘTEFĂNESCU MARIA-ELENA"],
        "addresses": [
            "mun. Cluj-Napoca, str. Fântânelor nr. 12, bl. A3, sc. 2, ap. 17, jud. Cluj",
            "orașul Florești, str. Teilor nr. 4, județul Cluj"],
        "ids": [("cnp", CNP_A), ("cnp", CNP_B), ("serie", "XV"), ("numar", "482913"),
                ("serie", "XB"), ("numar", "1234567")],
        "keep": ["Dumitrescu Adrian", "str. Salinelor nr. 8", "654321", "778899",
                 "1630615123456", "Capitolul XV", "RO49AAAA1B31007593840000"],
    },
    "procura_speciala": {
        "title": "PROCURĂ SPECIALĂ",
        "header": "",
        "paragraphs": [
            f"Subsemnata, Munteanu Ioana-Cristina, domiciliată în București, sectorul 3, Calea Vitan nr. 110, bl. V5, et. 4, ap. 22, posesoare a C.I. seria RK numărul 445566, CNP {CNP_D}, împuternicesc prin prezenta pe domnul",
            f"Țurcanu Vasile, domiciliat în comuna Voluntari, strada Plopilor numărul 9, județul Ilfov, identificat prin CI RX 998877, CNP {CNP_C}, pentru ca în numele meu și pentru mine să mă reprezinte la Agenția Națională de Administrare Fiscală și la Primăria Sectorului 3.",
            "Mandatarul Țurcanu Vasile va putea semna, depune și ridica orice înscris în numele mandantei Munteanu Ioana-Cristina.",
            "Martor asistent: Georgescu Dan-Andrei.",
            "Prezenta procură este valabilă 3 ani. Notar public, Enache Roxana.",
        ],
        "table": None,
        "names": ["Munteanu Ioana-Cristina", "Țurcanu Vasile", "Georgescu Dan-Andrei"],
        "addresses": [
            "București, sectorul 3, Calea Vitan nr. 110, bl. V5, et. 4, ap. 22",
            "comuna Voluntari, strada Plopilor numărul 9, județul Ilfov"],
        "ids": [("cnp", CNP_D), ("cnp", CNP_C), ("serie", "RK"), ("numar", "445566"),
                ("serie", "RX"), ("numar", "998877")],
        "keep": ["Enache Roxana", "Agenția Națională de Administrare Fiscală"],
    },
    "certificat_mostenitor": {
        "title": "CERTIFICAT DE MOȘTENITOR nr. 45 din 10.11.2026",
        "header": "",
        "paragraphs": [
            "În urma dezbaterii succesiunii defunctului BĂLAN GHEORGHE, decedat la data de 02.02.2026, cu ultimul domiciliu în satul Corbeanca, str. Morii nr. 31, județul Ilfov, se constată că moștenitori sunt:",
            f"BĂLAN ANA, soție supraviețuitoare, cu domiciliul în satul Corbeanca, str. Morii nr. 31, județul Ilfov, CNP {CNP_B}, C.I. seria IF nr. 700123, cu o cotă de 1/4;",
            f"BĂLAN RADU-MIHAI, fiu, domiciliat în mun. Ploiești, bd. Republicii nr. 77, bl. 12, ap. 5, jud. Prahova, CNP {CNP_C}, C.I. seria PX nr. 300456, cu o cotă de 3/4.",
            "Masa succesorală se compune din terenul în suprafață de 500 mp, situat în comuna Snagov, tarlaua 12, parcela 45, județul Ilfov, număr cadastral 102030.",
            "Martori: Lupu Simona și Nistor Paul.",
            "Notar public, Enache Roxana",
        ],
        "table": None,
        "names": ["BĂLAN GHEORGHE", "BĂLAN ANA", "BĂLAN RADU-MIHAI", "Lupu Simona", "Nistor Paul"],
        "addresses": [
            "satul Corbeanca, str. Morii nr. 31, județul Ilfov",
            "mun. Ploiești, bd. Republicii nr. 77, bl. 12, ap. 5, jud. Prahova"],
        "ids": [("cnp", CNP_B), ("cnp", CNP_C), ("serie", "IF"), ("numar", "700123"),
                ("serie", "PX"), ("numar", "300456")],
        "keep": ["Enache Roxana", "tarlaua 12, parcela 45", "102030"],
    },
    "contract_donatie": {
        "title": "CONTRACT DE DONAȚIE",
        "header": "",
        "paragraphs": [
            "Subsemnații:",
            f"Ion-Cătălin IORDACHE, născut la data de 03.09.1958, CNP {CNP_E}, și soția sa, Elena IORDACHE, născută la data de 15.11.1962, CNP {CNP_F}, ambii domiciliați în municipiul Brașov, Str. Lungă nr. 105A, et. 2, ap. 9, județul Brașov, identificați cu C.I. seria BV nr. 908172 și, respectiv, C.I. seria BV nr. 908173, în calitate de donatori,",
            f"și nepotul nostru, Mihnea-Andrei Pavel, cu domiciliul în comuna Sânpetru, Str. Morii nr. 2, județul Brașov, posesor al cărții de identitate seria BV nr. 611203, CNP {CNP_G}, în calitate de donatar,",
            "am convenit încheierea prezentului contract de donație, după cum urmează:",
            "Donatorii Iordache transmit, cu titlu gratuit, dreptul de proprietate asupra terenului intravilan în suprafață de 742 mp, situat în comuna Hărman, str. Câmpului nr. 40, județul Brașov, înscris în cartea funciară nr. 104477 a comunei Hărman, număr cadastral 104477.",
            "Donatarul Mihnea-Andrei Pavel declară că acceptă donația.",
            "Valoarea de impozitare este de 88.000 lei, conform grilei Camerei Notarilor Publici Brașov.",
            "Autentificat de notar public Constantinescu Laura, Societatea Profesională Notarială Constantinescu și Asociații.",
        ],
        "table": None,
        "names": ["Ion-Cătălin IORDACHE", "Elena IORDACHE", "Iordache", "Mihnea-Andrei Pavel"],
        "addresses": [
            "municipiul Brașov, Str. Lungă nr. 105A, et. 2, ap. 9, județul Brașov",
            "comuna Sânpetru, Str. Morii nr. 2, județul Brașov"],
        "ids": [("cnp", CNP_E), ("cnp", CNP_F), ("cnp", CNP_G), ("serie", "BV"),
                ("numar", "908172"), ("numar", "908173"), ("numar", "611203")],
        "keep": ["Constantinescu Laura", "str. Câmpului nr. 40", "104477", "88.000 lei",
                 "Camerei Notarilor Publici Brașov"],
    },
    "contract_intretinere": {
        "title": "CONTRACT DE ÎNTREȚINERE",
        "header": "",
        "paragraphs": [
            "Între părțile contractante:",
            f"Doamna Floarea Dobre, născută la data de 03.05.1941 în comuna Măgurele, domiciliată în comuna Măgurele, sat Alunișu nr. 214, județul Prahova, legitimată cu B.I. seria GF nr. 512377, CNP {CNP_H}, în calitate de întreținută, și",
            f"Domnul Cosmin-Radu Ilie, cu reședința în orașul Sinaia, Str. Gării nr. 3, ap. 1, județul Prahova, identificat prin carte de identitate seria PH nr. 734455, CNP {CNP_I}, în calitate de întreținător,",
            "a intervenit următorul contract:",
            "Art. 1. Întreținuta transmite întreținătorului dreptul de proprietate asupra casei de locuit și terenului aferent, situate în sat Alunișu nr. 215, comuna Măgurele, județul Prahova, cu număr cadastral 21455.",
            "Art. 2. În schimb, domnul Ilie Cosmin-Radu se obligă să îi asigure doamnei Dobre Floarea hrană, îmbrăcăminte, îngrijire medicală și locuință pe tot restul vieții.",
            "Art. 3. Contractul s-a încheiat în prezența doctorului Matei Horia, medic de familie, care atestă că întreținuta are discernământ.",
            "Încheiat la Biroul Notarial Ursu Mircea, din orașul Câmpina, la data de 01.12.2026.",
        ],
        "table": [["Întreținută", "Întreținător"], ["Floarea Dobre", "Cosmin-Radu Ilie"]],
        "names": ["Floarea Dobre", "Cosmin-Radu Ilie", "Ilie Cosmin-Radu", "Dobre Floarea",
                  "Matei Horia"],
        "addresses": [
            "comuna Măgurele, sat Alunișu nr. 214, județul Prahova",
            "orașul Sinaia, Str. Gării nr. 3, ap. 1, județul Prahova"],
        "ids": [("cnp", CNP_H), ("cnp", CNP_I), ("serie", "GF"), ("numar", "512377"),
                ("serie", "PH"), ("numar", "734455")],
        "keep": ["Ursu Mircea", "sat Alunișu nr. 215", "21455", "orașul Câmpina"],
    },
    "declaratie_acceptare": {
        "title": "DECLARAŢIE DE ACCEPTARE A SUCCESIUNII",
        "header": "",
        "paragraphs": [
            f"Subsemnatul ENĂCHESCU Liviu-Marian, cetăţean român, născut la data de 13.12.1969 în municipiul Timişoara, cu domiciliul în Timişoara, Calea Şagului nr. 54, sc. B, ap. 11, judeţul Timiş, identificat cu CI seria TZ nr. 155667, CNP {CNP_J},",
            "declar pe propria răspundere că accept succesiunea defunctului meu tată, Enăchescu Petre, decedat la data de 20.08.2026, cu ultimul domiciliu în comuna Giroc, str. Viilor nr. 6, judeţul Timiş.",
            "Declar că am luat cunoştinţă de prevederile art. 1.100 din Codul civil şi că defunctul nu a lăsat testament.",
            "Alţi moştenitori ai defunctului sunt sora mea, Ţurcan Diana-Maria, şi mama mea, Enăchescu Ileana.",
            "Prezenta declaraţie a fost dată în faţa notarului public Vlad Sorina, cu sediul în Timişoara, Piaţa Unirii nr. 3.",
        ],
        "table": None,
        "names": ["ENĂCHESCU Liviu-Marian", "Enăchescu Petre", "Ţurcan Diana-Maria",
                  "Enăchescu Ileana"],
        "addresses": [
            "Timişoara, Calea Şagului nr. 54, sc. B, ap. 11, judeţul Timiş",
            "comuna Giroc, str. Viilor nr. 6, judeţul Timiş"],
        "ids": [("cnp", CNP_J), ("serie", "TZ"), ("numar", "155667")],
        "keep": ["Vlad Sorina", "Piaţa Unirii nr. 3", "art. 1.100"],
    },
    "partaj_voluntar": {
        "title": "ACT DE PARTAJ VOLUNTAR",
        "header": "",
        "paragraphs": [
            "Părțile:",
            f"- RUSU Adriana, domiciliată în Italia, Torino, Via Roma nr. 12, CNP {CNP_K}, identificată cu cartea electronică de identitate nr. ZT0012345, reprezentată prin mandatar,",
            f"- RUSU Bogdan-Ștefan, domiciliat în municipiul Iași, Șoseaua Păcurari nr. 88, bl. 540, sc. A, et. 3, ap. 14, județul Iași, CNP {CNP_L}, CI seria MZ nr. 220011,",
            f"- MOCANU Corina, născută Rusu, domiciliată în municipiul Bacău, Aleea Ghioceilor nr. 1, ap. 2, județul Bacău, CNP {CNP_M}, C.I. seria ZC nr. 887766,",
            f"- RUSU Dumitru, domiciliat în comuna Tomești, satul Chicerea nr. 17, județul Iași, CNP {CNP_N}, C.I. seria MX nr. 402030,",
            "în calitate de coproprietari, în cote egale de câte 1/4, ai imobilului situat în municipiul Iași, str. Sărărie nr. 145, înscris în cartea funciară nr. 150303 Iași,",
            "au hotărât ieșirea din indiviziune astfel: Rusu Bogdan-Ștefan primește imobilul și plătește celorlalți copărtași o sultă de câte 30.000 euro.",
            "Doamna Mocanu Corina și domnul Rusu Dumitru declară că au primit sulta.",
            "Notar public, Popa Mihaela.",
        ],
        "table": [["Copărtaș", "Cotă"], ["RUSU Adriana", "1/4"], ["RUSU Bogdan-Ștefan", "1/4"],
                  ["MOCANU Corina", "1/4"], ["RUSU Dumitru", "1/4"]],
        "names": ["RUSU Adriana", "RUSU Bogdan-Ștefan", "MOCANU Corina", "RUSU Dumitru"],
        "addresses": [
            "Italia, Torino, Via Roma nr. 12",
            "municipiul Iași, Șoseaua Păcurari nr. 88, bl. 540, sc. A, et. 3, ap. 14, județul Iași",
            "municipiul Bacău, Aleea Ghioceilor nr. 1, ap. 2, județul Bacău",
            "comuna Tomești, satul Chicerea nr. 17, județul Iași"],
        "ids": [("cnp", CNP_K), ("cnp", CNP_L), ("cnp", CNP_M), ("cnp", CNP_N),
                ("serie", "ZT"), ("numar", "0012345"), ("serie", "MZ"), ("numar", "220011"),
                ("serie", "ZC"), ("numar", "887766"), ("serie", "MX"), ("numar", "402030")],
        "keep": ["Popa Mihaela", "str. Sărărie nr. 145", "150303", "30.000 euro"],
    },
    "contract_imprumut": {
        "title": "CONTRACT DE ÎMPRUMUT",
        "header": "Contract de împrumut, pagina 1",
        "paragraphs": [
            f"1. Împrumutătorul: HASSAN Karim, cetățean sirian, cu domiciliul în România, municipiul Constanța, bd. Tomis nr. 290, bl. T5, ap. 31, județul Constanța, CNP {CNP_O},",
            "2. Împrumutatul: Gavrilă Sergiu, domiciliat în orașul Năvodari, str. Midiei nr. 9, județul Constanța, identificat cu C.I. seria KT nr. 556071,",
            "Declarațiile împrumutătorului au fost traduse din limba arabă de interpretul autorizat Sârbu Teodora.",
            "Împrumutătorul Hassan Karim împrumută domnului Gavrilă Sergiu suma de 25.000 lei, prin virament din contul deschis la Banca Transilvania S.A.",
            "Suma va fi restituită până la data de 31.12.2027. În caz de neplată, prezentul contract constituie titlu executoriu.",
            "Redactat la Biroul Notarial Nedelcu Victor din municipiul Constanța.",
        ],
        "table": None,
        "names": ["HASSAN Karim", "Gavrilă Sergiu", "Sârbu Teodora"],
        "addresses": [
            "România, municipiul Constanța, bd. Tomis nr. 290, bl. T5, ap. 31, județul Constanța",
            "orașul Năvodari, str. Midiei nr. 9, județul Constanța"],
        "ids": [("cnp", CNP_O), ("serie", "KT"), ("numar", "556071")],
        "keep": ["Nedelcu Victor", "Banca Transilvania S.A.", "25.000 lei", "31.12.2027"],
    },

}


def items_for(deed: dict) -> list[dict]:
    """What a perfect detection would return."""
    return ([{"type": "nume", "text": n} for n in deed["names"]]
            + [{"type": "adresa", "text": a} for a in deed["addresses"]]
            + [{"type": t, "text": v} for t, v in deed["ids"]])


def hidden_strings(deed: dict) -> list[str]:
    """Everything that must be gone, without the two-letter series."""
    return deed["names"] + deed["addresses"] + [v for t, v in deed["ids"] if t != "serie"]
