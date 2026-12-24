"""Base entity: one device per blind, 'Connected via' the ESPHome controller.

Entities are keyed by the blind's permanent uid, not its radio ID (alias), so a re-pair that gives the motor a
new radio ID keeps the same HA device, entity IDs, history and Matter tile.
"""
from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import signal_update
from .hub import BlindState, DooyaHub


class DooyaBlindEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: DooyaHub, uid: str, key: str) -> None:
        self.hub = hub
        self.uid = uid
        self._attr_unique_id = f"{hub.node}_{uid}_{key}"
        blind = hub.by_uid(uid)
        alias = blind.alias if blind else uid
        self._attr_device_info = DeviceInfo(
            identifiers={hub.device_identifier(uid)},
            name=f"Blind {alias}",
            manufacturer="Dooya",
            model=blind.model if blind else None,
            serial_number=alias,
        )

    @property
    def blind(self) -> BlindState | None:
        return self.hub.by_uid(self.uid)

    @property
    def alias(self) -> str:
        """Current radio ID (changes on a re-pair)."""
        b = self.blind
        return b.alias if b else self.uid

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, signal_update(self.hub.entry.entry_id, self.uid), self._updated
            )
        )
        # Link the blind to the controller it uses now ("Connected via Dooya Controller 1").
        blind = self.blind
        ctrl = self.hub.controller_device_id(blind.primary if blind else None)
        if self.registry_entry and self.registry_entry.device_id:
            dev_reg = dr.async_get(self.hass)
            device = dev_reg.async_get(self.registry_entry.device_id)
            if device and ctrl and device.via_device_id != ctrl:
                dev_reg.async_update_device(device.id, via_device_id=ctrl)
            # The model may have been read before the device existed.
            if device and blind and blind.model and device.model != blind.model:
                dev_reg.async_update_device(device.id, model=blind.model)

    @callback
    def _updated(self) -> None:
        self.async_write_ha_state()
