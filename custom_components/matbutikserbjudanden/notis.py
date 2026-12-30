"""Notisen till mobilen när erbjudanden och priser har uppdaterats."""

from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .notistext import RUBRIK

_LOGGER = logging.getLogger(__name__)


def _tjanst(hass: HomeAssistant, enhet: str) -> str | None:
    """Notistjänsten för en enhet med Home Assistant-appen."""
    if "mobile_app" not in hass.config.components:
        return None
    from homeassistant.components.mobile_app.util import (  # noqa: PLC0415 - finns inte alltid
        get_notify_service,
        webhook_id_from_device_id,
    )

    webhook = webhook_id_from_device_id(hass, enhet)
    return get_notify_service(hass, webhook) if webhook else None


async def async_skicka(hass: HomeAssistant, enheter: list[str], text: str) -> None:
    """Skickar notisen. En enhet som inte går att nå stoppar inte de andra."""
    for enhet in enheter:
        if not (tjanst := _tjanst(hass, enhet)):
            _LOGGER.warning("Enheten %s kan inte ta emot notiser", enhet)
            continue
        try:
            await hass.services.async_call("notify", tjanst, {
                "title": RUBRIK, "message": text,
                # Ett tryck öppnar panelen: url för iPhone, clickAction för Android.
                "data": {"url": f"/{DOMAIN}", "clickAction": f"/{DOMAIN}", "tag": DOMAIN},
            }, blocking=True)
        except HomeAssistantError as fel:
            _LOGGER.warning("Kunde inte skicka notis med %s: %s", tjanst, fel)
