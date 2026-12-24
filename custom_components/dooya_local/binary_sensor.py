"""Problem sensors, raised by the radio board's error replies (see ALERT_CODES in const.py).

Per blind: obstacle, power, motor fault, stops short (the motor's own faults).
On the controller: pairing mismatch. Enp comes from the radio board ("this alias is not in my pairing table"),
so it is a controller / radio board sync fault, not a blind fault: one sensor lists every affected blind.
"""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import ANY_BLIND, CODE_TEXT, short_name, signal_new_blind, signal_update
from .entity import DooyaBlindEntity

ALERTS = {
    # kind: icon
    "obstacle": "mdi:alert-octagon-outline",
    "power": "mdi:power-plug-off-outline",
    "motor_fault": "mdi:engine-off-outline",
    "stops_short": "mdi:arrow-collapse-vertical",
    "battery_low": "mdi:battery-alert-variant-outline",
}


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data

    # The per-blind "Not paired" sensors were replaced by the controller's "Pairing mismatch".
    ent_reg = er.async_get(hass)
    for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if ent.domain == "binary_sensor" and ent.unique_id.endswith("_alert_not_paired"):
            ent_reg.async_remove(ent.entity_id)

    async_add_entities([PairingMismatchSensor(hub, node) for node in hub.controllers])

    @callback
    def _add(uid: str) -> None:
        async_add_entities([AlertSensor(hub, uid, kind) for kind in ALERTS])

    for uid in hub.uids():
        _add(uid)
    entry.async_on_unload(async_dispatcher_connect(hass, signal_new_blind(entry.entry_id), _add))


class AlertSensor(DooyaBlindEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub, uid, kind: str) -> None:
        super().__init__(hub, uid, f"alert_{kind}")
        self.kind = kind
        self._attr_translation_key = kind
        self._attr_icon = ALERTS[kind]

    @property
    def _alert(self) -> dict | None:
        b = self.blind
        return b.alerts.get(self.kind) if b else None

    @property
    def is_on(self) -> bool | None:
        return None if self.blind is None else self._alert is not None

    @property
    def extra_state_attributes(self):
        a = self._alert
        if not a:
            return None
        attrs = {"code": a["code"], "meaning": CODE_TEXT.get(a["code"]), "since": a["at"].isoformat()}
        if "pct" in a:
            attrs.update({"motor_battery": a["pct"], "status_b1": a.get("b1")})
        return attrs


class PairingMismatchSensor(BinarySensorEntity):
    """On while this controller's radio board answers Enp for a blind in its list. Shown on that controller."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "pairing_mismatch"
    _attr_icon = "mdi:link-variant-off"

    def __init__(self, hub, node: str) -> None:
        self.hub = hub
        self.node = node
        self._attr_unique_id = f"{node}_pairing_mismatch"
        self.entity_id = f"binary_sensor.{node.replace('-', '_')}_pairing_mismatch"

    def _affected(self) -> dict[str, dict]:
        out = {}
        for b in self.hub.blinds.values():
            alert = b.alerts.get("not_paired")
            if alert:
                node = alert.get("node") or b.primary
                if node != self.node:
                    continue
                route = b.routes.get(node)
                label = f"{self.hub.blind_name(b)} ({route.alias if route else b.alias} on {short_name(node or '')})"
                out[label] = alert
        return out

    @property
    def is_on(self) -> bool:
        return bool(self._affected())

    @property
    def extra_state_attributes(self):
        affected = self._affected()
        if not affected:
            return None
        return {
            "blinds": sorted(affected),
            "meaning": CODE_TEXT["Enp"] + ": re-pair these blinds",
            "since": min(a["at"] for a in affected.values()).isoformat(),
        }

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, signal_update(self.hub.entry.entry_id, ANY_BLIND), self.async_write_ha_state
            )
        )
        # Show it on the ESPHome controller device (not a blind).
        ctrl = self.hub.controller_device_id(self.node)
        if ctrl and self.registry_entry and self.registry_entry.device_id != ctrl:
            er.async_get(self.hass).async_update_entity(self.entity_id, device_id=ctrl)
