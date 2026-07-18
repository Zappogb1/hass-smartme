"""Interfaces with the smart-me switch (relay on/off)."""

import logging

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SmartmeCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
):
    """Set up the switch."""
    coordinator: SmartmeCoordinator = hass.data[DOMAIN][
        config_entry.entry_id
    ].coordinator

    if "SwitchOn" not in coordinator.data.device_data:
        # Device without a relay/switch (e.g. a pure meter)
        return

    async_add_entities([
        SmartmeSwitch(coordinator, DeviceInfo(
            identifiers={(DOMAIN, coordinator.deviceid)}
        )),
    ])


class SmartmeSwitch(CoordinatorEntity, SwitchEntity):

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "switch"
    _attr_device_class = SwitchDeviceClass.OUTLET

    def __init__(self, coordinator: SmartmeCoordinator, deviceinfo: DeviceInfo) -> None:
        super().__init__(coordinator)
        self.device_info = deviceinfo
        self.unique_id = f"{coordinator.deviceid}-SwitchOn"

    @callback
    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.device_data.get("SwitchOn"))

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.api.setSwitchState(True)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.api.setSwitchState(False)
        await self.coordinator.async_request_refresh()
