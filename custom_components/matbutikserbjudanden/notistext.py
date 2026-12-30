"""Texten i notisen. Utan Home Assistant, så att den går att testa."""

from __future__ import annotations

RUBRIK = "Nya erbjudanden och priser"


def _antal(n: int, en: str, flera: str) -> str:
    return f"{n} {en if n == 1 else flera}"


def text(nya: dict[str, int], data: dict) -> str:
    """nya: butik -> antal nya erbjudanden. data: det som sensorerna och panelen visar."""
    delar = [f"{_antal(sum(nya.values()), 'nytt erbjudande', 'nya erbjudanden')} från "
             f"{next(iter(nya)) if len(nya) == 1 else f'{len(nya)} butiker'}."]
    if traffar := sum(1 for r in data["rader"] if r["traffar"]):
        delar.append(f"{_antal(traffar, 'vara', 'varor')} på inköpslistan har erbjudanden.")
    butiker = data["jamforelse"]["lista"]["butiker"]
    if len(butiker) > 1:
        delar.append(f"Billigast för hela listan: {butiker[0]['butik']}.")
    saknas = [b["namn"] for b in data["butiker"] if b["fel"]]
    if saknas:
        delar.append(f"Kunde inte hämta erbjudanden från {', '.join(saknas)}.")
    priser = [k["namn"] for k in data["jamforelse"]["kallor"] if k["kvar"]]
    if priser:
        delar.append(f"Alla priser är inte klara än från {', '.join(priser)}.")
    return " ".join(delar)
