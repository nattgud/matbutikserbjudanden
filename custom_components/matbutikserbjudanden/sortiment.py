"""Butikernas ordinarie sortiment: varugrupper, hämtning av kategorier och prisjämförelse.

Butikernas sökfunktioner används aldrig. I stället hämtas hela kategorier, högst en gång i
veckan, och all sökning görs i det som redan är hämtat. Funktionerna som hämtar blockerar och
ska köras i en egen tråd. Coops sidor läses i coop.py, men tolkas här.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
import re
from statistics import median
from typing import NamedTuple
from urllib.parse import quote

import requests

from . import butiker, matchning
from .butiker import ENHETER, hamta, kr, rad, tal

COOP_BUTIK = "Coop (hemleverans)"
MAX_VAROR = 1000


class Grupp(NamedTuple):
    # Ord på inköpslistan som hör hit. Passar även sist i sammansättningar.
    ord: str
    ica: tuple[str, ...] = ()       # sökvägar i butikens kategoriträd
    citygross: tuple[int, ...] = ()  # kategorinummer
    coop: tuple[str, ...] = ()      # adressen efter /handla/varor/
    # Högst vikt vinner: "kvarg hallon" är kvarg, inte frukt.
    vikt: int = 2


GRUPPER: dict[str, Grupp] = {
    # Mejeri
    "mjölk": Grupp("mjölk", ("Mejeri-Ost/Mjölk",), (1584,), ("mejeri-agg/mjolk",)),
    "växtdryck": Grupp("havredryck sojadryck mandeldryck växtdryck havremjölk sojamjölk mandelmjölk",
                       ("Mejeri-Ost/Mjölk",), (1583,), ("mejeri-agg/mjolk",)),
    "fil": Grupp("fil filmjölk", ("Mejeri-Ost/Filmjölk",), (1580,), ("mejeri-agg/yoghurt-fil",)),
    "yoghurt": Grupp("yoghurt yogurt", ("Mejeri-Ost/Yoghurt",), (1582,), ("mejeri-agg/yoghurt-fil",)),
    "kvarg": Grupp("kvarg cottage keso", ("Mejeri-Ost/Kvarg", "Mejeri-Ost/Cottage-cheese"), (1589,),
                   ("mejeri-agg/kvarg-cottage-cheese",)),
    "grädde": Grupp("grädde vispgrädde matlagningsgrädde", ("Mejeri-Ost/Grädde",), (1581,),
                    ("mejeri-agg/gradde",)),
    "gräddfil": Grupp("gräddfil fraiche", ("Mejeri-Ost/Gräddfil", "Mejeri-Ost/Crème-fraiche"), (1581,),
                      ("mejeri-agg/matlagningsmejerier",)),
    "smör": Grupp("smör margarin bregott", ("Mejeri-Ost/Smör-Margarin",), (1587,),
                  ("mejeri-agg/smor-margarin",)),
    "ägg": Grupp("ägg", ("Mejeri-Ost/Ägg-Jäst",), (1576,), ("mejeri-agg/agg-jast",)),
    "jäst": Grupp("jäst", ("Mejeri-Ost/Ägg-Jäst",), (1601,), ("mejeri-agg/agg-jast",)),
    "ost": Grupp("ost", ("Mejeri-Ost/Ost",), (1578, 1579, 1585, 1577),
                 ("ost/palaggsost", "ost/dessertost", "ost/matlagningsost")),
    "matlagningsost": Grupp("fetaost feta halloumi mozzarella parmesan ricotta mascarpone",
                            ("Mejeri-Ost/Ost",), (1577,), ("ost/matlagningsost",)),
    "juice": Grupp("juice smoothie fruktdryck", ("Dryck/Juice-Fruktdryck",), (4332,),
                   ("mejeri-agg/juice-fruktdryck", "dryck/juice-fruktdryck")),

    # Frukt och grönt
    "frukt": Grupp("", ("Frukt-Grönt/Frukt",), (1454,), ("frukt-gronsaker/frukt-bar",), 1),
    "bär": Grupp("", ("Frukt-Grönt/Färska-bär",), (1454,), ("frukt-gronsaker/frukt-bar",), 1),
    "grönsaker": Grupp("chili ingefära fänkål sparris böngroddar",
                       ("Frukt-Grönt/Grönsaker",), (1453,), ("frukt-gronsaker/gronsaker",), 1),
    "lök": Grupp("lök vitlök purjolök salladslök schalottenlök", ("Frukt-Grönt/Lök",), (1453,), ("frukt-gronsaker/gronsaker",), 1),
    "kål": Grupp("kål broccoli", ("Frukt-Grönt/Kål",), (1453,), ("frukt-gronsaker/gronsaker",), 1),
    "rotfrukter": Grupp("morot palsternacka rödbeta rotselleri kålrot jordärtskocka rotfrukt",
                        ("Frukt-Grönt/Rotfrukter",), (1452,), ("frukt-gronsaker/gronsaker",), 1),
    "potatis": Grupp("potatis", ("Frukt-Grönt/Potatis",), (1452,), ("frukt-gronsaker/gronsaker",), 1),
    "sallad": Grupp("sallad ruccola babyspenat", ("Frukt-Grönt/Grönsaker",), (1451,),
                    ("frukt-gronsaker/gronsaker",), 1),
    "svamp": Grupp("svamp champinjon", ("Frukt-Grönt/Svamp",), (1450,), ("frukt-gronsaker/gronsaker",), 1),
    "färska kryddor": Grupp("basilika persilja dill koriander gräslök timjan rosmarin mynta",
                            ("Frukt-Grönt/Färska-kryddor",), (1449,), ("frukt-gronsaker/gronsaker",), 1),

    # Kött, fågel, chark och fisk
    "färs": Grupp("färs köttfärs", ("Kött-Chark-Fågel/Köttfärs",), (1497,),
                  ("kott-fagel-chark/notkott", "kott-fagel-chark/flask")),
    "nötkött": Grupp("", ("Kött-Chark-Fågel/Kött",), (1494,), ("kott-fagel-chark/notkott",)),
    "fläskkött": Grupp("", ("Kött-Chark-Fågel/Kött",), (1498,), ("kott-fagel-chark/flask",)),
    "lammkött": Grupp("", ("Kött-Chark-Fågel/Kött",), (6009,), ("kott-fagel-chark/lamm",)),
    "kyckling": Grupp("kyckling kycklingfilé kycklinglår", ("Kött-Chark-Fågel/Kyckling-Fågel", "Fryst/Fryst-fågel"),
                      (1495, 1840), ("kott-fagel-chark/kyckling-fagel", "frys/fagel")),
    "korv": Grupp("korv falukorv ölkorv", ("Kött-Chark-Fågel/Korv",), (1635,), ("kott-fagel-chark/korv",)),
    "bacon": Grupp("bacon", ("Kött-Chark-Fågel/Matchark",), (7436,), ("kott-fagel-chark/chark",)),
    "köttbullar": Grupp("köttbulle", ("Kött-Chark-Fågel/Matchark", "Fryst/Fryst-kött-burgare"), (3926, 1840),
                        ("kott-fagel-chark/chark", "frys/kott-vilt")),
    "pålägg": Grupp("pålägg skinka salami leverpastej", ("Kött-Chark-Fågel/Pålägg",), (1636,),
                    ("kott-fagel-chark/palagg-deli",)),
    "hamburgare": Grupp("hamburgare", ("Kött-Chark-Fågel/Köttfärs", "Fryst/Fryst-kött-burgare"), (1497, 1840),
                        ("kott-fagel-chark/notkott", "frys/kott-vilt")),
    "fisk": Grupp("fisk fiskpinnar", ("Fisk-Skaldjur/Fisk", "Fryst/Fryst-fisk-Skaldjur"), (1658, 1841),
                  ("fisk-skaldjur/fisk", "frys/fisk-skaldjur")),
    "sill": Grupp("sill ansjovis", ("Fisk-Skaldjur/Sill-Ansjovis",), (1660,), ("fisk-skaldjur/fisk",)),
    "kaviar": Grupp("kaviar löjrom rom stenbitsrom", ("Fisk-Skaldjur/Kaviar-Rom",), (1659,), ("fisk-skaldjur/kaviar-rom",)),
    "skaldjur": Grupp("räka", ("Fisk-Skaldjur/Skaldjur", "Fryst/Fryst-fisk-Skaldjur"), (1661, 1665, 1666),
                      ("fisk-skaldjur/skaldjur", "frys/fisk-skaldjur")),
    "vegetariskt": Grupp("tofu quorn vegofärs falafel", ("Vegetariskt/Färsk-vegetarisk-färdigmat",
                         "Fryst/Fryst-vegetarisk-färdigmat"), (3474, 3477, 11922),
                         ("vegetariskt/farskt", "vegetariskt/fryst")),

    # Bröd
    "bröd": Grupp("bröd limpa", ("Bröd-Kakor/Matbröd",), (1557,), ("brod-bageri/matbrod",)),
    "knäckebröd": Grupp("knäckebröd skorpa", ("Bröd-Kakor/Knäckebröd-Skorpor",), (1554,),
                        ("brod-bageri/knackebrod",)),
    "korvbröd": Grupp("korvbröd hamburgerbröd pitabröd tortillabröd",
                      ("Bröd-Kakor/Korvbröd-Hamburgerbröd-Maträttsbröd",), (1573,),
                      ("brod-bageri/korvbrod-hamburgerbrod-ovrigt",)),
    "fikabröd": Grupp("bulle kanelbulle muffin wienerbröd sockerkaka", ("Bröd-Kakor/Kaffebröd",), (1556,),
                      ("brod-bageri/fikabrod",)),
    "kex": Grupp("kex kaka", ("Bröd-Kakor/Kex-kakor",), (1553, 1556),
                 ("brod-bageri/ostkex-majskakor-tilltugg", "brod-bageri/fikabrod")),

    # Skafferi
    "kaffe": Grupp("kaffe", ("Skafferi/Kaffe-te-choklad",), (4090,), ("dryck/kaffe",)),
    "te": Grupp("te", ("Skafferi/Kaffe-te-choklad",), (4090,), ("dryck/te",)),
    "chokladdryck": Grupp("oboy chokladdryck", ("Skafferi/Kaffe-te-choklad",), (4090,), ("dryck/chokladdryck",)),
    "pasta": Grupp("pasta spaghetti makaroner nudel lasagneplattor", ("Skafferi/Pasta-ris-mos",), (1690,),
                   ("skafferi/pasta-pastasas",)),
    "pastasås": Grupp("pastasås pesto", ("Skafferi/Pasta-ris-mos",), (1690,), ("skafferi/pasta-pastasas",)),
    "ris": Grupp("ris couscous bulgur quinoa matvete potatismos", ("Skafferi/Pasta-ris-mos",), (1690,),
                 ("skafferi/ris-mos-gryner",)),
    "flingor": Grupp("flingor müsli granola havregryn mannagryn", ("Skafferi/Flingor-müsli-gryner",), (1723,),
                     ("skafferi/flingor-musli", "skafferi/ris-mos-gryner")),
    "bakning": Grupp("mjöl socker bakpulver vaniljsocker florsocker sirap kakao ströbröd bikarbonat",
                     ("Skafferi/Mjöl-Bakning",), (1747, 1686), ("skafferi/bakning",)),
    "sylt": Grupp("sylt marmelad honung mos jordnötssmör nutella", ("Skafferi/Sylt-mos-marmelad",), (1679,),
                  ("skafferi/sylt-marmelad-ovrigt",)),
    "tomatkonserv": Grupp("tomatpuré", ("Skafferi/Grönsakskonserver",), (1722,), ("skafferi/gronsakskonserver",)),
    "konserver": Grupp("oliver majskorn ättiksgurka saltgurka kapris", ("Skafferi/Grönsakskonserver",), (1722,),
                       ("skafferi/gronsakskonserver",)),
    "tonfisk": Grupp("tonfisk makrill", ("Skafferi/Fisk-köttkonserver",), (1722,),
                     ("skafferi/kott-fiskkonserver",)),
    "bönor": Grupp("böna lins kikärta", ("Skafferi/Bönor-linser-fröer",), (1740,), ("skafferi/bonor-linser",)),
    "kryddor": Grupp("krydda salt peppar olja rapsolja olivolja vinäger ättika", ("Skafferi/Kryddor-smaksättare",),
                     (1706,), ("kryddor-smaksattare/kryddor", "kryddor-smaksattare/olja-vinager")),
    "fond": Grupp("buljong fond", ("Skafferi/Kryddor-smaksättare",), (1706,),
                  ("kryddor-smaksattare/buljong-fond",)),
    "sås": Grupp("sås ketchup senap majonnäs dressing bearnaise", ("Skafferi/Kryddor-smaksättare",
                 "Färdigmat-Såser/Kylda-såser"), (1706, 1669), ("kryddor-smaksattare/saser-dressing",)),
    "världens mat": Grupp("kokosmjölk soja sojasås taco tacokrydda tacosås tacoskal salsa currypasta",
                          ("Skafferi/Smaker-från-världen",), (1754, 1672),
                          ("skafferi/asiatiska-livsmedel", "skafferi/tex-mex")),

    # Fryst och färdigmat
    "frysta grönsaker": Grupp("wokgrönsaker", ("Fryst/Frysta-grönsaker",), (1827,), ("frys/gronsaker",)),
    "frysta bär": Grupp("", ("Fryst/Fryst-frukt-bär",), (1839,), ("frys/bar-frukt",)),
    "pommes": Grupp("pommes potatisbullar klyftpotatis", ("Fryst/Fryst-potatis",), (1828,), ("frys/gronsaker",)),
    "glass": Grupp("glass", ("Fryst/Glass",), (1820,), ("frys/glass",)),
    "pizza": Grupp("pizza pizzadeg pajdeg smördeg", ("Färdigmat-Såser/Pizza-Paj-Deg", "Fryst/Fryst-färdigmat"),
                   (1829, 17860), ("frys/fardigt-att-varma",)),
    "soppa": Grupp("soppa", ("Färdigmat-Såser/Soppa",), (6014,), ("fardigmat-mellanmal/fardigmat",)),
    "pannkakor": Grupp("pannkaka", ("Färdigmat-Såser/Pannkakor-Våfflor-Gröt",), (3928,),
                       ("fardigmat-mellanmal/fardigmat",)),

    # Dryck
    "läsk": Grupp("läsk", ("Dryck/Läsk",), (1794,), ("dryck/lask",)),
    "vatten": Grupp("vatten", ("Dryck/Vatten",), (1791,), ("dryck/vatten",)),
    "saft": Grupp("saft", ("Dryck/Saft-Lightdryck",), (1793,), ("dryck/saft-stilldrink-maltidsdryck",)),
    "energidryck": Grupp("energidryck", ("Träning-Hälsa/Energidryck-Funktionsdryck",), (1792,),
                         ("dryck/energidryck-vitaminer",)),
    "öl": Grupp("öl cider", ("Dryck/Öl-cider-must",), (1790, 1798), ("dryck/ol-cider-vin",)),

    # Snacks och sött
    "chips": Grupp("chips popcorn ostbågar", ("Glass-Godis-Snacks/Chips-snacks",), (1789, 1785, 1783),
                   ("godis-glass-snacks/chips", "godis-glass-snacks/snacks")),
    "dipp": Grupp("dippmix", ("Glass-Godis-Snacks/Chips-snacks",), (1788,), ("godis-glass-snacks/snacks",)),
    "nötter": Grupp("nöt mandel cashew russin", ("Glass-Godis-Snacks/Naturgodis-Nötter-Bars",), (1704, 1784),
                    ("skafferi/notter-torkad-frukt",)),
    "choklad": Grupp("choklad", ("Glass-Godis-Snacks/Choklad",), (1772,), ("godis-glass-snacks/choklad",)),
    "godis": Grupp("godis", ("Glass-Godis-Snacks/Godis",), (1771,), ("godis-glass-snacks/godis",)),
    "tuggummi": Grupp("tuggummi halstablett", ("Glass-Godis-Snacks/Tuggummi", "Glass-Godis-Snacks/Halstabletter"),
                      (1770,), ("godis-glass-snacks/halstabletter-tuggummi",)),

    # Hushåll, hygien, barn och djur
    "papper": Grupp("toapapper toalettpapper hushållspapper", ("Städ-Tvätt-Papper/Toalett-Hushållspapper",),
                    (23489,), ("hushall/toalett-hushallspapper",)),
    "tvätt": Grupp("tvättmedel sköljmedel", ("Städ-Tvätt-Papper/Tvätt",), (23482,), ("hushall/stad-tvatt",)),
    "disk": Grupp("diskmedel maskindiskmedel disktablett diskborste disktrasa", ("Städ-Tvätt-Papper/Disk",),
                  (23454,), ("hushall/disk",)),
    "städ": Grupp("allrengöring såpa soppåse avfallspåse rengöring", ("Städ-Tvätt-Papper/Städ",), (23497, 23504),
                  ("hushall/stad-tvatt",)),
    "förpackning": Grupp("bakplåtspapper plastfolie aluminiumfolie fryspåse smörgåspapper", ("Kök/Matförvaring",),
                         (23504,), ("hushall/koksartiklar",)),
    "hårvård": Grupp("schampo balsam", ("Skönhet/Hår-Styling",), (1920,), ("skonhet-hygien/harvard",)),
    "tvål": Grupp("tvål duschtvål duschkräm deodorant deo",
                  ("Skönhet/Tvål-Dusch-Deodorant",), (1924, 1923, 1915), ("skonhet-hygien/dusch-kroppshygien",)),
    "munvård": Grupp("tandkräm tandborste tandtråd munskölj", ("Skönhet/Munvård",), (1918,),
                     ("skonhet-hygien/munvard",)),
    "blöjor": Grupp("blöja våtservett tvättservett", ("Barn/Blöjor-Tvättservetter",), (1520, 1517), ("barn/blojor",)),
    "barnmat": Grupp("barnmat", ("Barn/Barnmat",), (1522,), ("barn/barnmat-dryck",)),
    "välling": Grupp("välling gröt", ("Barn/Barngröt-Välling",), (1516, 1519),
                     ("barn/valling-grot-mjolkersattning",)),
    "hund": Grupp("hundmat hundfoder", ("Djur/Hund",), (1855,), ("djurmat-tillbehor/hundmat",)),
    "katt": Grupp("kattmat kattsand kattfoder", ("Djur/Katt",), (1854,), ("djurmat-tillbehor/kattmat",)),
}

# Varutyper (varutyper.py) som ligger i en grupp med annat namn. Specifika typer går före.
_TYP_TILL_GRUPP = {
    "köttfärs": "färs", "kalkon": "kyckling", "räkor": "skaldjur", "kakor": "kex", "tårta": "fikabröd",
    "ketchup": "sås", "crème fraiche": "gräddfil", "olja": "kryddor", "mjöl": "bakning",
    "socker": "bakning", "cider": "öl", "fruktdryck": "juice", "kokosmjölk": "världens mat",
    "margarin": "smör", "toapapper": "papper", "hushållspapper": "papper", "tvättmedel": "tvätt", "sköljmedel": "tvätt",
    "diskmedel": "disk", "schampo": "hårvård", "tandkräm": "munvård", "deodorant": "tvål", "kött": "nötkött",
    "sötpotatis": "potatis",
}


def _bygg_ordlista() -> dict[str, str]:
    ut = {}
    for namn, grupp in GRUPPER.items():
        for o in grupp.ord.split():
            ut.setdefault(matchning.stam(o.translate(matchning._ACCENTER)), namn)
    return ut


_ORDLISTA = _bygg_ordlista()


def _ordets_grupp(ord_: str) -> str | None:
    """Längsta kända slutledet avgör: "hamburgerbröd" är inte vanligt bröd."""
    st = matchning.stam(ord_)
    if st in _ORDLISTA:
        return _ORDLISTA[st]
    for i in range(1, len(st) - 2):
        if st[i:] in _ORDLISTA and matchning._slutar_pa(st, st[i:]):
            return _ORDLISTA[st[i:]]
    return None


def _typernas_grupper(typer) -> set[str]:
    direkt = {g for t in typer if (g := _TYP_TILL_GRUPP.get(t, t)) in GRUPPER}
    # Överordnade typer följer med, men den mest specifika räcker: lök, inte lök + grönsaker.
    over = {_TYP_TILL_GRUPP.get(o, o) for t in typer if (o := matchning.VARUTYPER[t].del_av)}
    return direkt - over or direkt


def grupper_for(rad_: str) -> list[str]:
    """Varugrupperna som en rad på inköpslistan hör till. Tom om varan är okänd."""
    for text in matchning._varianter(rad_):
        fryst = re.search(r"\bfrys(?:t|ta|en)\b", text.casefold())
        if g := _typernas_grupper(matchning._uttryckens_typer(text)):
            return sorted(g)
        ord_ = [o.translate(matchning._ACCENTER) for o in matchning.sokord(text)]
        traffar = {g for o in ord_ if (g := _ordets_grupp(o))}
        typer = frozenset().union(*(matchning._ordets_typer(o) for o in ord_))
        traffar = traffar | {g for o in ord_ if not _ordets_grupp(o)
                             for g in _typernas_grupper(matchning._med_overordnade(matchning._ordets_typer(o)))}
        if fryst and traffar:
            if typer and any(t in matchning._med_overordnade(typer) for t in ("bär", "frukt")):
                return ["frysta bär"]
            if all(GRUPPER[g].vikt == 1 for g in traffar):
                return ["frysta grönsaker"]
        if traffar:
            tyngst = max(GRUPPER[g].vikt for g in traffar)
            return sorted(g for g in traffar if GRUPPER[g].vikt == tyngst)
    return []


# ---------- Tolkning ----------

def _sondag(idag: date) -> str:
    return (idag + timedelta(days=6 - idag.weekday())).isoformat()


_ICA_ENHET = {"PER_LITRE": "l", "PER_LITER": "l", "PER_1KG": "kg", "PER_KG": "kg", "PER_EACH": "st",
              "PER_1EACH": "st", "PER_ITEM": "st", "PER_PIECE": "st"}


def _ica_jfr(enhetspris):
    if not enhetspris:
        return None, None
    namn = re.sub(r"_WITHOUT_.*$", "", enhetspris.get("unitName") or "")
    enhet = _ICA_ENHET.get(namn)
    return (tal(enhetspris["price"]["amount"].replace(",", ".")), enhet) if enhet else (None, None)


def tolka_ica(data: dict, idag: date) -> list[dict]:
    """Ordinarie pris för varje vara, plus en egen post för erbjudandet om det finns ett."""
    ut, sedda = [], set()
    for grupp in data["productGroups"]:
        for v in grupp.get("decoratedProducts") or []:
            if v["productId"] in sedda or not v.get("price") or v.get("available") is False:
                continue
            sedda.add(v["productId"])
            pris = float(v["price"]["amount"])
            jfr, enhet = _ica_jfr(v.get("unitPrice"))
            storlek = v.get("packSizeDescription") or ""
            if " - " in storlek:
                storlek = ""  # vägs i butiken ("144g - 1000000g"), ungefärlig vikt står i namnet
            grund = dict(namn=v["name"], marke=v.get("brand"), storlek=storlek,
                         kategori=(v.get("categoryPath") or [None])[-1])
            ut.append(rad(**grund, pris=pris, erbjudande=f"{kr(pris)} kr", jfr=jfr, jfr_enhet=enhet))
            for p in v.get("promotions") or []:
                text, _, villkor = (p.get("description") or "").partition(" -- ")
                m = re.match(r"(?:(\d+) för )?(\d+(?:[.,:]\d+)?) ?kr", text)
                if not m:
                    continue  # procentrabatter och liknande går inte att räkna på säkert
                antal, kpris = int(m[1] or 1), tal(m[2])
                if v.get("promoUnitPrice") and antal == 1:
                    kjfr, kenhet = _ica_jfr(v["promoUnitPrice"])
                else:
                    kjfr, kenhet = (round(jfr * kpris / antal / pris, 2) if jfr and pris else None), enhet
                if "/kg" in text:
                    kjfr, kenhet = kpris, "kg"
                ut.append(rad(**grund, pris=kpris, antal=antal, erbjudande=text, ordinarie=pris, jfr=kjfr,
                              jfr_enhet=kenhet, villkor=villkor, till=_sondag(idag)))
    return ut


def tolka_citygross(varor: list[dict], idag: date) -> list[dict]:
    ut = []
    for v in varor:
        o = v["productStoreDetails"]["prices"].get("ordinaryPrice") or {}
        if o.get("price"):
            per = "kr/kg" if o.get("unit") == "KGM" else "kr"
            ut.append(rad(
                namn=v["name"], marke=v.get("brand"), storlek=v.get("descriptiveSize"),
                kategori=v.get("category") or v.get("superCategory"), pris=o["price"],
                erbjudande=f"{kr(o['price'])} {per}", jfr=o.get("comparativePrice") or None,
                jfr_enhet=ENHETER.get((o.get("comparativePriceUnit") or "").lower())))
        for e in butiker.tolka_citygross([v]):
            ut.append(e | {"till": e["till"] or _sondag(idag)})
    return ut


_COOP_PRIS = re.compile(
    r"(jämförpris|ordinarie pris)?\s*(?:cirka )?(?:(\d+) för )?(\d[\d \u00a0]*(?:,\d+)?) kron(?:or|a)"
    r"(?: och (\d+) öre)?(?: per (kilo|liter|styck))?", re.I)
_PER = {"kilo": "kg", "liter": "l", "styck": "st"}


def tolka_coop(kort: list[dict], idag: date) -> list[dict]:
    """Korten har en uppläst beskrivning: "Mjölk, Arla, 1 l, 2 för 30 kronor, Jämförpris 15 kronor per liter"."""
    ut, sedda = [], set()
    for k in kort:
        text = re.split(r", Märkt med", k["etikett"][len(k["namn"]):])[0]
        if (k["namn"], k["marke"], k["storlek"], text) in sedda:
            continue
        sedda.add((k["namn"], k["marke"], k["storlek"], text))
        pris = antal = jfr = enhet = ordinarie = None
        kilo = False
        # Prisernas ordning varierar, så varje belopp känns igen på orden runt om.
        for sort, st, kronor, ore, per in _COOP_PRIS.findall(text):
            belopp, sort = tal(kronor) + int(ore or 0) / 100, sort.lower()
            if sort == "ordinarie pris":
                ordinarie = belopp
            elif sort == "jämförpris" or per.lower() in ("kilo", "liter"):
                if jfr is None or sort:
                    jfr, enhet = belopp, _PER.get(per.lower())
            elif pris is None:
                pris, antal = belopp, int(st or 1)
        if pris is None:  # säljs bara i lösvikt
            if enhet != "kg":
                continue
            pris, antal, kilo = jfr, 1, True
        grund = dict(namn=k["namn"], marke=k["marke"].rstrip("."), storlek=k["storlek"].rstrip("."))
        per = " kr/kg" if kilo else " kr"
        visa = (f"{antal} för " if antal > 1 else "") + kr(pris) + per
        medlem = "medlemspris" in text.lower()
        if not (antal > 1 or ordinarie or medlem):
            ut.append(rad(**grund, pris=pris, erbjudande=visa, jfr=jfr, jfr_enhet=enhet))
            continue
        ut.append(rad(**grund, pris=pris, antal=antal, erbjudande=visa, ordinarie=ordinarie, jfr=jfr,
                      jfr_enhet=enhet, medlem=medlem, till=_sondag(idag)))
        if ordinarie:
            ojfr = round(jfr * ordinarie * antal / pris, 2) if jfr and pris else None
            ut.append(rad(**grund, pris=ordinarie, erbjudande=f"{kr(ordinarie)}{per}", jfr=ojfr, jfr_enhet=enhet))
    return ut


# ---------- Hämtning (ett anrop per kategori) ----------

def ny_session(kedja: str) -> requests.Session:
    s = requests.Session()
    s.paus = butiker.PAUSER.get(kedja, butiker.PAUS)
    s.headers.update({"User-Agent": butiker.UA, "Accept-Language": "sv-SE,sv;q=0.9",
                      "Accept": "application/json, text/html;q=0.9"})
    return s


def ica_nummer(id_: str) -> str:
    return id_.rsplit("-", 1)[1]


def hamta_ica_trad(s, nummer: str) -> dict[str, str]:
    """Kategorierna har egna id i varje butik. Ger {sökväg: id}."""
    kategorier = butiker.las_js(
        hamta(s, f"https://handlaprivatkund.ica.se/stores/{quote(nummer)}/categories").text,
        "__INITIAL_STATE__=")["data"]["categories"]["categories"]
    return {k["fullURLPath"]: k["id"] for k in kategorier.values()}


def hamta_ica(s, nummer: str, kategori: str, idag: date) -> list[dict]:
    return tolka_ica(hamta(
        s, f"https://handlaprivatkund.ica.se/stores/{quote(nummer)}/api/webproductpagews/v6/product-pages",
        categoryId=kategori, includeAdditionalPageInfo="true", maxPageSize=MAX_VAROR,
        maxProductsToDecorate=MAX_VAROR, tag="web").json(), idag)


def hamta_citygross(s, butik: str, kategori: int, idag: date) -> list[dict]:
    return tolka_citygross(hamta(
        s, f"https://www.citygross.se/api/v1/Loop54/category/{int(kategori)}/products",
        skip=0, store=butik, take=MAX_VAROR).json()["items"], idag)


def utan_luckor(vara: dict) -> dict:
    """Återställer fälten som är tomma i den sparade filen."""
    ut = {f: None for f in butiker.FALT} | {"medlem": False, "villkor": "", "erbjudande": ""} | vara
    if ut["jfr"] and not ut["jfr_enhet"]:
        ut["jfr_enhet"] = "st"  # City Gross skriver ingen enhet för till exempel disktabletter
    return ut


# ---------- Jämförelse ----------

def jamfor(rader: list[str], poster, erbjudanden: list[list[dict]], fulla: list[str],
           matcha=None) -> dict:
    """Jämför alla rader. poster(grupper) ger varorna, erbjudanden är radernas säkra träffar.

    Passar ingen vara hela raden prövas en enklare rad. Då finns den i "forenklad", och
    matcha(text) ger erbjudandena för den i "enklare".
    """
    ut = []
    for rad_, traffar in zip(rader, erbjudanden, strict=True):
        grupper = grupper_for(rad_)
        r = jamfor_rad(rad_, poster(grupper), traffar)
        if matcha and not r["antal"] and (enkel := matchning.forenkla(rad_)):
            grupper = grupper or grupper_for(enkel)
            m = matcha(enkel)
            enklare = jamfor_rad(enkel, poster(grupper), m["traffar"])
            if enklare["antal"]:
                r = enklare | {"rad": rad_, "forenklad": enkel, "enklare": m}
        ut.append(r | {"grupper": grupper})
    return {"rader": ut, "lista": summera(ut, fulla)}


_IDENTITET = ("butik", "namn", "marke", "storlek")


def identitet(e: dict) -> dict:
    """Det som pekar ut en vara, oberoende av vad den kostar just nu."""
    return {f: e.get(f) or "" for f in _IDENTITET}


def hitta_vald(vald: dict, varor: list[dict]) -> dict | None:
    """Den valda varan med dagens lägsta pris, eller None om den inte finns längre."""
    samma = [e for e in varor if identitet(e) == vald]
    return min(samma, key=lambda e: (e["jfr"] is None, e["jfr"] or 0, e["till"] is None), default=None)


def varor_for(rad_: str, poster: list[dict], erbjudanden: list[dict]) -> list[dict]:
    """Alla varor som passar raden, en gång var, billigast först."""
    ut: dict[tuple, dict] = {}
    for e in matchning.matcha([rad_], poster)[0]["traffar"] + erbjudanden:
        nyckel = tuple(identitet(e).values())
        if nyckel not in ut or (e["jfr"] or 1e9) < (ut[nyckel]["jfr"] or 1e9):
            ut[nyckel] = e
    return sorted(ut.values(), key=lambda e: (e["jfr"] is None, e["jfr_enhet"] or "", e["jfr"] or 0))


def jamfor_rad(rad_: str, poster: list[dict], erbjudanden: list[dict]) -> dict:
    """Billigaste varan i varje butik, efter jämförpris i den enhet som flest butiker använder."""
    egna = matchning.matcha([rad_], poster, alias=False)[0]["traffar"]
    har = {e["butik"] for e in egna}
    # Andra namn på varan räknas bara i butiker som inte har den med radens eget namn:
    # "nötfärs" ska inte bli blandfärs för att den är billigare.
    andra = [e for e in matchning.matcha([rad_], poster)[0]["traffar"] if e["butik"] not in har]
    kandidater = egna + andra + erbjudanden
    bast: dict[tuple[str, str], dict] = {}
    for e in kandidater:
        if e["jfr"] and e["jfr_enhet"]:
            nyckel = (e["jfr_enhet"], e["butik"])
            if nyckel not in bast or e["jfr"] < bast[nyckel]["jfr"]:
                bast[nyckel] = e
    antal = len({tuple(identitet(e).values()) for e in kandidater})
    if not bast:
        return {"rad": rad_, "enhet": None, "butiker": [], "antal": antal}
    # Lika många butiker: den enhet som flest varor har.
    varor = Counter(e["jfr_enhet"] for e in kandidater if e["jfr"])
    butiksantal = Counter(enhet for enhet, _ in bast)
    enhet = max(butiksantal, key=lambda u: (butiksantal[u], varor[u]))
    return {"rad": rad_, "enhet": enhet, "antal": antal,
            "butiker": sorted((e for (u, _), e in bast.items() if u == enhet), key=lambda e: e["jfr"])}


def summera(rader: list[dict], fulla: list[str]) -> dict:
    """Vad listan kostar i butikerna som har hela sitt sortiment hämtat.

    Förpackningarna är olika stora. Därför räknas varje rad om till samma mängd i alla butiker,
    och bara rader som finns i alla butikerna räknas in.
    """
    med = [{e["butik"]: e for e in r["butiker"]} for r in rader]
    antal = Counter(b for m in med for b in fulla if b in m)
    # En butik som saknar mycket skulle annars göra att nästan inga rader är gemensamma.
    fulla = [b for b in fulla if antal[b] and antal[b] >= 0.6 * max(antal.values())]
    gemensamma = [m for m in med if fulla and all(b in m for b in fulla)]
    summor, delat = Counter(), 0.0
    for m in gemensamma:
        mangd = median(m[b]["styckpris"] / m[b]["jfr"] for b in fulla)
        for b in fulla:
            summor[b] += m[b]["jfr"] * mangd
        delat += min(e["jfr"] for e in m.values()) * mangd
    butiker_ = [{"butik": b, "summa": round(summor[b], 2), "antal": antal[b],
                 "billigast": sum(1 for r in rader if r["butiker"] and r["butiker"][0]["butik"] == b)}
                for b in fulla]
    return {"rader": len(gemensamma), "av": len(rader), "delat": round(delat, 2),
            "butiker": sorted(butiker_, key=lambda b: b["summa"]) if gemensamma else []}
