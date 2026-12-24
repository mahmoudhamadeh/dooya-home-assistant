"""Favorite (controls), the limit setup section (configuration) and "Re-pair this blind" (diagnostic)."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import signal_new_blind
from .entity import DooyaBlindEntity

# (key, firmware step, icon, usable while adjusting?)
LIMIT_BUTTONS = (
    ("adjust_top", "adjust_upper", "mdi:arrow-collapse-up", False),
    ("adjust_bottom", "adjust_lower", "mdi:arrow-collapse-down", False),
    ("nudge_up", "nudge_up", "mdi:chevron-double-up", True),
    ("step_up", "step_up", "mdi:chevron-up", True),
    ("step_down", "step_down", "mdi:chevron-down", True),
    ("nudge_down", "nudge_down", "mdi:chevron-double-down", True),
    ("save_limit", "save", "mdi:content-save", True),
    ("save_favorite", "save_favorite", "mdi:star-plus", False),
)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data

    @callback
    def _add(uid: str) -> None:
        entities: list[ButtonEntity] = [FavoriteButton(hub, uid)]
        entities += [LimitButton(hub, uid, *spec) for spec in LIMIT_BUTTONS]
        entities.append(RepairButton(hub, uid))
        if len(hub.controllers) > 1:
            entities.append(AddControllerButton(hub, uid))
        async_add_entities(entities)

    for uid in hub.uids():
        _add(uid)
    entry.async_on_unload(async_dispatcher_connect(hass, signal_new_blind(entry.entry_id), _add))


class FavoriteButton(DooyaBlindEntity, ButtonEntity):
    _attr_translation_key = "favorite"
    _attr_icon = "mdi:star"

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "favorite")

    async def async_press(self) -> None:
        await self.hub.async_favorite(self.uid)


class LimitButton(DooyaBlindEntity, ButtonEntity):
    """One step of the limit setup. Greyed out when it doesn't apply to the current mode."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hub, uid, key: str, step: str, icon: str, while_adjusting: bool):
        super().__init__(hub, uid, key)
        self._attr_translation_key = key
        self._attr_icon = icon
        self._step = step
        self._while_adjusting = while_adjusting

    @property
    def available(self) -> bool:
        blind = self.blind
        return bool(blind) and bool(blind.adjust) == self._while_adjusting

    async def async_press(self) -> None:
        await self.hub.async_limit(self.uid, self._step)


class RepairButton(DooyaBlindEntity, ButtonEntity):
    """Pair this blind's motor again (offline or factory reset). The radio ID may change; nothing else does.

    Runs on the blind's main controller. Diagnostic, so it sits next to "Radio ID".
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "repair"

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "repair")

    def _pending(self) -> bool:
        pending = self.hub.repair_pending(self.uid)
        return bool(pending and pending["mode"] == "replace")

    @property
    def icon(self) -> str:
        # While pairing, the same button cancels it.
        return "mdi:stop-circle-outline" if self._pending() else "mdi:link-variant-plus"

    @property
    def available(self) -> bool:
        blind = self.blind
        return bool(blind) and not blind.adjust and (self.hub.repair is None or self._pending())

    async def async_press(self) -> None:
        await self.hub.async_repair(self.uid)


class AddControllerButton(DooyaBlindEntity, ButtonEntity):
    """Also pair this blind with another controller (backup route). Pressed again while waiting: cancel."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "add_controller"

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "add_controller")

    def _pending(self) -> bool:
        pending = self.hub.repair_pending(self.uid)
        return bool(pending and pending["mode"] == "add")

    @property
    def icon(self) -> str:
        return "mdi:stop-circle-outline" if self._pending() else "mdi:router-network"

    @property
    def available(self) -> bool:
        blind = self.blind
        if not blind or blind.adjust:
            return False
        if self._pending():
            return True
        return self.hub.repair is None and any(self.hub.controller_online(n) for n in self.hub.add_candidates(blind))

    async def async_press(self) -> None:
        await self.hub.async_add_controller(self.uid)
