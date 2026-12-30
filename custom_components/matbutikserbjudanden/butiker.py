"""Hämtar och tolkar erbjudanden från butikernas webbplatser.

Funktionerna här blockerar och ska köras i en egen tråd. Coop hämtas i coop.py,
men tolkas här.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time as dtid, timedelta
import html
import json
import re
import threading
import time
from zoneinfo import ZoneInfo

import requests

PAUS = 1.0  # sekunder mellan anrop, för att inte belasta sajterna
# Willys robots.txt ber om 10 sekunder mellan anrop och besök bara 04:00-08:45 UTC.
PAUSER = {"willys": 10.0}
# Slutar lite tidigare, så att en påbörjad kategori hinner bli klar.
BESOKSTIDER = {"willys": (dtid(4, 0), dtid(8, 42))}
UA = "Mozilla/5.0 (compatible; MatErbjudanden/1.0; privat bruk)"

FALT = ["butik", "namn", "marke", "storlek", "kategori", "erbjudande", "pris", "antal",
        "styckpris", "ordinarie", "jfr", "jfr_enhet", "medlem", "villkor", "fran", "till"]


# ---------- Hjälpfunktioner ----------

def tal(text):
    """'1 299,50', '24:90' eller '199:-' -> float. None om inget tal finns."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    m = re.search(r"\d+(?:[ \u00a0]\d{3})*(?:[.,:]\d+)?", text)
    return float(re.sub(r"[ \u00a0]", "", m[0]).replace(",", ".").replace(":", ".")) if m else None


ENHETER = {"kg": "kg", "kgm": "kg", "l": "l", "lit": "l", "liter": "l", "ltr": "l",
           "st": "st", "styck": "st", "pce": "st"}


def jamforpris(text):
    """'Jfr-pris 34,38-59,46/kg' -> (34.38, 'kg'). Lägsta värdet vid intervall."""
    m = re.search(r"(\d[\d \u00a0]*(?:[.,:]\d+)?)(?:\s*-\s*[\d.,:]+)?\s*(?:kr)?\s*/\s*"
                  r"(kg|liter|lit|l|st)\b", text or "", re.I)
    return (tal(m[1]), ENHETER[m[2].lower()]) if m else (None, None)


def ren(text):
    """Tar bort HTML-taggar och överflödiga blanksteg."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def kr(v):
    return "" if v is None else f"{v:.2f}".replace(".", ",").replace(",00", "")


def rad(**k):
    r = {f: k.get(f) for f in FALT}
    r["antal"] = int(r["antal"] or 1)
    r["medlem"] = bool(r["medlem"])
    if r["pris"] is not None:
        r["styckpris"] = round(r["pris"] / r["antal"], 2)
    return r


class Avvisad(Exception):
    """Butiken vill inte ha fler automatiska anrop just nu."""


def far_hamtas(kedja, nu):
    """Om kedjan tar emot automatiska besök just nu."""
    tider = BESOKSTIDER.get(kedja)
    return tider is None or tider[0] <= nu.astimezone(UTC).time() < tider[1]


def las_js(sida, start):
    """Läser datat som börjar efter texten start. Det är JavaScript, inte ren JSON."""
    i = sida.find(start)
    if i < 0:
        raise ValueError("hittar inte datat i sidan (ändrad struktur?)")
    # Byt undefined m.m. mot null utanför strängar.
    js = re.sub(r'("(?:\\.|[^"\\])*")|\bundefined\b|new (?:Map|Set|Date)\([^)]*\)',
                lambda m: m[1] or "null", sida[i + len(start):])
    return json.JSONDecoder().raw_decode(js)[0]


_las = {kedja: threading.Lock() for kedja in PAUSER}
_senast = dict.fromkeys(PAUSER, float("-inf"))


def _vanta(kedja):
    """Pausen före ett anrop. Kedjor med egen paus delar den mellan alla trådar."""
    if kedja not in PAUSER:
        time.sleep(PAUS)
        return
    with _las[kedja]:
        time.sleep(max(0, _senast[kedja] + PAUSER[kedja] - time.monotonic()))
        _senast[kedja] = time.monotonic()


def hamta(s, url, **params):
    _vanta(getattr(s, "kedja", None))
    r = s.get(url, params=params or None, timeout=30)
    if r.status_code in (202, 403, 429):  # 202 är ICA:s robotkontroll, med tom sida
        raise Avvisad(f"butiken tar inte emot fler anrop just nu ({r.status_code})")
    r.raise_for_status()
    return r


# ---------- ICA ----------

def tolka_ica(sida):
    ut = []
    for o in las_js(sida, '"weeklyOffers":'):
        d, p = o["details"], o.get("parsedMechanics") or {}
        text = d.get("mechanicInfo") or ""
        pris = None
        if p.get("benefitType") == "FIXED" and p.get("value2"):
            pris = tal(f"{p['value2']},{p.get('value3') or '0'}")
        jfr, enhet = jamforpris(o.get("comparisonPrice"))
        if jfr is None and pris is not None and "/kg" in text:
            jfr, enhet = pris, "kg"
        butik = (o.get("stores") or [{}])[0]
        ut.append(rad(
            namn=d["name"], marke=d.get("brand"), storlek=d.get("packageInformation"),
            kategori=(o.get("category") or {}).get("articleGroupName"), erbjudande=text,
            pris=pris, antal=p.get("quantity"), ordinarie=tal(butik.get("regularPrice")),
            jfr=jfr, jfr_enhet=enhet, till=(o.get("validTo") or "")[:10] or None,
            villkor=ren(" ".join(filter(None, [d.get("customerInformation"),
                                               o.get("restriction"), o.get("condition")])))))
    return ut


def ica(s, id_):
    return tolka_ica(hamta(s, f"https://www.ica.se/erbjudanden/{id_}/").text)


# ---------- Willys ----------

def willysdatum(t):
    try:
        return datetime.strptime(t, "%d/%m-%Y").date().isoformat()
    except (TypeError, ValueError):
        return None


def tolka_willys(data):
    ut, sedda = [], set()
    for v in data["results"]:
        for p in v.get("potentialPromotions") or []:
            if p["code"] in sedda:
                continue
            sedda.add(p["code"])
            pris = p.get("price")
            if pris is None:
                pris = tal(p.get("rewardLabel"))
            jfr, enhet = jamforpris(p.get("comparePrice"))
            text = " ".join(filter(None, [p.get("conditionLabel"), p.get("rewardLabel")]))
            ut.append(rad(
                namn=p.get("name") or v["name"], marke=", ".join(p.get("brands") or []),
                storlek=p.get("weightVolume") or v.get("displayVolume"), erbjudande=text,
                pris=pris, antal=p.get("qualifyingCount"), ordinarie=tal(v.get("price")),
                jfr=jfr, jfr_enhet=enhet, medlem=p.get("campaignType") == "LOYALTY",
                villkor=ren(" ".join(filter(None, [p.get("description"),
                                                   p.get("redeemLimitLabel")]))),
                fran=willysdatum(p.get("startDate")), till=willysdatum(p.get("endDate"))))
    return ut


def willys(s, id_):
    ut, sida = [], 0
    while True:
        data = hamta(s, "https://www.willys.se/search/campaigns/offline",
                     q=id_, type="PERSONAL_GENERAL", page=sida, size=500).json()
        ut += tolka_willys(data)
        sida += 1
        if sida >= data["pagination"]["numberOfPages"]:
            return ut


# ---------- City Gross ----------

def tolka_citygross(varor):
    ut = []
    for v in varor:
        priser = v["productStoreDetails"]["prices"]
        p = priser.get("activePromotion")
        if not p:
            continue
        antal = p.get("minQuantity") or 1
        enhet = "kg" if p["priceDetails"]["unit"] == "KGM" else "st"
        text = f"{antal} för {kr(p['value'])} kr" if antal > 1 else f"{kr(p['value'])} kr/{enhet}"
        grans = p.get("maxAppliedPerReceipt")
        ut.append(rad(
            namn=v["name"], marke=v.get("brand"), storlek=v.get("descriptiveSize"),
            kategori=v.get("superCategory"), erbjudande=text, pris=p["value"], antal=antal,
            ordinarie=(priser.get("ordinaryPrice") or {}).get("price"),
            jfr=p["priceDetails"].get("comparativePrice"),
            jfr_enhet=ENHETER.get((p["priceDetails"].get("comparativePriceUnit") or "").lower()),
            medlem=p.get("membersOnly"), villkor=f"Max {grans} köp/kvitto" if grans else "",
            fran=(p.get("from") or "")[:10] or None, till=(p.get("to") or "")[:10] or None))
    return ut


def citygross(s, id_):
    return tolka_citygross(hamta(
        s, "https://www.citygross.se/api/v1/Loop54/category/2930/products",
        currentWeekDiscountOnly="true", discountonly="true", skip=0, store=id_,
        take=1000).json()["items"])


# ---------- Lidl (samma erbjudanden i hela landet) ----------

def lidldatum(ts):
    return datetime.fromtimestamp(ts, ZoneInfo("Europe/Stockholm")).date().isoformat() if ts else None


def tolka_lidl(sida):
    from bs4 import BeautifulSoup
    ut = []
    for el in BeautifulSoup(sida, "html.parser").select("[data-grid-data]"):
        g = json.loads(el["data-grid-data"])
        p, medlem = g.get("price") or {}, False
        rabatt = (p.get("discount") or {}).get("discountText")
        if p.get("price") is None and g.get("lidlPlus"):
            plus = g["lidlPlus"][0]
            p, medlem, rabatt = plus["price"], True, plus.get("highlightText")
        if p.get("price") is None:
            continue
        ordinarie = p.get("oldPrice")
        for region in (g.get("regionsPrices") or {}).values() if medlem else ():
            plus = (region.get("currentLidlPlusPrice") or {}).get("price") or {}
            ordinarie = ordinarie or plus.get("oldPrice")
        bas = (p.get("basePrice") or {}).get("text") or ""
        jfr, enhet = jamforpris(bas)
        if jfr is None and bas.startswith("/kg"):
            jfr, enhet = p["price"], "kg"
        fakta = g.get("keyfacts") or {}
        ut.append(rad(
            namn=g["fullTitle"], marke=(g.get("brand") or {}).get("name"),
            storlek=(p.get("packaging") or {}).get("text"),
            kategori=(fakta.get("wonCategoryPrimary") or "").split("/")[-1],
            erbjudande=f"{kr(p['price'])} kr" + (bas if bas.startswith("/") else ""),
            pris=p["price"], ordinarie=ordinarie, jfr=jfr, jfr_enhet=enhet, medlem=medlem,
            villkor=" ".join(filter(None, [rabatt, ren(fakta.get("description"))])),
            fran=lidldatum(g.get("storeStartDate")), till=lidldatum(g.get("storeEndDate"))))
    return ut


def lidl(s, _):
    start = hamta(s, "https://www.lidl.se/").text
    lankar = sorted(set(re.findall(r"/c/store/[a-z0-9-]+/a\d+", start)))
    unika = {}
    for lank in lankar:
        for r in tolka_lidl(hamta(s, "https://www.lidl.se" + lank).text):
            unika[r["namn"], r["storlek"], r["pris"], r["fran"]] = r
    return list(unika.values())


# ---------- ÖoB (samma annonsblad i hela landet) ----------

# Bladets text saknar struktur: "SPARA 20.- NU 59 90 /st GEVALIA SNABBKAFFE Refill 200 g.
# (79,90) Jfr.pris 299,50/kg". Bara entydiga erbjudanden tas med, hellre ett för lite än fel pris.
_OOB_SPARA = re.compile(r"SPARA \d+(?: ?\.-| \d\d(?!\d| ?\.-))(?: ?/\w+)?")
_OOB_ORD = r"[A-ZÅÄÖÉÜ][A-ZÅÄÖÉÜ’'&/.-]*"
_OOB_VARA = re.compile(
    r"(?<![\d.,x-])(?<! \d )(?<! \d\d )(?:(?P<antal>\d{1,2}) )?"
    r"(?:(?P<kr>\d{1,4}) ?\.-|(?P<kr2>\d{1,3}) (?P<ore>\d\d)(?!\d| ?\.-|[,x-]))"
    r"(?P<mellan>(?: ?(?:NU|§|FR\.|/(?:st|förp|hg|kg)\b\.?))*) ?"
    rf"(?P<namn>{_OOB_ORD}(?: (?:{_OOB_ORD}|&|/|[–-](?= MAX)|\d+(?= KG/KUND)|\d+/KUND))*)(?![a-zåäöé])")
# Här börjar nästa varas siffror, även om den varan inte gick att tolka.
_OOB_NASTA = re.compile(r"(?<![\d.,x-])\d{1,4} (?:\d\d(?![\d,x-])|\.-)|\d\.-|§")
_OOB_BRUS = re.compile(r"§|J ?fr\b|Alla tillbehör|\+pant|Mixa fritt|Nyhet!|F(?:ast|AST) (?:klubbdeal|LÅGPRIS)|\d+- ?pack\s*$")
_MANADER = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]


def oobdatum(text, idag):
    """'gäller v.53 (28 dec–3 jan)' -> (från, till). Utan datum antas innevarande vecka."""
    m = re.search(r"\((\d{1,2})(?: ([a-z]{3})[a-z]*\.?)? ?[–-] ?(\d{1,2}) ([a-z]{3})[a-z]*\.?\)", text)
    if not m or m[4] not in _MANADER or (m[2] or m[4]) not in _MANADER:
        mandag = idag - timedelta(days=idag.weekday())
        return mandag, mandag + timedelta(days=6)
    slutmanad = _MANADER.index(m[4]) + 1
    till = min((date(ar, slutmanad, int(m[3])) for ar in (idag.year - 1, idag.year, idag.year + 1)),
               key=lambda d: abs(d - idag))
    startmanad = _MANADER.index(m[2] or m[4]) + 1
    return date(till.year - (startmanad > slutmanad), startmanad, int(m[1])), till


def tolka_oob(sida, idag=None):
    start = sida.find('"pageTexts":')
    if start < 0:
        raise ValueError("hittar inte annonsbladets text (ändrad struktur?)")
    sidor = json.JSONDecoder().raw_decode(sida[start + len('"pageTexts":'):].lstrip())[0]
    fran, till = oobdatum(" ".join(sidor), idag or date.today())
    ut = []
    for text in sidor:
        text = _OOB_SPARA.sub("§", " ".join(text.split()))
        text = re.sub(r"(/(?:kg|l|st))(?=[A-ZÅÄÖ])", r"\1 ", text)
        varor = list(_OOB_VARA.finditer(text))
        for i, m in enumerate(varor):
            namn = m["namn"]
            if sum(len(o) == 1 and o.isalpha() for o in namn.split()) > 1:
                continue  # "PA R T Y": spärrad text går inte att läsa säkert
            grans = re.search(r"\s*[–-]? MAX (\d+)( KG)?/KUND", namn)
            if grans:
                namn = namn[:grans.start()]
            namn = " ".join(o.capitalize() for o in namn.replace("- ", "").strip(" /&–-.").split())
            if not re.search(r"[^\W\d_]{3}", namn):
                continue
            slut = varor[i + 1].start() if i + 1 < len(varor) else len(text)
            resten = _OOB_NASTA.split(text[m.end():slut])[0]
            jfr_m = re.search(r"Jfr\.? ?pris", resten)
            jfr, jfr_enhet = jamforpris(resten[jfr_m.end():]) if jfr_m else (None, None)
            info = resten[:jfr_m.start()] if jfr_m else resten
            ord_m = re.search(r"\((\d+(?:,\d+)?)(?:,-)?(?:-(\d+(?:,\d+)?))?(?:,-)?(?: ?/ ?\w+\.?)?\)", info)
            if ord_m:
                info = info[:ord_m.start()]
            info = _OOB_BRUS.split(info)[0].strip(" .")

            pris = tal(m["kr"]) if m["kr"] else int(m["kr2"]) + int(m["ore"]) / 100
            antal = int(m["antal"] or 1)
            ordinarie = tal(ord_m[1]) if ord_m else None
            # Ett pris över det ordinarie betyder att siffrorna har blandats ihop.
            if pris <= 0 or antal < 1 or (ord_m and pris / antal > tal(ord_m[2] or ord_m[1])):
                continue
            per = re.search(r"/(st|förp|hg|kg)", m["mellan"])
            if per and per[1] in ("hg", "kg"):
                jfr, jfr_enhet = round(pris * (10 if per[1] == "hg" else 1), 2), "kg"
            visa = f"{antal} för {kr(pris)} kr" if antal > 1 else (
                ("Från " if "FR." in m["mellan"] else "") + f"{kr(pris)} kr" + (per[0] if per else ""))
            storlek = re.search(r"\d[\d,x-]* ?(?:g|kg|cl|ml|l|liter|LITER)\b", info)
            if storlek:
                info = info.removeprefix(storlek[0]).strip(" .,")
            nara = text[max(0, m.start() - 20):m.start()]
            ut.append(rad(
                namn=namn, storlek=storlek[0].lower() if storlek else None, erbjudande=visa, pris=pris,
                antal=antal, ordinarie=ordinarie, jfr=jfr, jfr_enhet=jfr_enhet,
                villkor=". ".join(filter(None, [
                    info, f"Max {grans[1]}{' kg' if grans[2] else ''} per kund" if grans else "",
                    "Pant tillkommer" if "+pant" in nara else "",
                    "Kan kräva medlemskap" if "klubbdeal" in nara + resten else ""])),
                fran=fran.isoformat(), till=till.isoformat()))
    return ut


def oob(s, _):
    return tolka_oob(hamta(s, "https://ipaper.ipapercms.dk/oob/").text)


# ---------- Coop (hämtningen finns i coop.py) ----------

def tolka_coop(kort, idag=None):
    idag = idag or date.today()
    mandag = idag - timedelta(days=idag.weekday())
    ut, sedda = [], set()
    for k in kort:
        nyckel = (k["namn"], k["marke"], k["storlek"], k["pris"])
        if nyckel in sedda:
            continue
        sedda.add(nyckel)
        text, medlem = k["pris"], k["pris"].startswith("Medlem")
        huvud = re.split(r", (?:Jämförpris|Max|Pant)", text)[0]
        m = re.search(r"(?:(\d+) för )?(\d[\d \u00a0]*(?:,\d+)?)\s*(?:kronor|kr)"
                      r"(?: och (\d+) öre)?(?: per (kilo|styck|liter|hekto))?", huvud)
        pris = antal = per = None
        if m:
            pris, antal, per = tal(m[2]) + int(m[3] or 0) / 100, m[1], m[4]
        kort_enhet = {"kilo": "/kg", "styck": "/st", "liter": "/l", "hekto": "/hg"}.get(per, "")
        visa = (f"{antal} för " if antal else "") + f"{kr(pris)} kr{kort_enhet}" if m else huvud
        jfr, enhet = jamforpris(k["extra"])
        if jfr is None and per in ("kilo", "hekto"):
            jfr, enhet = pris * (10 if per == "hekto" else 1), "kg"
        ut.append(rad(
            namn=k["namn"], marke=k["marke"].rstrip("."), storlek=k["storlek"],
            erbjudande=visa, pris=pris, antal=antal, jfr=jfr, jfr_enhet=enhet, medlem=medlem,
            villkor=ren(k["info"] + " " + re.sub(r"Jfr-pris.*?/\w+\.?", "", k["extra"])),
            fran=mandag.isoformat(), till=(mandag + timedelta(days=6)).isoformat()))
    return ut


KEDJOR = {"ica": ica, "willys": willys, "citygross": citygross, "lidl": lidl,
          "oob": oob}


def hamta_butik(kedja, id_):
    """Hämtar en butik. Blockerar, kör i en tråd."""
    with requests.Session() as s:
        s.headers.update({"User-Agent": UA, "Accept-Language": "sv-SE,sv;q=0.9"})
        s.kedja = kedja
        return KEDJOR[kedja](s, id_)
