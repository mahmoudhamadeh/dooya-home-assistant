"""The blind itself: a shade cover (100 = open), ready for Matter bridges."""
from __future__ import annotations

from typing import Any

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import signal_new_blind
from .entity import DooyaBlindEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data

    @callback
    def _add(uid: str) -> None:
        async_add_entities([DooyaCover(hub, uid)])

    for uid in hub.uids():
        _add(uid)
    entry.async_on_unload(async_dispatcher_connect(hass, signal_new_blind(entry.entry_id), _add))


class DooyaCover(DooyaBlindEntity, CoverEntity, RestoreEntity):
    _attr_name = None  # the cover takes the device's name
    _attr_device_class = CoverDeviceClass.SHADE
    _attr_supported_features = (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
        | CoverEntityFeature.SET_POSITION
    )

    def __init__(self, hub, uid: str) -> None:
        super().__init__(hub, uid, "cover")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Until the bridge reports, show the last known position instead of "unknown".
        last = await self.async_get_last_state()
        blind = self.blind
        if last and blind and blind.position is None:
            pos = last.attributes.get("current_position")
            if pos is not None:
                blind.position = int(pos)

    @property
    def current_cover_position(self) -> int | None:
        return self.blind.position if self.blind else None

    @property
    def is_closed(self) -> bool | None:
        pos = self.current_cover_position
        return None if pos is None else pos == 0

    @property
    def is_opening(self) -> bool:
        return bool(self.blind and self.blind.operation == "opening")

    @property
    def is_closing(self) -> bool:
        return bool(self.blind and self.blind.operation == "closing")

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self.hub.async_move(self.uid, 100)

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self.hub.async_move(self.uid, 0)

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        await self.hub.async_move(self.uid, kwargs[ATTR_POSITION])

    async def async_stop_cover(self, **kwargs: Any) -> None:
        await self.hub.async_stop_blind(self.uid)
