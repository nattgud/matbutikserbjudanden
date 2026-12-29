"""Sökning bland erbjudanden och matchning mot rader i inköpslistan."""

from __future__ import annotations

from datetime import date
import re

# Hur säker en träff är. Lägre är bättre.
EXAKT = 0      # "kaffe" -> "Kaffe"
SAMMANSATT = 1  # "kaffe" -> "Bryggkaffe" (svenska ord har huvudordet sist)
MOJLIG = 2     # "kyckling" -> "Kycklingfilé", men också "kaffe" -> "Kaffefilter"

_MANGD = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:-\s*\d+\s*)?(?:x|st|stycken|kg|kilo|g|gr|gram|hg|hekto|l|lit|liter|dl|cl|ml|"
    r"pack|p|paket|pkt|förp|förpackningar?|burk(?:ar)?|påsar?|påse|flask(?:a|or)|rullar?|%)?(?![\w%])"
    r"|\bx\s*\d+\b")
_STOPPORD = {"och", "eller", "med", "utan", "till", "av", "på", "för", "en", "ett", "några", "lite",
             "ca", "gärna", "st", "kg", "g", "l", "dl", "paket", "burk", "burkar", "påse", "påsar",
             "flaska", "flaskor", "förp", "valfri", "valfritt", "extra"}

# Ord som ser böjda ut men inte är det.
_OBOJLIGA = {"socker", "peppar", "vatten", "papper", "ingefär", "choklad"}
_SPECIAL = {"rötterna": "rot", "rötter": "rot", "nötterna": "nöt", "nötter": "nöt"}
_ANDELSER = ("arna", "orna", "erna", "ar", "or", "er", "en", "et", "na", "n", "a", "e", "o")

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
    "läsk": ("fläsk",),
}
# "Tortillachips Ost" är inte ost. Sådana varor blir bara möjliga träffar.
_SMAKSATT = ("chips", "snack", "olw", "estrella")
_SYNONYMER = {
    "köttfärs": ("nötfärs", "blandfärs"),
    "toapapper": ("toalettpapper",),
    "hushållspapper": ("hushållsrullar", "kökspapper"),
    "ketchup": ("tomatketchup",),
}


def stam(ord_: str) -> str:
    """Grov ordstam så att 'tomat' och 'tomater' blir samma sak."""
    for plural, singular in _SPECIAL.items():
        if ord_.endswith(plural):
            return ord_.removesuffix(plural) + singular
    if ord_.endswith(tuple(_OBOJLIGA)):
        return ord_
    for andelse in _ANDELSER:
        if ord_.endswith(andelse) and len(ord_) - len(andelse) >= 3:
            return ord_[: -len(andelse)]
    return ord_


def _ord(text: str | None) -> list[str]:
    return re.findall(r"[^\W\d_]+", (text or "").casefold())


def sokord(rad: str) -> list[str]:
    """'2 l mjölk (laktosfri)' -> ['mjölk', 'laktosfri']."""
    text = _MANGD.sub(" ", rad.casefold())
    return [o for o in _ord(text) if o not in _STOPPORD and len(o) > 1]


def indexera(erbjudande: dict) -> dict:
    """Förbereder ett erbjudande för sökning och matchning."""
    par = lambda *falt: [(o, stam(o)) for f in falt for o in _ord(erbjudande[f])]
    return {
        "erbjudande": erbjudande,
        "sok": " ".join(str(erbjudande[f] or "") for f in
                        ("namn", "marke", "storlek", "villkor")).casefold(),
        # Kategorier söks bara från ordets början: "Skafferi" innehåller "kaffe".
        "sok_kategori": "".join(f" {o}" for o in _ord(erbjudande["kategori"])),
        "namn": par("namn"),
        "ovrigt": par("marke", "storlek"),
        "kategori": par("kategori"),
    }


def _betyg(sokt: str, ord_: list[tuple[str, str]]) -> int | None:
    """Hur väl ett sökt ord passar det bästa av orden."""
    s = stam(sokt)
    undantag = _UNDANTAG.get(s, ())
    bast = None
    for helt, st in ord_:
        if helt == sokt or st == s:
            return EXAKT
        if len(s) < 3:  # "te" och "öl" finns inuti för många andra ord
            continue
        if st.endswith(s) and len(st) - len(s) >= 3:
            if not st.endswith(undantag):
                bast = SAMMANSATT
        elif bast is None and helt.startswith(s) and len(s) >= 4:
            bast = MOJLIG
    return bast


def _passar(sokt: list[str], post: dict) -> int | None:
    """Alla ord måste finnas, och minst ett av dem i varans namn eller kategori."""
    samst, i_namnet = EXAKT, False
    for o in sokt:
        betyg = min((b for alt in (o, *_SYNONYMER.get(o, ()))
                     if (b := _betyg(alt, post["namn"])) is not None), default=None)
        if betyg is not None:
            i_namnet = True
        elif (betyg := _betyg(o, post["ovrigt"])) is None or betyg == MOJLIG:
            if _betyg(o, post["kategori"]) is None:
                return None
            betyg = MOJLIG
            i_namnet = True
        samst = max(samst, betyg)
    if samst < MOJLIG and not any(m in stam(o) for m in (*_SMAKSATT, "nöt") for o in sokt):
        vara = " ".join(o for falt in ("namn", "ovrigt", "kategori") for o, _ in post[falt])
        if any(m in vara for m in _SMAKSATT):
            return MOJLIG
    if not i_namnet:  # bara märket stämmer, t.ex. raden "Zoégas"
        samst = max(samst, SAMMANSATT)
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


def matcha(rader: list[str], index: list[dict]) -> list[dict]:
    """Matchar inköpslistans rader. Bäst träff först, sedan lägst jämförpris."""
    ut = []
    for rad in rader:
        sokt = sokord(rad)
        traffar = []
        for post in index if sokt else ():
            if (betyg := _passar(sokt, post)) is not None:
                traffar.append((betyg, post["erbjudande"]))
        traffar.sort(key=lambda t: (t[0], _jfr_nyckel(t[1])))
        ut.append({
            "rad": rad,
            "traffar": [e for b, e in traffar if b < MOJLIG],
            "mojliga": [e for b, e in traffar if b == MOJLIG],
        })
    return ut


def sok(index: list[dict], text: str = "", butik: str | None = None,
        max_pris: float | None = None, medlem: bool = True, sortera: str = "jfr") -> list[dict]:
    """Fritextsökning. Alla ord måste finnas någonstans i erbjudandet."""
    ord_ = text.casefold().split()
    ut = [
        p["erbjudande"] for p in index
        if all(o in p["sok"] or f" {o}" in p["sok_kategori"] for o in ord_)
        and (not butik or butik.casefold() in p["erbjudande"]["butik"].casefold())
        and (max_pris is None or (p["erbjudande"]["styckpris"] is not None
                                  and p["erbjudande"]["styckpris"] <= max_pris))
        and (medlem or not p["erbjudande"]["medlem"])
    ]
    return sorted(ut, key=SORTERING[sortera])
