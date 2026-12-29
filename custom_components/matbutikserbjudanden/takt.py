"""Hur tätt varje kedja får anropas. Takten ställer in sig efter hur butiken svarar."""

from __future__ import annotations

from datetime import datetime, timedelta

ANTAL = 4               # så många anrop ryms i varje period
# Sekunder. ICA svarar 202 som AWS WAF gör, och där utlöses kontrollen av fem anrop på fem minuter
# (regeln TGT_VolumetricIpTokenAbsent). ICA har inte själva angett någon gräns.
START = {"ica": 360.0}
SNABBAST = {"ica": 330.0}
LANGSAMMAST = 3600.0
EFTER_NEJ = 60.0        # kortaste perioden för en kedja som har sagt ifrån
PROVA_EFTER = 20        # godkända anrop i rad innan perioden kortas
MINNS_NEJ = timedelta(days=30)


def period(takter: dict[str, dict], kedja: str) -> float:
    """Periodens längd i sekunder. 0 betyder ingen gräns utöver pausen mellan anropen."""
    return takter.get(kedja, {}).get("period", START.get(kedja, 0.0))


def godkant(takter: dict[str, dict], kedja: str, nu: datetime) -> None:
    """Efter tillräckligt många godkända anrop i rad prövas en något högre takt."""
    t = takter.setdefault(kedja, {})
    t["i_rad"] = t.get("i_rad", 0) + 1
    nuvarande = period(takter, kedja)
    if not nuvarande or t["i_rad"] % PROVA_EFTER:
        return
    kortast = SNABBAST.get(kedja, EFTER_NEJ)
    if "golv" in t and datetime.fromisoformat(t["golv_till"]) > nu:
        kortast = max(kortast, t["golv"])
    t["period"] = min(nuvarande, max(kortast, nuvarande * 0.8))


def avvisat(takter: dict[str, dict], kedja: str, nu: datetime) -> None:
    """Halverar takten och undviker ett tag att gå tillbaka till den som avvisades."""
    t = takter.setdefault(kedja, {})
    if not t.get("i_rad"):
        return  # inget har godkänts sedan förra gången, så det är spärren som sitter i
    nuvarande = period(takter, kedja)
    t.update(
        i_rad=0,
        period=min(LANGSAMMAST, max(EFTER_NEJ, nuvarande * 2)),
        golv=min(LANGSAMMAST, max(EFTER_NEJ, nuvarande * 1.5)),
        golv_till=(nu + MINNS_NEJ).isoformat())
