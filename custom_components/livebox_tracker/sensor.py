"""Sensors: total GB and today's GB per tracked device."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfDataSize
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(hass, entry: ConfigEntry, async_add: AddEntitiesCallback) -> None:
    coordinator = entry.runtime_data

    entities: list[SensorEntity] = []
    for mac, device in coordinator.data.get("devices", {}).items():
        entities.extend(
            [
                LiveboxTotalSensor(coordinator, mac, device, "downloaded"),
                LiveboxTotalSensor(coordinator, mac, device, "uploaded"),
                LiveboxTotalSensor(coordinator, mac, device, "total"),
                LiveboxTodaySensor(coordinator, mac, device, "downloaded"),
                LiveboxTodaySensor(coordinator, mac, device, "uploaded"),
                LiveboxTodaySensor(coordinator, mac, device, "total"),
            ]
        )
    async_add(entities)


class _LiveboxSensorBase(CoordinatorEntity):
    def __init__(self, coordinator, mac: str, device: dict[str, Any]) -> None:
        super().__init__(coordinator)
        self._mac = mac
        self._device_name = device.get("name") or mac

    @property
    def _current(self) -> dict[str, Any]:
        return self.coordinator.data.get("devices", {}).get(self._mac, {})

    @property
    def _daily(self) -> dict[str, Any]:
        return self.coordinator.data.get("daily", {}).get(self._mac, {})

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._mac)},
            "name": f"Livebox {self._device_name}",
            "manufacturer": "Livebox Tracker",
            "model": "Network device",
        }


class LiveboxTotalSensor(_LiveboxSensorBase, SensorEntity):
    """Cumulative GB downloaded / uploaded / total since tracking began."""

    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = UnitOfDataSize.GIGABYTES
    _attr_icon = "mdi:download"  # overridden below per direction

    def __init__(self, coordinator, mac: str, device: dict[str, Any], direction: str) -> None:
        super().__init__(coordinator, mac, device)
        self._direction = direction
        if direction == "uploaded":
            self._attr_icon = "mdi:upload"
        elif direction == "total":
            self._attr_icon = "mdi:swap-vertical"

    @property
    def unique_id(self) -> str:
        return f"livebox_{self._mac}_gb_{self._direction}"

    @property
    def name(self) -> str:
        return f"{self._device_name} GB {self._direction}"

    @property
    def native_value(self) -> float | None:
        value = self._current.get(f"gb_{self._direction}")
        if value is None:
            return None
        return float(value)


class LiveboxTodaySensor(_LiveboxSensorBase, SensorEntity):
    """GB transferred today (resets at midnight, from the daily view)."""

    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfDataSize.GIGABYTES

    def __init__(self, coordinator, mac: str, device: dict[str, Any], direction: str) -> None:
        super().__init__(coordinator, mac, device)
        self._direction = direction
        self._attr_icon = {
            "uploaded": "mdi:upload",
            "total": "mdi:swap-vertical",
        }.get(direction, "mdi:download")

    @property
    def unique_id(self) -> str:
        return f"livebox_{self._mac}_gb_today_{self._direction}"

    @property
    def name(self) -> str:
        return f"{self._device_name} GB today {self._direction}"

    @property
    def native_value(self) -> float | None:
        value = self._daily.get(f"gb_{self._direction}")
        if value is None:
            return None
        return float(value)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "first_activity": self._daily.get("first_activity"),
            "last_activity": self._daily.get("last_activity"),
        }
