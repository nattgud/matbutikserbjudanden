"""Sökning bland erbjudanden och matchning mot rader i inköpslistan."""

from __future__ import annotations

from datetime import date
from functools import lru_cache
import re

from .varutyper import ALIAS, VARUTYPER

# Hur säker en träff är. Lägre är bättre.
EXAKT = 0      # "kaffe" -> "Kaffe"
SAMMANSATT = 1  # "kaffe" -> "Bryggkaffe", eller rätt varutyp: "bröd" -> "Levain"
MOJLIG = 2     # "kyckling" -> "Kycklingfilé", men också "kaffe" -> "Kaffefilter"

_MANGD = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:-\s*\d+\s*)?(?:x|st|stycken|kg|kilo|g|gr|gram|hg|hekto|l|lit|liter|dl|cl|ml|"
    r"pack|p|paket|pkt|förp|förpackningar?|burk(?:ar)?|påsar?|påse|flask(?:a|or)|rullar?|%)?(?![\w%])"
    r"|\bx\s*\d+\b")
_STOPPORD = {"och", "eller", "med", "utan", "till", "av", "på", "för", "en", "ett", "några", "lite",
             "ca", "gärna", "st", "kg", "g", "l", "dl", "paket", "burk", "burkar", "påse", "påsar",
             "flaska", "flaskor", "förp", "valfri", "valfritt", "extra",
             # Mängder och storlekar som i recept: "1 liten klase", "1 bit".
             "liten", "litet", "små", "stor", "stort", "stora", "mellanstor", "ungefär", "cirka", "styck",
             "klase", "klasar", "knippe", "knippen", "bunt", "ask", "askar", "bit", "bitar", "skiva", "skivor",
             "kruka", "krukor", "nät", "tub", "tuber", "näve", "nypa", "klyfta", "klyftor", "msk", "tsk", "krm",
             "förpackning", "förpackningar", "paketet"}
# Storleken inom parentes: "(ca 80–100 g)". Parenteser utan siffror får vara kvar.
_PARENTES = re.compile(r"\([^)]*\d[^)]*\)")
_FARGAD = re.compile(r"(?<!\w)(röd|gul|vit|grön|svart|blå)([^\W\d_]{3,})(?!\w)")
# Krav som aldrig får tas bort, för då kan fel vara föreslås till den som är allergisk.
_KRAV = re.compile(r"(?:laktos|gluten|mjölk|nöt|ägg|soja|socker|alkohol|vete)fri|vegan|vegetarisk|växtbas|halal|kosher")
# Egenskaper kan inte ensamma säga vilken vara det är.
_EGENSKAP = re.compile(r"(?:fri|fria|fritt|fryst|frysta|färsk|färska|färskt|eko|ekologisk[at]?|rökt|kokt|"
                       r"skivad|skivat|riven|rivet|mald|malen|hackad|hackade|naturell|röd|gul|vit|grön|svart|blå)$")

# Grundformer som ser böjda ut men inte är det. Gäller även sist i sammansättningar.
_OBOJLIGA = ("socker", "peppar", "vatten", "papper", "ingefär", "choklad", "file", "smör",
             "banan", "mangostan", "tulpan", "lakan", "timjan", "mejram", "marsipan", "parmesan", "ketchup")
# Oregelbundna böjningar, som slutled: "morötter" -> "morot".
_SPECIAL = {
    "rötterna": "rot", "rötter": "rot", "nötterna": "nöt", "nötter": "nöt",
    "mandlarna": "mandel", "mandlar": "mandel", "nudlarna": "nudel", "nudlar": "nudel",
    "dadlarna": "dadel", "dadlar": "dadel", "burgarna": "burgar", "muffins": "muffin", "bagels": "bagel",
    "burgers": "burg", "avokados": "avokad", "kiwis": "kiwi", "limes": "lim", "mangos": "mang", "bars": "bar",
    "eln": "el", "fritt": "fri", "fria": "fri", "vitt": "vit", "rött": "röd", "iskt": "isk", "färskt": "färsk",
    "rostat": "rostad",
}
_KORTA = {"ölen": "öl", "ölet": "öl", "teet": "te", "teer": "te"}
_ANDELSER = ("arna", "orna", "erna", "ena", "an", "ar", "or", "er", "en", "et", "na", "a", "e", "o")

# Ord som råkar sluta likadant men är en annan vara.
_UNDANTAG = {
    "ost": ("rost", "frost", "toast"),
    "öl": ("mjöl",),
    "ris": ("gris", "pris"),
    "lök": ("vitlök", "gräslök", "purjolök"),
    "mjölk": ("kokosmjölk",),
    "smör": ("nötssmör", "nötsmör", "mandelsmör"),
    "fil": ("gräddfil",),
    "nöt": ("kokosnöt", "muskotnöt"),
    "ägg": ("lägg",),
    "ärt": ("stjärt", "hjärt"),
    "past": ("tandpast",),
    "godis": ("kattgodis", "hundgodis"),
    "rostbiff": ("lammrostbiff",),
    "ryggbiff": ("älgryggbiff",),
    "läsk": ("fläsk",),
    "kak": ("pannkak", "majskak", "riskak", "kladdkak"),
    "col": ("ruccol", "rucol"),
}
# Det som följer är tillbehör eller förpackning: "Paj med ost", "Tonfisk i vatten".
_TILLBEHOR = re.compile(r"\b(?:med|i|utan|från|av)\b")
# Delar av beskrivningen som inte säger vad varan är: "Gäller ej Sanguinello".
_EJ_BESKRIVNING = re.compile(r"\b(?:gäller ej|ej|inte|passar|perfekt|servera|till|utan|max|spara)\b[^.•|]*")
_ACCENTER = str.maketrans("éèêëáàâíìóòôúùñç", "eeeeaaaiiooouunc")


@lru_cache(maxsize=16384)
def stam(ord_: str) -> str:
    """Grov ordstam så att 'tomat', 'tomater' och 'tomaterna' blir samma sak.

    Panelen har samma funktion i JavaScript och får reglerna härifrån, se STAMREGLER.
    """
    if ord_ in _KORTA:
        return _KORTA[ord_]
    for bojd, grund in _SPECIAL.items():
        if ord_.endswith(bojd):
            return ord_.removesuffix(bojd) + grund
    if ord_.endswith(_OBOJLIGA):
        return ord_
    for andelse in _ANDELSER:
        if ord_.endswith(andelse) and len(ord_) - len(andelse) >= 3:
            return ord_[: -len(andelse)]
    return ord_


STAMREGLER = {"korta": _KORTA, "special": _SPECIAL, "obojliga": _OBOJLIGA, "andelser": _ANDELSER}


def _ord(text: str | None) -> list[str]:
    return re.findall(r"[^\W\d_]+", (text or "").casefold().translate(_ACCENTER))


def sokord(rad: str) -> list[str]:
    """'2 l mjölk (laktosfri)' -> ['mjölk', 'laktosfri']."""
    alla = [o for o in _ord(_utan_mangd(rad)) if len(o) > 1]
    return [o for o in alla if o not in _STOPPORD] or alla


def _utan_mangd(rad: str) -> str:
    return _MANGD.sub(" ", _PARENTES.sub(" ", rad.casefold()))


def forenkla(rad: str) -> str | None:
    """Bara ordet som säger vad varan är: "färska kycklingklubbor grillade" -> "kycklingklubbor".

    Används när ingen vara passar hela raden. None om det inte går att förenkla,
    eller om raden har ett krav som laktosfri.
    """
    if _KRAV.search(rad.casefold()):
        return None
    ord_ = sokord(rad)
    kvar = [o for o in ord_ if _ordets_typer(o)]
    if not kvar:
        # Huvudordet står sist, före ett eventuellt tillägg: "mini krustader, 24 st".
        fore = sokord(re.split(r"[,(]", _PARENTES.sub(" ", rad))[0]) or ord_
        kvar = [o for o in fore if not _EGENSKAP.search(o)][-1:]
    return " ".join(kvar) if kvar and kvar != ord_ else None


# ---------- Varutyper ----------

def _slutar_pa(st: str, s: str) -> bool:
    """Om s är huvudordet i sammansättningen st."""
    return len(st) - len(s) >= 3 and st.endswith(s) and not st.endswith(_UNDANTAG.get(s, ()))


def _bygg_typregister():
    hela, slut, borjan, uttryck, kategorier, utlosare = {}, {}, {}, {}, {}, {}
    for namn, typ in VARUTYPER.items():
        for o in typ.ord.split():
            if o.endswith("*"):
                borjan.setdefault(o[:-1], set()).add(namn)
                continue
            s = stam(_ord(o)[0])
            hela.setdefault(s, set()).add(namn)
            if not o.startswith("=") and len(s) >= 3:
                slut.setdefault(s, set()).add(namn)
        for m in filter(None, typ.marken.split(",")):
            uttryck[m.translate(_ACCENTER)] = namn
        for k in typ.kategorier:
            kategorier[k.casefold()] = namn
        for o in (namn, *typ.alias.split()):
            if " " not in o:
                utlosare[stam(_ord(o)[0])] = namn
    monster = re.compile(r"(?<!\w)(?:" + "|".join(
        re.escape(m) for m in sorted(uttryck, key=len, reverse=True)) + r")(?!\w)")
    return hela, slut, borjan, uttryck, monster, kategorier, utlosare


@lru_cache(maxsize=8192)
def _ordets_typer(helt: str) -> frozenset[str]:
    st = stam(helt)
    ut = set(_HELA.get(st, ()))
    if not ut:
        # Längsta slutledet avgör: "salladslök" är salladslök, inte bara lök.
        for i in range(3, len(st) - 2):
            if st[i:] in _SLUT and _slutar_pa(st, st[i:]):
                ut |= _SLUT[st[i:]]
                break
    if not ut:
        for start, typer in _BORJAN.items():
            if helt.startswith(start):
                ut |= typer
    return frozenset(ut)


def _uttryckens_typer(text: str) -> set[str]:
    return {_UTTRYCK[m] for m in _MONSTER.findall(text.casefold().translate(_ACCENTER))}


def _med_overordnade(typer) -> frozenset[str]:
    ut = set()
    for t in typer:
        while t and t not in ut:
            ut.add(t)
            t = VARUTYPER[t].del_av
    return frozenset(ut)


def _varans_typer(erbjudande: dict, huvudord: list[str]) -> frozenset[str]:
    """Vad varan är, till skillnad från vad den smakar eller innehåller."""
    typer = _uttryckens_typer(f"{erbjudande['namn']} | {erbjudande['marke'] or ''}")
    for o in huvudord:
        typer |= _ordets_typer(o)
    tyngst = max((VARUTYPER[t].vikt for t in typer), default=0)
    typer = {t for t in typer if VARUTYPER[t].vikt == tyngst}
    if tyngst < 2 and (k := _KATEGORIER.get((erbjudande["kategori"] or "").casefold())):
        typer = {k}
    return _med_overordnade(typer)


def indexera(erbjudande: dict) -> dict:
    """Förbereder ett erbjudande för sökning och matchning."""
    par = lambda *falt: [(o, stam(o)) for f in falt for o in _ord(erbjudande[f])]
    huvuddel = _TILLBEHOR.split(erbjudande["namn"].casefold(), maxsplit=1)[0]
    huvudord = _ord(huvuddel) or _ord(erbjudande["namn"])
    typer = _varans_typer(erbjudande, huvudord)
    sokstam = {stam(o) for f in ("namn", "marke", "villkor") for o in _ord(erbjudande[f])}
    sokstam |= {s for s, typ in _UTLOSARE.items() if typ in typer}
    return {
        "erbjudande": erbjudande,
        "typer": typer,
        "huvudord": set(huvudord),
        "sok": " ".join(str(erbjudande[f] or "") for f in
                        ("namn", "marke", "storlek", "villkor")).casefold(),
        # Kategorier söks bara från ordets början: "Skafferi" innehåller "kaffe".
        "sok_kategori": "".join(f" {o}" for o in _ord(erbjudande["kategori"])),
        "sok_stam": " ".join(sorted(sokstam)) + " ",
        "namn": par("namn"),
        "ovrigt": par("marke", "storlek"),
        "kategori": par("kategori"),
        "beskrivning": [(o, stam(o)) for o in
                        _ord(_EJ_BESKRIVNING.sub(" ", (erbjudande["villkor"] or "").casefold()))],
    }


def _betyg(sokt: str, ord_: list[tuple[str, str]]) -> int | None:
    """Hur väl ett sökt ord passar det bästa av orden."""
    s = stam(sokt)
    bast = None
    for helt, st in ord_:
        if helt == sokt or st == s:
            return EXAKT
        if len(s) < 3:  # "te" och "öl" finns inuti för många andra ord
            continue
        if _slutar_pa(st, s):
            bast = SAMMANSATT
        elif bast is None and helt.startswith(s) and len(s) >= 4:
            bast = MOJLIG
    return bast


def _tolka_rad(rad: str) -> tuple[list[str], frozenset[str], dict[str, str]]:
    """Sökord, radens varutyper och vilka ord som är namnet på en hel varutyp."""
    sokt = [o.translate(_ACCENTER) for o in sokord(rad)]
    typer = _uttryckens_typer(rad)
    for o in sokt:
        typer |= _ordets_typer(o)
    hela_typer = {o: _UTLOSARE[stam(o)] for o in sokt if stam(o) in _UTLOSARE}
    return sokt, _med_overordnade(typer | set(hela_typer.values())), hela_typer


def _varianter(rad: str) -> list[str]:
    """Raden själv och samma rad med andra namn på varan: "rostat bröd" -> "toast"."""
    ord_ = [o for o in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", _utan_mangd(rad)) if o not in _STOPPORD]
    texter = [" ".join(ord_)]
    if 1 < len(ord_) <= 4:  # särskrivet: "parma skinka" -> "parmaskinka"
        texter += [" ".join([*ord_[:i], ord_[i] + ord_[i + 1], *ord_[i + 2:]]) for i in range(len(ord_) - 1)]
    # "rödlök" -> "röd lök", eftersom butiken kan skriva "Lök Röd". Men vitlök är inte vit lök.
    isar = _FARGAD.sub(lambda m: m[0] if stam(m[0]) in _HELA or stam(m[2]) not in _HELA
                       else f"{m[1]} {m[2]}", texter[0])
    ut = [rad, *texter[1:], *([isar] if isar != texter[0] else [])]
    for text in texter:
        for grupp in ALIAS:
            # Längsta namnet först, så att "coca cola" byts ut i sin helhet.
            for namn in sorted(grupp, key=len, reverse=True):
                monster = rf"(?<!\w){re.escape(namn)}(?!\w)"
                if re.search(monster, text):
                    ut += [re.sub(monster, annat, text) for annat in grupp if annat != namn]
                    break
    return list(dict.fromkeys(ut))


def _passar(sokt: list[str], typer: frozenset[str], hela_typer: dict[str, str], post: dict) -> int | None:
    """Alla ord måste passa varan, och varan måste vara av rätt typ för att räknas som säker."""
    samst, i_namnet, i_market, i_beskrivning = EXAKT, False, False, False
    for o in sokt:
        betyg = _betyg(o, post["namn"])
        if betyg is not None:
            i_namnet = True
            if not any(_betyg(o, [(h, stam(h))]) is not None for h in post["huvudord"]):
                betyg = MOJLIG  # nämns bara som tillbehör
        if hela_typer.get(o) in post["typer"]:
            # Alla varor av typen är lika bra träffar, så att priset avgör ordningen.
            betyg, i_namnet = SAMMANSATT, True
        elif betyg == SAMMANSATT and hela_typer.get(o) and post["typer"]:
            betyg = MOJLIG  # en annan sorts vara: "äpple" -> "Granatäpple"
        elif betyg is None:
            betyg = _betyg(o, post["ovrigt"])
            if betyg is None or betyg == MOJLIG:
                ratt_typ = not typer.isdisjoint(post["typer"])
                if _betyg(o, post["beskrivning"]) in (EXAKT, SAMMANSATT):
                    # "laktosfri grillost" -> "Grillost", beskriven som "Original, laktosfri"
                    i_beskrivning = True
                    betyg = SAMMANSATT if ratt_typ or len(sokt) > 1 else MOJLIG
                elif _betyg(o, post["kategori"]) is not None and (ratt_typ or not (typer and post["typer"])):
                    betyg, i_namnet = MOJLIG, True
                else:
                    return None
            else:
                i_market = True
        samst = max(samst, betyg)
    if not i_namnet and i_beskrivning:  # räcker bara om varan är av rätt typ: "fanta" -> "Läsk"
        return None if typer.isdisjoint(post["typer"]) else SAMMANSATT
    if not i_namnet:  # bara märket stämmer, t.ex. raden "Zoégas"
        return max(samst, SAMMANSATT)
    if typer and post["typer"] and not typer & post["typer"] and not i_market:
        return MOJLIG  # "vitlök" -> "Vitlök & Örter" från Philadelphia
    return samst


def _jfr_nyckel(e: dict):
    return (e["jfr"] is None, e["jfr_enhet"] or "", e["jfr"] or 0)


def _pris_nyckel(e: dict):
    return (e["styckpris"] is None, e["styckpris"] or 0)


SORTERING = {
    "jfr": _jfr_nyckel,
    "pris": _pris_nyckel,
    "namn": lambda e: e["namn"].casefold(),
    "butik": lambda e: (e["butik"], e["namn"].casefold()),
}


def aktuella(index: list[dict], idag: date) -> list[dict]:
    """Erbjudanden som gäller idag. Saknas ett datum antas det vara uppfyllt."""
    dag = idag.isoformat()
    return [p for p in index
            if (p["erbjudande"]["fran"] or dag) <= dag <= (p["erbjudande"]["till"] or dag)]


def sla_ihop(gamla: list[dict], nya: list[dict], idag: date) -> list[dict]:
    """Nya erbjudanden ersätter gamla, om inte alla nya börjar gälla senare.

    Lägger butiken ut nästa veckas blad i förväg ska den här veckans ligga kvar så länge.
    """
    dag = idag.isoformat()
    if any((e["fran"] or dag) <= dag for e in nya):
        return nya
    return [e for e in gamla if (e["fran"] or dag) <= dag <= (e["till"] or "")] + nya


def matcha(rader: list[str], index: list[dict], alias: bool = True) -> list[dict]:
    """Matchar inköpslistans rader. Bäst träff först, sedan lägst jämförpris."""
    ut = []
    for rad in rader:
        varianter = [v for v in map(_tolka_rad, _varianter(rad) if alias else [rad]) if v[0]]
        traffar = []
        for post in index:
            betyg = [b for v in varianter if (b := _passar(*v, post)) is not None]
            if betyg:
                traffar.append((min(betyg), post["erbjudande"]))
        traffar.sort(key=lambda t: (t[0], _jfr_nyckel(t[1])))
        ut.append({
            "rad": rad,
            "traffar": [e for b, e in traffar if b < MOJLIG],
            "mojliga": [e for b, e in traffar if b == MOJLIG],
        })
    return ut


def sok(index: list[dict], text: str = "", butik: str | None = None,
        max_pris: float | None = None, medlem: bool = True, sortera: str = "jfr") -> list[dict]:
    """Fritextsökning. Alla ord måste finnas i erbjudandet, i någon böjning, eller vara varans typ."""
    ord_ = [(o, stam(o.translate(_ACCENTER)) + " ") for o in text.casefold().split()]
    ut = [
        p["erbjudande"] for p in index
        if all(o in p["sok"] or f" {o}" in p["sok_kategori"] or (len(s) > 3 and s in p["sok_stam"])
               for o, s in ord_)
        and (not butik or butik.casefold() in p["erbjudande"]["butik"].casefold())
        and (max_pris is None or (p["erbjudande"]["styckpris"] is not None
                                  and p["erbjudande"]["styckpris"] <= max_pris))
        and (medlem or not p["erbjudande"]["medlem"])
    ]
    return sorted(ut, key=SORTERING[sortera])


_HELA, _SLUT, _BORJAN, _UTTRYCK, _MONSTER, _KATEGORIER, _UTLOSARE = _bygg_typregister()
