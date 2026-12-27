"""Data update coordinator for the Livebox Tracker integration."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SupabaseReader
from .const import UPDATE_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)


class LiveboxTrackerCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll Supabase for device presence and daily traffic."""

    def __init__(self, hass: HomeAssistant, reader: SupabaseReader) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="Livebox Tracker",
            update_interval=timedelta(seconds=UPDATE_INTERVAL_SECONDS),
        )
        self._reader = reader

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            devices = await self._reader.async_get_devices()
            daily = await self._reader.async_get_daily()
        except Exception as err:
            raise UpdateFailed(f"Supabase query failed: {err}") from err

        daily_by_mac: dict[str, dict[str, Any]] = {}
        for row in daily:
            mac = row.get("mac")
            # Rows are ordered day DESC; keep the newest row per device
            if mac and mac not in daily_by_mac:
                daily_by_mac[mac] = row

        return {
            "devices": {d["mac"]: d for d in devices if d.get("mac")},
            "daily": daily_by_mac,
        }
