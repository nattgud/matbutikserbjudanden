"""Sparar butikernas ordinarie priser och hämtar bara det som saknas."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from time import time
from zlib import crc32

import requests

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import butiker, coop, matchning, sortiment, takt, vanor
from .const import DOMAIN, HAMTA_TIMME

_LOGGER = logging.getLogger(__name__)

SAMLA = 4  # sekunder att vänta in fler nya rader innan hämtningen börjar
MELLAN_KATEGORIER = 0.5  # sekunder, utöver pausen före varje anrop
SPARA_EFTER = 30
# Förrådet sparas när allt är hämtat. Startar Home Assistant om innan dess sparas det då.
SPARA_FORRAD_SENAST = 3600
TRAD_LIVSLANGD = timedelta(days=30)
GLOM_EFTER = timedelta(weeks=5)
FORRAD_LIVSLANGD = timedelta(weeks=4)


@dataclass(frozen=True)
class Kalla:
    """En plats att hämta ordinarie priser från."""

    kedja: str
    butik: str  # namnet som visas
    id: str     # butikens nummer hos kedjan

    @property
    def nyckel(self) -> str:
        return f"{self.kedja}:{self.id}"

    def kategorier(self, grupp: str) -> tuple:
        return getattr(sortiment.GRUPPER[grupp], self.kedja)


def prislager(hass: HomeAssistant) -> Store:
    return Store(hass, 1, f"{DOMAIN}_priser")


def forradslager(hass: HomeAssistant) -> Store:
    """Egen fil, så att det stora förrådet inte skrivs om varje gång något annat ändras."""
    return Store(hass, 1, f"{DOMAIN}_forrad")


def _i_forradet(nyckel: str) -> bool:
    return nyckel.split(":")[0] in butiker.BESOKSTIDER


def kallor(valda: list, webblasare: str) -> list[Kalla]:
    """Willys Hemma, Lidl och ÖoB saknas: för dem finns bara erbjudandena."""
    ut = []
    for namn, kedja, id_ in valda:
        if kedja == "ica":
            ut.append(Kalla(kedja, namn, sortiment.ica_nummer(id_)))
        elif kedja == "citygross" or (kedja == "willys" and id_ == sortiment.WILLYS_BUTIK):
            ut.append(Kalla(kedja, namn, id_))
    if webblasare and any(kedja == "coop" for _, kedja, _ in valda):
        ut.append(Kalla("coop", sortiment.COOP_BUTIK, coop.E_BUTIK["productionUnitId"]))
    return ut


class Priser:
    """Ordinarie priser per butik och kategori, hämtade högst en gång i veckan."""

    def __init__(self, hass: HomeAssistant, entry, valda: list, webblasare: str,
                 vid_nytt: Callable[[], None]) -> None:
        self._hass = hass
        self._entry = entry
        self._webblasare = webblasare
        self._vid_nytt = vid_nytt
        self.kallor = kallor(valda, webblasare)
        self._lager = prislager(hass)
        self._forradslager = forradslager(hass)
        self._forrad_osparat = False
        # "källa|kategori" -> {"hamtad", "anvand", "varor"}
        self._kategorier: dict[str, dict] = {}
        self._trad: dict[str, dict] = {}   # källa -> {"hamtad", "id": {sökväg: id}}
        self._fel: dict[str, dict] = {}    # källa -> {"text", "antal", "igen"}
        self._vanor: dict[str, list[str]] = {}
        self._index: dict[str, list[dict]] = {}
        self._pa_listan: set[str] = set()
        self._arbetar: set[str] = set()
        # Butiker på samma webbplats hämtas en i taget.
        self._las = {k.kedja: asyncio.Lock() for k in self.kallor}
        self._anrop: dict[str, list[float]] = {}  # kedja -> tiderna för de senaste anropen
        self._takter: dict[str, dict] = {}  # kedja -> inlärd takt, se takt.py
        self._minut = 5 + crc32(entry.entry_id.encode()) % 50  # då timkontrollen går
        self._avbryt_start: CALLBACK_TYPE | None = None
        self._avbryt_forsok: CALLBACK_TYPE | None = None

    async def async_starta(self) -> None:
        sparat = await self._lager.async_load() or {}
        forrad = await self._forradslager.async_load() or {}
        self._trad = sparat.get("trad", {})
        self._vanor = sparat.get("vanor", {})
        self._fel = sparat.get("fel", {})
        # Sparas, så att gränsen gäller även efter en omstart.
        self._anrop = sparat.get("anrop", {})
        self._takter = sparat.get("takter", {})
        egna = {k.nyckel for k in self.kallor}
        grans = dt_util.utcnow() - GLOM_EFTER
        self._kategorier = {
            n: k for n, k in (sparat.get("kategorier", {}) | forrad.get("kategorier", {})).items()
            if n.split("|")[0] in egna and datetime.fromisoformat(k["anvand"]) > grans}
        self._index = await self._hass.async_add_executor_job(
            lambda: {n: _indexera(k["varor"]) for n, k in self._kategorier.items()})
        # Tittar efter varje timme men hämtar bara det som är gammalt. Minuten skiljer sig
        # mellan installationer, så att inte alla frågar butikerna samtidigt.
        self._entry.async_on_unload(async_track_time_change(
            self._hass, self._vid_timme, minute=self._minut, second=0))
        self._entry.async_on_unload(self._stoppa_start)
        self._entry.async_on_unload(self._stoppa_forsok)
        self._boka_forsok()
        # Fördröjd sparning går annars förlorad när integrationen laddas om.
        self._entry.async_on_unload(self._spara_nu)

    # ---------- Vad som behövs ----------

    @callback
    def notera(self, grupper: set[str]) -> None:
        """Tar emot varugrupperna på listan och hämtar det som saknas."""
        self._pa_listan = grupper
        if vanor.notera(self._vanor, grupper, dt_util.now()):
            self._spara_snart()
        self.async_hamta_snart()

    @callback
    def _vid_timme(self, _nu: datetime) -> None:
        self._borja()

    @callback
    def async_hamta_snart(self) -> None:
        self._stoppa_start()
        # En butik som redan hämtas tar själv med det som tillkommer.
        if not self._hass.is_running or not any(
                k.nyckel not in self._arbetar and self._saknas(k) for k in self.kallor):
            return

        @callback
        def _nu(_tid: datetime) -> None:
            self._avbryt_start = None
            self._borja()

        self._avbryt_start = async_call_later(self._hass, SAMLA, _nu)

    @callback
    def _boka_forsok(self) -> None:
        """Försöker igen så snart väntetiden efter ett fel är slut."""
        self._stoppa_forsok()
        nu = dt_util.utcnow()
        tider = [t for f in self._fel.values() if (t := datetime.fromisoformat(f["igen"])) > nu]
        if not tider:
            return

        @callback
        def _nu(_tid: datetime) -> None:
            self._avbryt_forsok = None
            self._boka_forsok()
            self._borja()

        self._avbryt_forsok = async_call_later(
            self._hass, (min(tider) - nu).total_seconds() + 1, _nu)

    @callback
    def _stoppa_forsok(self) -> None:
        if self._avbryt_forsok:
            self._avbryt_forsok()
            self._avbryt_forsok = None

    @callback
    def _stoppa_start(self) -> None:
        if self._avbryt_start:
            self._avbryt_start()
            self._avbryt_start = None

    def _grupper(self) -> list[str]:
        """Grupperna att ha priser för. Först de på listan, och bland dem de som saknar pris helt."""
        def har_pris(grupp: str) -> bool:
            return any(f"{k.nyckel}|{kat}" in self._kategorier
                       for k in self.kallor for kat in k.kategorier(grupp))

        ut = [*sorted(self._pa_listan, key=lambda g: (g in sortiment.GRUPPER and har_pris(g), g)),
              *sorted(vanor.vanliga(self._vanor) - self._pa_listan)]
        return [g for g in ut if g in sortiment.GRUPPER]

    def _saknas(self, kalla: Kalla) -> list:
        """Kategorier att hämta nu. Inga om butiken inte tar emot besök just nu."""
        nu = dt_util.now()
        if not butiker.far_hamtas(kalla.kedja, nu):
            return []  # timkontrollen hämtar när butiken tar emot besök igen
        if (fel := self._fel.get(kalla.nyckel)) and datetime.fromisoformat(fel["igen"]) > nu:
            return []
        return self._fattas(kalla) + self._forrad(kalla)

    def _forrad(self, kalla: Kalla) -> list:
        """Övriga kategorier hos kedjor med besökstider, så att nya rader får pris hela dygnet."""
        if kalla.kedja not in butiker.BESOKSTIDER:
            return []
        grans = dt_util.utcnow() - FORRAD_LIVSLANGD
        behovs = self._fattas(kalla)
        return [kat for kat in dict.fromkeys(k for g in sortiment.GRUPPER for k in kalla.kategorier(g))
                if kat not in behovs and not vanor.ar_farsk(
                    self._kategorier.get(f"{kalla.nyckel}|{kat}", {}).get("hamtad"), grans)]

    def _fattas(self, kalla: Kalla) -> list:
        """Kategorier utan färska priser: först de på listan, sedan de som brukar stå där."""
        grans = vanor.veckostart(dt_util.now(), HAMTA_TIMME)
        ut = []
        for grupp in self._grupper():
            for kat in kalla.kategorier(grupp):
                sparad = self._kategorier.get(f"{kalla.nyckel}|{kat}", {})
                if kat not in ut and not vanor.ar_farsk(sparad.get("hamtad"), grans):
                    ut.append(kat)
        return ut

    def pagar(self) -> bool:
        """Om priser för listan är på väg. Förrådet, och butiker som sagt ifrån, räknas inte."""
        nu = dt_util.now()
        return any(self._fattas(k) for k in self.kallor
                   if butiker.far_hamtas(k.kedja, nu) and k.nyckel not in self._fel)

    # ---------- Hämtning ----------

    @callback
    def _borja(self) -> None:
        nya = [k for k in self.kallor if k.nyckel not in self._arbetar and self._saknas(k)]
        for kalla in nya:
            self._arbetar.add(kalla.nyckel)
            self._entry.async_create_background_task(
                self._hass, self._async_arbeta(kalla), f"{DOMAIN} priser {kalla.butik}")
        if nya:
            self._vid_nytt()

    async def _async_arbeta(self, kalla: Kalla) -> None:
        """Hämtar en kategori i taget tills inget saknas. Avbryter hela butiken vid fel."""
        try:
            while self._saknas(kalla):
                try:
                    async with self._las[kalla.kedja]:
                        if not self._saknas(kalla):
                            break  # kedjan sa ifrån medan vi väntade på den andra butiken
                        await self._async_vanta_pa_tur(kalla.kedja)
                        # Listan eller butikens svar kan ha ändrats medan vi väntade på tur.
                        if not (saknas := self._saknas(kalla)):
                            break
                        kat = saknas[0]
                        varor = await self._async_hamta(kalla, kat)
                except Exception as fel:  # noqa: BLE001 - en trasig butik ska inte stoppa resten
                    self._notera_fel(kalla, fel)
                    break
                self._fel.pop(kalla.nyckel, None)
                for v in varor:
                    v["butik"] = kalla.butik
                nyckel = f"{kalla.nyckel}|{kat}"
                nu = dt_util.utcnow().isoformat()
                # Tomma fält sparas inte, det halverar filen.
                self._kategorier[nyckel] = {"hamtad": nu, "anvand": nu, "varor": [
                    {f: x for f, x in v.items() if x not in (None, "", False)} for v in varor]}
                self._index[nyckel] = await self._hass.async_add_executor_job(_indexera, varor)
                if _i_forradet(nyckel):
                    self._forrad_osparat = True
                    self._forradslager.async_delay_save(self._forradsdata, SPARA_FORRAD_SENAST)
                else:
                    self._spara_snart()
                if any(kat in kalla.kategorier(g) for g in self._grupper()):
                    self._vid_nytt()  # förrådet ändrar inget på listan
                await asyncio.sleep(MELLAN_KATEGORIER)
        finally:
            self._arbetar.discard(kalla.nyckel)
            if self._forrad_osparat and _i_forradet(kalla.nyckel):
                self._forradslager.async_delay_save(self._forradsdata, SPARA_EFTER)
            self._vid_nytt()

    async def _async_vanta_pa_tur(self, kedja: str) -> None:
        """Håller antalet anrop under kedjans gräns."""
        period = takt.period(self._takter, kedja)
        tider = self._anrop.setdefault(kedja, [])
        if period and len(tider) >= takt.ANTAL:
            await asyncio.sleep(max(0, min(period, tider[-takt.ANTAL] + period - time())))
        tider.append(time())
        del tider[:-takt.ANTAL]
        if period:
            self._spara_snart()

    @callback
    def _notera_fel(self, kalla: Kalla, fel: Exception) -> None:
        text = (str(fel).splitlines() or [""])[0] or type(fel).__name__
        antal = self._fel.get(kalla.nyckel, {}).get("antal", 0) + 1
        _LOGGER.warning("Kunde inte hämta priser från %s: %s", kalla.butik, text)
        nu = dt_util.utcnow()
        avvisad = isinstance(fel, butiker.Avvisad)
        if avvisad:
            takt.avvisat(self._takter, kalla.kedja, nu)
        # Säger webbplatsen ifrån gäller det alla kedjans butiker.
        for k in self.kallor:
            if k is kalla or (avvisad and k.kedja == kalla.kedja):
                self._fel[k.nyckel] = {
                    "text": text, "antal": antal, "igen": vanor.nasta_forsok(antal, nu)}
        self._boka_forsok()
        self._spara_snart()

    async def _async_hamta(self, kalla: Kalla, kat) -> list[dict]:
        idag = dt_util.now().date()
        if kalla.kedja == "coop":
            kort = await coop.hamta_kategori(
                async_get_clientsession(self._hass), self._webblasare, kat)
            return sortiment.tolka_coop(kort, idag)
        if kalla.kedja == "ica":
            await self._async_las_trad(kalla)
            if (id_ := self._trad[kalla.nyckel]["id"].get(kat)) is None:
                return []  # butiken har inte kategorin
        else:
            id_ = kat

        def _hamta() -> list[dict]:
            with sortiment.ny_session(kalla.kedja) as s:
                try:
                    if kalla.kedja == "ica":
                        return sortiment.hamta_ica(s, kalla.id, id_, idag)
                    if kalla.kedja == "willys":
                        return sortiment.hamta_willys(s, id_)
                    return sortiment.hamta_citygross(s, kalla.id, id_, idag)
                except requests.HTTPError as fel:
                    if fel.response is not None and fel.response.status_code == 404:
                        # Kategorin är borttagen. Läs om trädet nästa gång, men försök inte om nu.
                        _LOGGER.warning("%s har inte längre kategorin %s", kalla.butik, kat)
                        return []
                    raise

        varor = await self._hass.async_add_executor_job(_hamta)
        takt.godkant(self._takter, kalla.kedja, dt_util.utcnow())
        if not varor and kalla.kedja == "ica":
            self._trad.pop(kalla.nyckel, None)
        return varor

    async def _async_las_trad(self, kalla: Kalla) -> None:
        trad = self._trad.get(kalla.nyckel)
        if trad and vanor.ar_farsk(trad["hamtad"], dt_util.utcnow() - TRAD_LIVSLANGD):
            return

        await self._async_vanta_pa_tur(kalla.kedja)

        def _hamta() -> dict[str, str]:
            with sortiment.ny_session(kalla.kedja) as s:
                return sortiment.hamta_ica_trad(s, kalla.id)

        id_ = await self._hass.async_add_executor_job(_hamta)
        nu = dt_util.utcnow()
        takt.godkant(self._takter, kalla.kedja, nu)
        self._trad[kalla.nyckel] = {"id": id_, "hamtad": nu.isoformat()}

    # ---------- Sparning ----------

    def _data(self) -> dict:
        return {"trad": self._trad, "vanor": self._vanor, "fel": self._fel, "anrop": self._anrop,
                "takter": self._takter,
                "kategorier": {n: k for n, k in self._kategorier.items() if not _i_forradet(n)}}

    def _forradsdata(self) -> dict:
        self._forrad_osparat = False
        return {"kategorier": {n: k for n, k in self._kategorier.items() if _i_forradet(n)}}

    @callback
    def _spara_snart(self) -> None:
        self._lager.async_delay_save(self._data, SPARA_EFTER)

    async def _spara_nu(self) -> None:
        """Home Assistant väntar in sparningen innan integrationen laddas om eller tas bort."""
        await self._lager.async_save(self._data())
        if self._forrad_osparat:
            await self._forradslager.async_save(self._forradsdata())

    # ---------- Läsning ----------

    def poster(self, grupper: list[str]) -> list[dict]:
        """Alla hämtade varor i grupperna, från samtliga butiker."""
        nu = dt_util.utcnow().isoformat()
        nycklar = dict.fromkeys(f"{k.nyckel}|{kat}" for k in self.kallor for g in grupper
                                for kat in k.kategorier(g))
        ut = []
        for n in nycklar:
            if n in self._index:
                self._kategorier[n]["anvand"] = nu
                ut += self._index[n]
        return ut

    def vantar(self, grupper: list[str]) -> list[str]:
        """Butikerna som priser för grupperna är på väg från."""
        return [b for b, arbetar in self._utan_priser(grupper) if arbetar]

    def drojer(self, grupper: list[str]) -> list[str]:
        """Butikerna som inte tar emot fler besök just nu, så att priserna kommer senare."""
        return [b for b, arbetar in self._utan_priser(grupper) if not arbetar]

    def _utan_priser(self, grupper: list[str]) -> list[tuple[str, bool]]:
        return [(k.butik, k.nyckel in self._arbetar) for k in self.kallor if any(
            f"{k.nyckel}|{kat}" not in self._kategorier for g in grupper for kat in k.kategorier(g))]

    def _klart(self, kedja: str) -> str | None:
        """Ungefär när en kedja med begränsat antal anrop är färdig."""
        antal, period = takt.ANTAL, takt.period(self._takter, kedja)
        if not period:
            return None
        kvar = sum(len(self._saknas(k)) + (k.nyckel not in self._trad)
                   for k in self.kallor if k.kedja == kedja and k.nyckel in self._arbetar)
        nu = time()
        lediga = antal - sum(1 for t in self._anrop.get(kedja, []) if t + period > nu)
        omgangar = max(0, -(-(kvar - lediga) // antal))
        return (dt_util.utcnow() + timedelta(seconds=omgangar * period)).isoformat()

    def _nasta_forsok(self, kalla: Kalla) -> str | None:
        """När nästa försök görs: när väntetiden är slut, annars vid nästa timkontroll."""
        if not (fel := self._fel.get(kalla.nyckel)) or kalla.nyckel in self._arbetar:
            return None
        nu, tid = dt_util.utcnow(), datetime.fromisoformat(fel["igen"])
        if tid <= nu:
            tid = nu.replace(minute=self._minut, second=0, microsecond=0)
            if tid <= nu:
                tid += timedelta(hours=1)
        while not butiker.far_hamtas(kalla.kedja, tid):
            tid += timedelta(hours=1)
        return tid.isoformat()

    def status(self) -> list[dict]:
        ut = []
        for k in self.kallor:
            tider = [v["hamtad"] for n, v in self._kategorier.items() if n.startswith(f"{k.nyckel}|")]
            ut.append({"namn": k.butik, "kategorier": len(tider), "hamtad": max(tider, default=None),
                       "hamtar": k.nyckel in self._arbetar,
                       "kvar": len(self._fattas(k)),
                       "stangt": not butiker.far_hamtas(k.kedja, dt_util.utcnow()),
                       "av": len({kat for g in self._grupper() for kat in k.kategorier(g)}),
                       "klart": self._klart(k.kedja) if k.nyckel in self._arbetar else None,
                       "takt": round(takt.period(self._takter, k.kedja) / 60) or None,
                       "nytt_forsok": self._nasta_forsok(k),
                       "fel": self._fel.get(k.nyckel, {}).get("text")})
        return ut


def _indexera(varor: list[dict]) -> list[dict]:
    return [matchning.indexera(sortiment.utan_luckor(v)) for v in varor]
