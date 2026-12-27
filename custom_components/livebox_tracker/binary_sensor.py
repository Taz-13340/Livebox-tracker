"""Binary sensors: presence per tracked device."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(hass, entry: ConfigEntry, async_add: AddEntitiesCallback) -> None:
    coordinator = entry.runtime_data

    def _create_entities() -> list[BinarySensorEntity]:
        return [
            LiveboxPresenceBinarySensor(coordinator, mac, device)
            for mac, device in coordinator.data.get("devices", {}).items()
        ]

    entities = await coordinator.hass.async_add_executor_job(_create_entities)
    async_add(entities)


class _LiveboxEntityBase(CoordinatorEntity):
    """Shared behaviour for all Livebox Tracker entities."""

    def __init__(self, coordinator, mac: str, device: dict[str, Any]) -> None:
        super().__init__(coordinator)
        self._mac = mac
        self._device_name = device.get("name") or mac

    @property
    def _current(self) -> dict[str, Any]:
        return self.coordinator.data.get("devices", {}).get(self._mac, {})

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._mac)},
            "name": f"Livebox {self._device_name}",
            "manufacturer": "Livebox Tracker",
            "model": "Network device",
        }


class LiveboxPresenceBinarySensor(_LiveboxEntityBase, BinarySensorEntity):
    """On when the device is currently connected to the Livebox."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def unique_id(self) -> str:
        return f"livebox_{self._mac}_presence"

    @property
    def name(self) -> str:
        return f"{self._device_name} presence"

    @property
    def is_on(self) -> bool | None:
        return bool(self._current.get("connected"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        current = self._current
        return {
            "mac": self._mac,
            "ip_address": current.get("ip_address"),
            "connection_type": current.get("connection_type"),
            "last_seen_epoch": current.get("last_seen_epoch"),
        }
