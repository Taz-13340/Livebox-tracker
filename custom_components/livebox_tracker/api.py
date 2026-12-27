"""Support class for reading the Livebox tracker views from Supabase."""
from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DEVICES_TABLE, DAILY_TABLE, REQUEST_TIMEOUT


class SupabaseReader:
    """Minimal REST reader for the Supabase views (no extra dependencies)."""

    def __init__(self, hass: HomeAssistant, url: str, key: str) -> None:
        self._hass = hass
        self._base = url.rstrip("/")
        self._key = key
        self._session = async_get_clientsession(hass)

    async def _select(self, table: str, query: str) -> list[dict[str, Any]]:
        url = f"{self._base}/rest/v1/{table}?{query}"
        headers = {
            "apikey": self._key,
            "Authorization": f"Bearer {self._key}",
            "Accept": "application/json",
        }
        response = await self._session.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
        if response.status != 200:
            text = await response.text()
            raise ConnectionError(f"Supabase query failed ({response.status}): {text[:200]}")
        data = await response.json(content=None)
        if not isinstance(data, list):
            raise ConnectionError("Unexpected response from Supabase")
        return data

    async def async_get_devices(self) -> list[dict[str, Any]]:
        return await self._select(
            DEVICES_TABLE,
            "select=mac,name,connected,ip_address,connection_type,"
            "gb_downloaded,gb_uploaded,gb_total,last_seen_epoch&order=mac.asc",
        )

    async def async_get_daily(self) -> list[dict[str, Any]]:
        return await self._select(
            DAILY_TABLE,
            "select=mac,name,day,gb_downloaded,gb_uploaded,gb_total,"
            "first_activity,last_activity&order=day.desc&limit=1000",
        )
