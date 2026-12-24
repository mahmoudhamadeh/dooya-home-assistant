"""Battery (main), voltage / RF signal / last seen (diagnostic)."""
from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfElectricPotential,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import (
    CODE_TEXT,
    FLAG_LOWER_SET,
    FLAG_UPPER_SET,
    MISSED_CODES,
    battery_percent,
    short_name,
    signal_new_blind,
)
from .entity import DooyaBlindEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data

    @callback
    def _add(uid: str) -> None:
        async_add_entities([
            BatterySensor(hub, uid),
            VoltageSensor(hub, uid),
            SignalSensor(hub, uid),
            LastSeenSensor(hub, uid),
            LimitsSensor(hub, uid),
            MissedRepliesSensor(hub, uid),
            RadioIdSensor(hub, uid),
        ])

    for uid in hub.uids():
        _add(uid)
    entry.async_on_unload(async_dispatcher_connect(hass, signal_new_blind(entry.entry_id), _add))


class BatterySensor(DooyaBlindEntity, SensorEntity, RestoreEntity):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "battery")
        self._restored: float | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last and last.state not in ("unknown", "unavailable"):
            try:
                self._restored = float(last.state)
            except ValueError:
                pass

    @property
    def native_value(self):
        b = self.blind
        if b and b.motor_pct is not None:
            return b.motor_pct  # the motor's own estimate (status b13)
        pct = battery_percent(b.volts, b.model) if b else None  # hub without the raw status yet
        return pct if pct is not None else self._restored

    @property
    def extra_state_attributes(self):
        b = self.blind
        if not b:
            return None
        return {"source": "motor" if b.motor_pct is not None else "voltage estimate"}


class VoltageSensor(DooyaBlindEntity, SensorEntity):
    _attr_translation_key = "battery_voltage"
    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_suggested_display_precision = 2

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "battery_voltage")

    @property
    def native_value(self):
        return self.blind.volts if self.blind else None


class SignalSensor(DooyaBlindEntity, SensorEntity):
    _attr_translation_key = "rf_signal"
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "rf_signal")

    @property
    def native_value(self):
        """Signal through the controller the blind uses now."""
        return self.blind.rssi if self.blind else None

    @property
    def extra_state_attributes(self):
        b = self.blind
        if not b or len(b.routes) < 2:
            return None
        return {"controller": b.primary, "by_controller": {n: r.rssi for n, r in b.routes.items()}}


class LastSeenSensor(DooyaBlindEntity, SensorEntity, RestoreEntity):
    _attr_translation_key = "last_seen"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "last_seen")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Keep the value through an HA restart instead of showing "unknown" until the next reply.
        b = self.blind
        if b and b.last_seen is None and (last := await self.async_get_last_state()):
            b.last_seen = dt_util.parse_datetime(last.state)

    @property
    def native_value(self):
        return self.blind.last_seen if self.blind else None


class LimitsSensor(DooyaBlindEntity, SensorEntity, RestoreEntity):
    """Limit state from the motor's status flags, or the adjust mode in progress.

    Restored across HA restarts, so the logbook only shows real changes (not unknown -> Set after each restart).
    """

    _attr_translation_key = "limits"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["set", "adjusting_top", "adjusting_bottom", "top_missing", "bottom_missing", "not_set"]
    _attr_icon = "mdi:arrow-expand-vertical"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "limits")
        self._restored: str | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last and last.state in self._attr_options and not last.state.startswith("adjusting"):
            self._restored = last.state

    @property
    def native_value(self):
        b = self.blind
        if not b:
            return None
        if b.adjust:
            return f"adjusting_{b.adjust}"
        if b.flags is None:
            return self._restored  # no reply since the restart yet
        top, bottom = bool(b.flags & FLAG_UPPER_SET), bool(b.flags & FLAG_LOWER_SET)
        if top and bottom:
            return "set"
        if not top and not bottom:
            return "not_set"
        return "top_missing" if not top else "bottom_missing"


class MissedRepliesSensor(DooyaBlindEntity, SensorEntity, RestoreEntity):
    """Dropout watch: how often the radio board reported that the blind did not answer (Enl).

    Not paired (Enp), obstacles, power and motor faults have their own problem sensors (binary_sensor.py).
    Attributes keep every reply code seen (Ebz busy, Enc no limits, ...) and when the last one happened.
    """

    _attr_translation_key = "missed_replies"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:access-point-remove"

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "missed_replies")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        b = self.blind
        if last and b and not b.errors:
            codes = last.attributes.get("codes") or {}
            b.errors.update({str(k): int(v) for k, v in codes.items()})

    @property
    def native_value(self):
        b = self.blind
        return sum(b.errors.get(c, 0) for c in MISSED_CODES) if b else None

    @property
    def extra_state_attributes(self):
        b = self.blind
        if not b:
            return None
        return {
            "codes": dict(b.errors),
            "last_code": b.last_error,
            "last_meaning": CODE_TEXT.get(b.last_error or "", None),
            "last_at": b.last_error_at.isoformat() if b.last_error_at else None,
            # Each controller's own misses (a miss on a standby controller doesn't count above).
            "by_controller": {n: r.missed for n, r in b.routes.items()},
        }


class RadioIdSensor(DooyaBlindEntity, SensorEntity):
    """The blind's radio ID on each controller (the 3 characters in every J3 frame, e.g. ZNU)."""

    _attr_translation_key = "radio_id"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "radio_id")

    @property
    def native_value(self):
        b = self.blind
        if not b:
            return None
        # While a pairing window for this blind runs, say so here: buttons can't show a state.
        pending = self.hub.repair_pending(self.uid)
        if pending and pending.get("alias"):
            return f"Checking that {pending['alias']} on {short_name(pending['node'])} is this blind..."
        if pending:
            again = "Re-pair" if pending["mode"] == "replace" else "Pair with another controller"
            return f"Pairing on {short_name(pending['node'])}: press P on the motor ({again} again = cancel)"
        if len(b.routes) == 1:
            return b.alias
        order = b.order + [n for n in b.routes if n not in b.order]
        return ", ".join(f"{b.routes[n].alias} on {short_name(n)}" for n in order)

    @property
    def icon(self) -> str:
        return "mdi:timer-sand" if self.hub.repair_pending(self.uid) else "mdi:identifier"

    @property
    def extra_state_attributes(self):
        b = self.blind
        if not b:
            return None
        attrs = {
            "radio_id": b.alias,
            "controller": b.primary,
            "previous_ids": list(b.old_aliases),
            "last_re_pair": b.repair_result,
        }
        if len(b.routes) > 1 or len(self.hub.controllers) > 1:
            attrs["mode"] = "backup" if len(b.routes) > 1 else "zone"
            attrs["preferred"] = b.preferred or "auto"
            attrs["routes"] = {
                n: {
                    "radio_id": r.alias,
                    "rssi": r.rssi,
                    "last_reply": r.last_ok.isoformat() if r.last_ok else None,
                    "missed": r.missed,
                    "online": self.hub.controller_online(n),
                    "in_use": n == b.primary,
                }
                for n, r in b.routes.items()
            }
        return attrs
