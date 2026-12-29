"""Billigaste butiken som beskrivning på raderna i inköpslistan."""

from __future__ import annotations

import re

MARKE = "🏷️"
_MANADER = "jan feb mars apr maj juni juli aug sep okt nov dec".split()
# Bara text som exakt har vårt format räknas som vår. Lägger någon till egen text lämnas den i fred.
_VAR = re.compile(
    MARKE + r" (?:(?:Billigast|Hittad hos): [^,\n]+, \d[\d \u00a0]*(?:[,.]\d+)? kr/\w+(?: \([^()\n]*\))?"
    r"|Valt: [^,\n]+, [^()\n]+ \([^()\n]*\))")


def ar_var(beskrivning: str | None) -> bool:
    return bool(_VAR.fullmatch((beskrivning or "").strip()))


def _ren(text: str | None) -> str:
    """Listan visar Markdown, så sådana tecken får inte följa med från butikens text."""
    return re.sub(r"[()\[\]*_`<>\n]", "", text or "").strip()


def _kampanj(e: dict) -> list[str]:
    if not e.get("till"):
        return []
    _, manad, dag = e["till"].split("-")
    return [_ren(e.get("erbjudande")), f"till {int(dag)} {_MANADER[int(manad) - 1]}",
            "medlemspris" if e.get("medlem") else ""]


def text(butiker: list[dict], kr, valt: dict | None = None, med_namn: bool = False) -> str | None:
    """Beskrivningen för en rad: varan man har valt, annars den billigaste, som står först.

    Varans namn tas med när den inte passar hela raden, så att det syns vad priset gäller.
    """
    if valt:
        pris = f"{kr(valt['jfr'])} kr/{valt['jfr_enhet']}" if valt["jfr"] and valt["jfr_enhet"] else ""
        delar = [_ren(valt["namn"]), *_kampanj(valt)]
        if not pris:
            pris = _ren(valt.get("erbjudande")) or "pris i butik"
            delar = [d for d in delar if d != pris]
        return f"{MARKE} Valt: {valt['butik'].replace(',', '')}, {pris} ({', '.join(filter(None, delar))})"
    if not butiker:
        return None
    e = butiker[0]
    ut = (f"{MARKE} {'Billigast' if len(butiker) > 1 else 'Hittad hos'}: "
          f"{e['butik'].replace(',', '')}, {kr(e['jfr'])} kr/{e['jfr_enhet']}")
    kampanj = ", ".join(filter(None, [_ren(e["namn"]) if med_namn else "", *_kampanj(e)]))
    return f"{ut} ({kampanj})" if kampanj else ut


def andringar(rader: list[dict], texter: dict[str, str | None]) -> list[tuple[str, str | None]]:
    """(uid, ny beskrivning) för raderna som ska ändras.

    En text som är None tas bort. Rader som saknas i texter lämnas som de är, och avbockade
    rader ska inte ha någon text alls.
    """
    ut = []
    for r in rader:
        nu = r.get("description") or ""
        if not r.get("uid") or (nu.strip() and not ar_var(nu)):
            continue
        klar = r.get("status") == "completed"
        if not klar and r.get("summary") not in texter:
            continue
        ny = None if klar else texter[r["summary"]]
        if (ny or "") != nu.strip():
            ut.append((r["uid"], ny))
    return ut
