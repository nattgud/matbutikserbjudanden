"""Hämtar Coops erbjudanden med en fjärrstyrd Chromium.

Coops sida byggs med JavaScript. Playwright går inte att installera i Home Assistant,
så i stället styrs en separat webbläsare direkt över Chrome DevTools Protocol.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import itertools
import json
import logging
from urllib.parse import quote

import aiohttp
from yarl import URL

_LOGGER = logging.getLogger(__name__)

# Chromium svarar bara på anrop som säger sig gälla localhost eller en ip-adress.
_HUVUDEN = {"Host": "localhost"}

COOP_JS = """(() => {
  const t = e => e ? e.textContent.trim().replace(/\\s+/g, ' ') : '';
  const alla = [...document.querySelectorAll('main button')].map(t)
    .map(x => x.match(/^Alla \\((\\d+)\\)/)).find(Boolean);
  const kort = [...document.querySelectorAll('main [data-testid="product-card"]')].map(k => {
    const h = k.querySelector('h3');
    const info = h ? [...h.parentElement.children].slice(1) : [];
    const spann = info[0] ? [...info[0].querySelectorAll('span')].map(t) : [];
    const pris = [...k.querySelectorAll('p')].map(t)
      .find(x => /^(Medlemspris|Erbjudande|Pris|Medlemsrabatt|Rabatt)/.test(x)) || '';
    const extra = [...k.querySelectorAll('[aria-hidden="true"]')].map(t)
      .filter(x => /^(Jfr-pris|Max|Pant)/.test(x)).join(' ');
    return {namn: t(h), marke: spann[0] || '', storlek: spann.slice(1).join(' '),
            info: info.slice(1).map(t).join(' '), pris, extra};
  }).filter(x => x.namn);
  window.scrollBy(0, 2000);
  return {antal: alla ? +alla[1] : null, kort};
})()"""


# Coops e-handel har inget sortiment per butik här, utan ett för hemleverans i Kristianstad.
E_BUTIK = {"productionUnitId": "730400", "pickupPointId": None, "storeName": "Coop Online Syd",
           "deliveryMode": "homedelivery", "zipCode": "29131"}
SIDSTORLEK = 48
MAX_SIDOR = 6

KATEGORI_JS = """(() => {
  const t = e => e ? e.textContent.trim().replace(/\\s+/g, ' ') : '';
  const main = document.querySelector('main');
  if (!main) return null;
  let butik = null;
  try {
    const kaka = document.cookie.split('; ').find(c => c.startsWith('coop-storeContext='));
    butik = JSON.parse(atob(decodeURIComponent(kaka.slice(18)))).productionUnitId;
  } catch {}
  const antal = main.innerText.match(/(\\d+) varor/);
  const kort = [...main.querySelectorAll('[data-testid="product-card"]')].map(k => {
    const etikett = (k.querySelector('a[aria-label]') || k).getAttribute('aria-label') || '';
    const namn = [...k.querySelectorAll('div[aria-hidden="true"]')]
      .find(d => !d.children.length && t(d) && etikett.startsWith(t(d)));
    const spann = namn && namn.nextElementSibling
      ? [...namn.nextElementSibling.querySelectorAll('span')].map(t) : [];
    return {namn: t(namn), marke: spann[0] || '', storlek: spann.slice(1).join(' '), etikett};
  }).filter(x => x.namn);
  return {butik, antal: antal ? +antal[1] : null, kort,
          sida: +(new URLSearchParams(location.search).get('page') || 1)};
})()"""


async def _ws_adress(session: aiohttp.ClientSession, adress: str) -> str:
    """Tar reda på webbläsarens WebSocket-adress."""
    bas = URL(adress if "://" in adress else f"http://{adress}")
    if bas.scheme in ("ws", "wss"):
        return str(bas)
    async with session.get(bas / "json/version", headers=_HUVUDEN,
                           timeout=aiohttp.ClientTimeout(total=10)) as svar:
        svar.raise_for_status()
        ws = URL((await svar.json(content_type=None))["webSocketDebuggerUrl"])
    return str(ws.with_scheme("wss" if bas.scheme == "https" else "ws")
               .with_host(bas.host).with_port(bas.port))


async def testa(session: aiohttp.ClientSession, adress: str) -> None:
    """Kastar ett fel om webbläsaren inte går att nå."""
    async with asyncio.timeout(15):
        ws_adress = await _ws_adress(session, adress)
        async with session.ws_connect(ws_adress, headers=_HUVUDEN) as ws:
            await _Cdp(ws).anropa("Browser.getVersion")


class _Cdp:
    """Minimal klient: ett anrop i taget, händelser ignoreras."""

    def __init__(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        self._ws = ws
        self._id = itertools.count(1)
        self.session_id: str | None = None

    async def anropa(self, metod: str, **parametrar):
        nr = next(self._id)
        meddelande = {"id": nr, "method": metod, "params": parametrar}
        if self.session_id:
            meddelande["sessionId"] = self.session_id
        await self._ws.send_json(meddelande)
        async with asyncio.timeout(30):
            while True:
                svar = await self._ws.receive()
                if svar.type is not aiohttp.WSMsgType.TEXT:
                    raise RuntimeError("anslutningen till webbläsaren bröts")
                data = svar.json()
                if data.get("id") != nr:
                    continue
                if "error" in data:
                    raise RuntimeError(f"webbläsaren: {data['error'].get('message')}")
                return data["result"]


@asynccontextmanager
async def _flik(session: aiohttp.ClientSession, adress: str) -> AsyncIterator[_Cdp]:
    """Öppnar en tom flik i ett eget inkognitofönster."""
    async with session.ws_connect(await _ws_adress(session, adress), headers=_HUVUDEN,
                                  max_msg_size=0) as ws:
        cdp = _Cdp(ws)
        # Fönstret försvinner även om anslutningen bryts.
        fonster = (await cdp.anropa("Target.createBrowserContext",
                                    disposeOnDetach=True))["browserContextId"]
        flik = (await cdp.anropa("Target.createTarget", url="about:blank",
                                 browserContextId=fonster))["targetId"]
        cdp.session_id = (await cdp.anropa("Target.attachToTarget", targetId=flik,
                                           flatten=True))["sessionId"]
        await cdp.anropa("Emulation.setDeviceMetricsOverride", width=1280, height=1000,
                         deviceScaleFactor=1, mobile=False)
        yield cdp


async def _oppna(cdp: _Cdp, url: str) -> None:
    svar = await cdp.anropa("Page.navigate", url=url)
    if svar.get("errorText"):
        raise RuntimeError(f"kunde inte öppna Coops sida: {svar['errorText']}")


async def _las(cdp: _Cdp, js: str):
    svar = await cdp.anropa("Runtime.evaluate", expression=js, returnByValue=True)
    return svar["result"].get("value")


async def hamta_kort(session: aiohttp.ClientSession, adress: str, id_: str) -> list[dict]:
    """Läser alla erbjudandekort på en Coop-butiks sida."""
    async with _flik(session, adress) as cdp:
        await _oppna(cdp, f"https://www.coop.se/butiker-erbjudanden/{id_}/")
        kort: list[dict] = []
        antal, stabil = None, 0
        for _ in range(150):  # skrolla tills inga fler erbjudanden laddas
            await asyncio.sleep(0.4)
            data = await _las(cdp, COOP_JS)
            if not data:  # sidan håller på att bytas
                continue
            stabil = stabil + 1 if kort and len(data["kort"]) == len(kort) else 0
            kort, antal = data["kort"], data["antal"]
            if stabil >= 8:
                break
    if antal and len(kort) < antal:
        _LOGGER.warning("Coop %s anger %s erbjudanden, läste %s", id_, antal, len(kort))
    return kort


async def hamta_kategori(session: aiohttp.ClientSession, adress: str, kategori: str) -> list[dict]:
    """Läser varorna i en kategori, med priserna för hemleverans i Kristianstad."""
    butik = base64.b64encode(json.dumps(E_BUTIK).encode()).decode()
    ut: list[dict] = []
    async with _flik(session, adress) as cdp:
        await cdp.anropa("Network.enable")
        # Bilder och typsnitt behövs inte, så de laddas aldrig ner.
        await cdp.anropa("Network.setBlockedURLs", urls=[
            "*res.cloudinary.com*", "*.png*", "*.jpg*", "*.webp*", "*.mp4*", "*.woff*"])
        await cdp.anropa("Network.setCookie", name="coop-storeContext", value=quote(butik),
                         domain="www.coop.se", path="/", secure=True)
        for sida in range(1, MAX_SIDOR + 1):
            url = f"https://www.coop.se/handla/varor/{kategori}/"
            await asyncio.sleep(2 if sida > 1 else 0)
            await _oppna(cdp, url + (f"?page={sida}" if sida > 1 else ""))
            forra, data = -1, None
            for _ in range(60):
                await asyncio.sleep(0.5)
                data = await _las(cdp, KATEGORI_JS)
                if data and data["kort"] and data["antal"] and data["sida"] == sida:
                    if len(data["kort"]) == forra:
                        break
                    forra = len(data["kort"])
            else:
                raise RuntimeError(f"Coops kategori {kategori} visade inga varor")
            if data["butik"] != E_BUTIK["productionUnitId"]:
                raise RuntimeError("Coop visade priser för en annan ort")
            ut += data["kort"]
            if sida * SIDSTORLEK >= data["antal"]:
                break
    return ut
