"""Vad som ska hämtas och när: högst en gång per butik, kategori och vecka."""

from __future__ import annotations

from datetime import date, datetime, timedelta

VECKOR_MINNE = 8   # så länge en varugrupp kommer ihåg att den har stått på listan
VANLIG_VECKOR = 2  # så många av de veckorna krävs för att den ska hämtas i förväg
VANTA_EFTER_FEL = (timedelta(minutes=15), timedelta(hours=1), timedelta(hours=6), timedelta(hours=24))


def veckostart(nu: datetime, timme: int) -> datetime:
    """Senaste måndagen klockan timme. Äldre priser än så räknas som gamla."""
    mandag = (nu - timedelta(days=nu.weekday())).replace(hour=timme, minute=0, second=0, microsecond=0)
    return mandag if mandag <= nu else mandag - timedelta(days=7)


def senaste_tillfalle(nu: datetime, timme: int) -> datetime:
    """Senaste gången klockan var timme (lokal tid)."""
    tid = nu.replace(hour=timme, minute=0, second=0, microsecond=0)
    return tid if tid <= nu else tid - timedelta(days=1)


def galler(erbjudanden: list[dict], dag: date) -> list[dict]:
    """Erbjudandena som har börjat gälla den dagen. Kommande sparas, men räknas inte som nya än."""
    return [e for e in erbjudanden if (e.get("fran") or "") <= dag.isoformat()]


def antal_nya(gamla: list[dict], nya: list[dict]) -> int:
    """Så många av erbjudandena fanns inte förra gången."""
    def nyckel(e: dict) -> tuple:
        return e["namn"], e.get("storlek"), e["erbjudande"]

    fanns = {nyckel(e) for e in gamla}
    return sum(nyckel(e) not in fanns for e in nya)


def har_bytt(gamla: list[dict], nya: list[dict]) -> bool:
    """Om butiken har lagt ut nya erbjudanden: mer än hälften fanns inte förra gången."""
    return antal_nya(gamla, nya) * 2 > len(nya)


def erbjudanden_gamla(sparad: dict, nu: datetime, timme: int) -> bool:
    """Om en butiks erbjudanden behöver hämtas, högst en gång per dag.

    Butikerna byter på måndagar. Har de inte bytt då prövas tisdag och onsdag också. Resten av
    veckan hämtas bara när ett erbjudande har gått ut, för då kan ett nytt ha kommit i stället.
    """
    if not sparad.get("hamtad"):
        return True
    hamtad = datetime.fromisoformat(sparad["hamtad"])
    tillfalle, vecka = senaste_tillfalle(nu, timme), veckostart(nu, timme)
    if hamtad >= tillfalle:
        return False
    if sparad.get("fel") or hamtad < vecka:
        return True
    if tillfalle.weekday() < 3 and sparad.get("bytt") and datetime.fromisoformat(sparad["bytt"]) < vecka:
        return True
    fran, till = hamtad.astimezone(nu.tzinfo).date().isoformat(), tillfalle.date().isoformat()
    return any(fran <= (e.get("till") or "") < till for e in sparad["erbjudanden"])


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
