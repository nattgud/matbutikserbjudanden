"""Vad som ska hämtas och när: högst en gång per butik, kategori och vecka."""

from __future__ import annotations

from datetime import datetime, timedelta

VECKOR_MINNE = 8   # så länge en varugrupp kommer ihåg att den har stått på listan
VANLIG_VECKOR = 2  # så många av de veckorna krävs för att den ska hämtas i förväg
VANTA_EFTER_FEL = (timedelta(minutes=15), timedelta(hours=1), timedelta(hours=6), timedelta(hours=24))


def veckostart(nu: datetime, timme: int) -> datetime:
    """Senaste måndagen klockan timme. Äldre priser än så räknas som gamla."""
    mandag = (nu - timedelta(days=nu.weekday())).replace(hour=timme, minute=0, second=0, microsecond=0)
    return mandag if mandag <= nu else mandag - timedelta(days=7)


def notera(vanor: dict[str, list[str]], grupper, nu: datetime) -> bool:
    """Minns att grupperna står på listan den här veckan. Sant om något ändrades."""
    vecka = (nu - timedelta(days=nu.weekday())).date()
    grans = (vecka - timedelta(weeks=VECKOR_MINNE - 1)).isoformat()
    andrat = False
    for g in grupper:
        veckor = vanor.setdefault(g, [])
        if vecka.isoformat() not in veckor:
            veckor.append(vecka.isoformat())
            andrat = True
    for g in list(vanor):
        kvar = [v for v in vanor[g] if v >= grans]
        if kvar != vanor[g]:
            andrat = True
            vanor[g] = kvar
        if not kvar:
            del vanor[g]
    return andrat


def vanliga(vanor: dict[str, list[str]]) -> set[str]:
    return {g for g, veckor in vanor.items() if len(veckor) >= VANLIG_VECKOR}


def ar_farsk(hamtad: str | None, grans: datetime) -> bool:
    return hamtad is not None and datetime.fromisoformat(hamtad) >= grans


def nasta_forsok(antal_fel: int, nu: datetime) -> str:
    """Väntar längre för varje fel i rad."""
    return (nu + VANTA_EFTER_FEL[min(antal_fel, len(VANTA_EFTER_FEL)) - 1]).isoformat()
