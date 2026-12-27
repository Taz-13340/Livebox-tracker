"""The Livebox Tracker integration."""
from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SupabaseReader
from .const import CONF_SUPABASE_KEY, CONF_SUPABASE_URL, DOMAIN
from .coordinator import LiveboxTrackerCoordinator

PLATFORMS = ["sensor", "binary_sensor"]


async def async_setup_entry(hass: HomeAssistant, entry) -> bool:
    hass.data.setdefault(DOMAIN, {})

    reader = SupabaseReader(
        hass, entry.data[CONF_SUPABASE_URL], entry.data[CONF_SUPABASE_KEY]
    )
    coordinator = LiveboxTrackerCoordinator(hass, reader)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unloaded


async def async_reload_entry(hass: HomeAssistant, entry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
