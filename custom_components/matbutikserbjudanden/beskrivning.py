"""Billigaste butiken som beskrivning på raderna i inköpslistan."""

from __future__ import annotations

import re

MARKE = "🏷️"
_MANADER = "jan feb mars apr maj juni juli aug sep okt nov dec".split()
# Bara text som exakt har vårt format räknas som vår. Lägger någon till egen text lämnas den i fred.
_VAR = re.compile(
    MARKE + r" (?:Billigast|Hittad hos): [^,\n]+, \d[\d \u00a0]*(?:[,.]\d+)? kr/\w+(?: \([^()\n]*\))?")


def ar_var(beskrivning: str | None) -> bool:
    return bool(_VAR.fullmatch((beskrivning or "").strip()))


def text(butiker: list[dict], kr) -> str | None:
    """Beskrivningen för en rad, från butikerna sorterade med den billigaste först."""
    if not butiker:
        return None
    e = butiker[0]
    ut = (f"{MARKE} {'Billigast' if len(butiker) > 1 else 'Hittad hos'}: "
          f"{e['butik'].replace(',', '')}, {kr(e['jfr'])} kr/{e['jfr_enhet']}")
    if not e.get("till"):
        return ut
    _, manad, dag = e["till"].split("-")
    # Listan visar Markdown, så sådana tecken får inte följa med från butikens text.
    delar = [re.sub(r"[()\[\]*_`<>\n]", "", e.get("erbjudande") or "").strip(),
             f"till {int(dag)} {_MANADER[int(manad) - 1]}", "medlemspris" if e.get("medlem") else ""]
    return f"{ut} ({', '.join(filter(None, delar))})"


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
