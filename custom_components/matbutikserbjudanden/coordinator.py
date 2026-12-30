"""Hämtar, sparar och matchar erbjudandena."""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_state_report_event,
    async_track_time_change,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import beskrivning, butiker, coop, markning, matchning, notis, notistext, sortiment, vanor
from .const import (
    BUTIKER,
    CONF_BESKRIVNINGAR,
    CONF_BUTIKER,
    CONF_LISTA,
    CONF_NOTIS,
    CONF_WEBBLASARE,
    DOMAIN,
    HAMTA_TIMME,
)
from .priser import Priser

_LOGGER = logging.getLogger(__name__)

SIGNAL_UPPDATERAD = f"{DOMAIN}_uppdaterad"
NYTT_FORSOK = timedelta(hours=1)
MAX_FORSOK = 3
NOTIS_SENAST = timedelta(hours=4)  # så länge väntar notisen på priserna
MAX_VAROR = 150  # så många varor att välja bland för en rad

type ErbjudandenEntry = ConfigEntry[Erbjudanden]


def butiks_id(kedja: str, id_: str) -> str:
    return f"{kedja}:{id_}"


def lager(hass: HomeAssistant) -> Store:
    return Store(hass, 1, DOMAIN)


def vallager(hass: HomeAssistant) -> Store:
    return Store(hass, 1, f"{DOMAIN}_val")


class Erbjudanden(DataUpdateCoordinator[dict]):
    """Håller veckans erbjudanden och deras matchning mot inköpslistan."""

    config_entry: ErbjudandenEntry

    def __init__(self, hass: HomeAssistant, entry: ErbjudandenEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN)
        self.lista: str = entry.options[CONF_LISTA]
        self._skriver: bool = entry.options.get(CONF_BESKRIVNINGAR, True)
        self._skrivlas = asyncio.Lock()
        self._notis_till: list[str] = entry.options.get(CONF_NOTIS) or []
        self._nya: dict[str, int] = {}  # butik -> nya erbjudanden sedan förra notisen
        self._avbryt_notis: CALLBACK_TYPE | None = None
        self._skrivfel: str | None = None
        self._vallager = vallager(hass)
        self._valda: dict[str, dict] = {}  # rad -> varan som användaren har valt
        self._webblasare: str = entry.options.get(CONF_WEBBLASARE, "")
        valda = set(entry.options[CONF_BUTIKER])
        self._butiker = [b for b in BUTIKER if butiks_id(b[1], b[2]) in valda]
        self._lager = lager(hass)
        # butiks-id -> {"hamtad": iso-tid | None, "fel": text | None, "erbjudanden": [...]}
        self._sparat: dict[str, dict] = {}
        self._index: list[dict] = []
        self._rader: list[str] = []
        self._version = 0
        self._jamforelse: dict = {"rader": [], "lista": sortiment.summera([], [])}
        self._hamtar = False
        self._avbryt_nytt_forsok: CALLBACK_TYPE | None = None
        self._nytt_forsok: datetime | None = None
        self.priser = Priser(hass, entry, self._butiker, self._webblasare, self._vid_nya_priser)
        self._rakna_om_snart = Debouncer(
            hass, _LOGGER, cooldown=1, immediate=False, function=self.async_rakna_om)

    # ---------- Start och schema ----------

    async def async_starta(self) -> None:
        """Läser sparade erbjudanden och startar schemat."""
        sparat = await self._lager.async_load() or {}
        self._sparat = {i: sparat[i] for _, k, b in self._butiker
                        if (i := butiks_id(k, b)) in sparat}
        self._valda = await self._vallager.async_load() or {}
        self._bygg_index()
        await self.priser.async_starta()
        await self.async_rakna_om()

        rensa = self.config_entry.async_on_unload
        rensa(async_track_time_change(
            self.hass, self._vid_schema, hour=HAMTA_TIMME, minute=0, second=0))
        # Vid midnatt försvinner utgångna erbjudanden och nya börjar gälla.
        rensa(async_track_time_change(
            self.hass, self._vid_listandring, hour=0, minute=0, second=5))
        rensa(async_track_state_change_event(self.hass, self.lista, self._vid_listandring))
        # En omdöpt rad ändrar inte listans antal, bara att tillståndet rapporteras igen.
        rensa(async_track_state_report_event(self.hass, self.lista, self._vid_listandring))
        rensa(self._rakna_om_snart.async_shutdown)
        rensa(self._stoppa_nytt_forsok)
        rensa(self._stoppa_notis)
        rensa(async_at_started(self.hass, self._vid_start))

    @callback
    def _vid_schema(self, _nu: datetime) -> None:
        if gamla := self._inaktuella():
            self.async_borja_hamta(gamla)

    @callback
    def _vid_start(self, _hass: HomeAssistant) -> None:
        """Tar igen en missad hämtning, till exempel om servern var avstängd."""
        self._rakna_om_snart.async_schedule_call()
        if saknas := self._inaktuella():
            self.async_borja_hamta(saknas)

    @callback
    def _vid_listandring(self, _handelse) -> None:
        self._rakna_om_snart.async_schedule_call()

    @callback
    def _vid_nya_priser(self) -> None:
        self._rakna_om_snart.async_schedule_call()

    def _inaktuella(self) -> set[str]:
        """Butikerna vars erbjudanden behöver hämtas nu."""
        nu = dt_util.now()
        return {n for _, kedja, id_ in self._butiker if vanor.erbjudanden_gamla(
            self._sparat.get(n := butiks_id(kedja, id_), {}), nu, HAMTA_TIMME)}

    # ---------- Hämtning ----------

    @callback
    def async_borja_hamta(self, bara: set[str] | None = None, forsok: int = 1) -> None:
        """Hämtar i bakgrunden. Gör inget om en hämtning redan pågår."""
        if self._hamtar:
            return
        self._hamtar = True
        self._stoppa_nytt_forsok()
        self.config_entry.async_create_background_task(
            self.hass, self._async_hamta(bara, forsok), f"{DOMAIN} hämtning")

    @callback
    def _stoppa_nytt_forsok(self) -> None:
        if self._avbryt_nytt_forsok:
            self._avbryt_nytt_forsok()
            self._avbryt_nytt_forsok = None
        self._nytt_forsok = None

    async def _async_hamta(self, bara: set[str] | None, forsok: int) -> None:
        self._publicera()
        kedjor: dict[str, list] = {}
        for butik in self._butiker:
            if bara is None or butiks_id(butik[1], butik[2]) in bara:
                kedjor.setdefault(butik[1], []).append(butik)
        try:
            # Kedjorna hämtas samtidigt, men butiker på samma webbplats en i taget.
            resultat = await asyncio.gather(*(self._async_hamta_kedja(b) for b in kedjor.values()))
        finally:
            self._hamtar = False
        misslyckade = set().union(*resultat)
        if misslyckade and forsok < MAX_FORSOK:
            @callback
            def _forsok_igen(_nu: datetime) -> None:
                self._avbryt_nytt_forsok = self._nytt_forsok = None
                self.async_borja_hamta(misslyckade, forsok + 1)

            self._avbryt_nytt_forsok = async_call_later(self.hass, NYTT_FORSOK, _forsok_igen)
            self._nytt_forsok = dt_util.utcnow() + NYTT_FORSOK
        await self._lager.async_save(self._sparat)
        self._bygg_index()
        await self.async_rakna_om()

    # ---------- Notis ----------

    @callback
    def _stoppa_notis(self) -> None:
        if self._avbryt_notis:
            self._avbryt_notis()
            self._avbryt_notis = None

    @callback
    def _notera_nya(self, butik: str, antal: int) -> None:
        if not antal or not self._notis_till:
            return
        self._nya[butik] = self._nya.get(butik, 0) + antal
        if not self._avbryt_notis:
            self._avbryt_notis = async_call_later(self.hass, NOTIS_SENAST, self._skicka_notis)

    @callback
    def _notis_om_klart(self) -> None:
        """En enda notis, när både erbjudandena och listans priser är hämtade."""
        if self._nya and not (self._hamtar or self._nytt_forsok or self.priser.pagar()):
            self._skicka_notis()

    @callback
    def _skicka_notis(self, _nu: datetime | None = None) -> None:
        self._stoppa_notis()
        text, self._nya = notistext.text(self._nya, self.data), {}
        self.config_entry.async_create_background_task(
            self.hass, notis.async_skicka(self.hass, self._notis_till, text), f"{DOMAIN} notis")

    async def _async_hamta_kedja(self, valda: list) -> set[str]:
        misslyckade = set()
        for namn, kedja, id_ in valda:
            nyckel = butiks_id(kedja, id_)
            if not butiker.far_hamtas(kedja, dt_util.utcnow()):
                continue  # tas vid nästa schemalagda hämtning
            try:
                if kedja == "coop":
                    kort = await coop.hamta_kort(
                        async_get_clientsession(self.hass), self._webblasare, id_)
                    rader = butiker.tolka_coop(kort, dt_util.now().date())
                else:
                    rader = await self.hass.async_add_executor_job(butiker.hamta_butik, kedja, id_)
                if not rader:
                    raise ValueError("inga erbjudanden hittades")
            except Exception as fel:  # noqa: BLE001 - en trasig butik ska inte stoppa resten
                text = (str(fel).splitlines() or [""])[0]
                _LOGGER.warning("Kunde inte hämta %s: %s: %s", namn, type(fel).__name__, text)
                misslyckade.add(nyckel)
                # Gamla erbjudanden ligger kvar tills de går ut.
                self._sparat.setdefault(nyckel, {"hamtad": None, "erbjudanden": []})["fel"] = (
                    text or type(fel).__name__)
                continue
            for r in rader:
                r["butik"] = namn
            tidigare = self._sparat.get(nyckel, {})
            gamla, nu = tidigare.get("erbjudanden", []), dt_util.utcnow().isoformat()
            forra, idag = tidigare.get("hamtad"), dt_util.now().date()
            # Nästa veckas erbjudanden kan ha sparats förra gången. De är nya först när de börjar gälla.
            gallde = vanor.galler(
                gamla, dt_util.as_local(datetime.fromisoformat(forra)).date()) if forra else []
            galler = vanor.galler(rader, idag)
            bytt = nu if vanor.har_bytt(gallde, galler) else tidigare.get("bytt") or forra
            self._notera_nya(namn, vanor.antal_nya(gallde, galler))
            rader = matchning.sla_ihop(gamla, rader, idag)
            self._sparat[nyckel] = {
                "hamtad": nu, "bytt": bytt, "fel": None, "erbjudanden": rader}
        return misslyckade

    # ---------- Matchning och sökning ----------

    def _bygg_index(self) -> None:
        self._index = [matchning.indexera(e) for b in self._sparat.values()
                       for e in b["erbjudanden"]]
        self._version += 1

    def _aktuella(self) -> list[dict]:
        return matchning.aktuella(self._index, dt_util.now().date())

    async def _async_las_lista(self) -> list[str] | None:
        """Raderna som inte är avbockade. None om listan inte går att läsa just nu."""
        tillstand = self.hass.states.get(self.lista)
        if tillstand is None or tillstand.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        try:
            svar = await self.hass.services.async_call(
                "todo", "get_items", {"status": ["needs_action"]},
                target={"entity_id": self.lista}, blocking=True, return_response=True)
        except HomeAssistantError as fel:
            _LOGGER.warning("Kunde inte läsa %s: %s", self.lista, fel)
            return None
        return [r["summary"] for r in svar.get(self.lista, {}).get("items", []) if r.get("summary")]

    async def async_rakna_om(self) -> None:
        """Matchar om inköpslistan."""
        rader = await self._async_las_lista()
        if rader is not None:
            self._rader = rader
            if borta := self._valda.keys() - set(rader):
                self._valda = {r: v for r, v in self._valda.items() if r not in borta}
                await self._vallager.async_save(self._valda)
        lasta, aktuella, valda = self._rader, self._aktuella(), dict(self._valda)
        idag = dt_util.now().date()

        def _rakna() -> tuple[list[dict], dict]:
            matchade = matchning.matcha(lasta, aktuella)
            jamforelse = sortiment.jamfor(
                lasta, lambda g: matchning.aktuella(self.priser.poster(g), idag),
                [r["traffar"] for r in matchade], [k.butik for k in self.priser.kallor],
                lambda text: matchning.matcha([text], aktuella)[0])
            for m, r in zip(matchade, jamforelse["rader"], strict=True):
                if enklare := r.pop("enklare", None):
                    m.update(traffar=enklare["traffar"], mojliga=enklare["mojliga"])
                r["vald"] = vald = valda.get(r["rad"])
                r["valt"] = vald and sortiment.hitta_vald(vald, [
                    *m["traffar"], *m["mojliga"],
                    *(p["erbjudande"] for p in matchning.aktuella(self.priser.poster(r["grupper"]), idag))])
            return matchade, jamforelse

        matchade, self._jamforelse = await self.hass.async_add_executor_job(_rakna)
        self.priser.notera({g for r in self._jamforelse["rader"] for g in r["grupper"]})
        self._publicera(matchade, rader is not None)
        self._notis_om_klart()
        if rader is not None and not self._skrivlas.locked():
            # I bakgrunden, eftersom listor i molnet kan vara långsamma.
            self.config_entry.async_create_background_task(
                self.hass, self._async_skriv_beskrivningar(), f"{DOMAIN} beskrivningar")

    async def _async_skriv_beskrivningar(self) -> None:
        async with self._skrivlas:
            skrivet = None
            while skrivet is not self._jamforelse:  # den kan ha räknats om medan vi skrev
                skrivet = self._jamforelse
                texter = {
                    r["rad"]: beskrivning.text(r["butiker"], butiker.kr, r["valt"], "forenklad" in r)
                    for r in skrivet["rader"]
                    # Medan priserna hämtas får en tidigare text stå kvar.
                    if r["butiker"] or r["valt"] or not self.priser.vantar(r["grupper"])}
                fel = await markning.async_skriv(
                    self.hass, self.lista, texter if self._skriver else None)
                if fel != self._skrivfel:
                    self._skrivfel = fel
                    if fel:
                        _LOGGER.warning("Kunde inte skriva beskrivningar i %s: %s", self.lista, fel)
                    self._publicera()

    async def async_valj(self, rad: str, vara: dict | None) -> None:
        """Bestämmer vilken vara som gäller för raden. None tar bort valet."""
        if vara is None:
            self._valda.pop(rad, None)
        else:
            self._valda[rad] = sortiment.identitet(vara)
        await self._vallager.async_save(self._valda)
        await self.async_rakna_om()

    async def async_varor(self, rad: str) -> list[dict]:
        """Alla varor som går att välja för raden."""
        idag, aktuella = dt_util.now().date(), self._aktuella()
        text = next((r["forenklad"] for r in self._jamforelse["rader"]
                     if r["rad"] == rad and "forenklad" in r), rad)

        def _varor() -> list[dict]:
            grupper = sortiment.grupper_for(rad) or sortiment.grupper_for(text)
            poster = matchning.aktuella(self.priser.poster(grupper), idag)
            return sortiment.varor_for(text, poster, matchning.matcha([text], aktuella)[0]["traffar"])

        return (await self.hass.async_add_executor_job(_varor))[:MAX_VAROR]

    @callback
    def _publicera(self, rader: list[dict] | None = None, lista_ok: bool | None = None) -> None:
        tidigare = self.data or {"rader": [], "lista_ok": False}
        lista = self.hass.states.get(self.lista)
        aktuella = self._aktuella()
        antal = Counter(p["erbjudande"]["butik"] for p in aktuella)
        status, inaktuella = [], self._inaktuella()
        nytt_forsok = self._nytt_forsok or (
            vanor.senaste_tillfalle(dt_util.now(), HAMTA_TIMME) + timedelta(days=1))
        for namn, kedja, id_ in self._butiker:
            b = self._sparat.get(butiks_id(kedja, id_), {})
            status.append({"namn": namn, "hamtad": b.get("hamtad"), "fel": b.get("fel"),
                           "nytt_forsok": nytt_forsok.isoformat() if b.get("fel") else None,
                           "antal": antal[namn],
                           "vantar": not butiker.far_hamtas(kedja, dt_util.utcnow())
                           and butiks_id(kedja, id_) in inaktuella})
        self.async_set_updated_data({
            "rader": tidigare["rader"] if rader is None else rader,
            "jamforelse": {
                "rader": [r | {"hamtar": self.priser.vantar(r["grupper"]),
                               "drojer": self.priser.drojer(r["grupper"])}
                          for r in self._jamforelse["rader"]],
                "lista": self._jamforelse["lista"],
                "kallor": self.priser.status(),
            },
            "beskrivningar": {
                "pa": self._skriver, "stods": markning.har_beskrivningar(self.hass, self.lista),
                "fel": self._skrivfel},
            "lista": self.lista,
            "lista_namn": lista.name if lista else self.lista,
            "lista_ok": tidigare["lista_ok"] if lista_ok is None else lista_ok,
            "butiker": status,
            "antal": len(aktuella),
            "senast": max((b["hamtad"] for b in status if b["hamtad"]), default=None),
            "hamtar": self._hamtar,
            # Ändras även vid midnatt, så att panelen läser om erbjudandena.
            "version": f"{dt_util.now().date()}/{self._version}",
        })
        async_dispatcher_send(self.hass, SIGNAL_UPPDATERAD)

    def alla(self) -> list[dict]:
        """Alla aktuella erbjudanden, med söktext för panelen."""
        return [{**p["erbjudande"], **{k: p[k] for k in ("sok", "sok_kategori", "sok_stam")}}
                for p in self._aktuella()]

    def sok(self, **villkor) -> list[dict]:
        return matchning.sok(self._aktuella(), **villkor)
