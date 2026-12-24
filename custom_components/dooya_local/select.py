"""Per blind, with more than one controller: which controller to use (Auto = best signal, fail over)."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import signal_new_blind
from .entity import DooyaBlindEntity

AUTO = "Auto"


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    if len(hub.controllers) < 2:
        return  # one controller: nothing to choose (adding a controller reloads the entry)

    @callback
    def _add(uid: str) -> None:
        async_add_entities([PreferredControllerSelect(hub, uid)])

    for uid in hub.uids():
        _add(uid)
    entry.async_on_unload(async_dispatcher_connect(hass, signal_new_blind(entry.entry_id), _add))


class PreferredControllerSelect(DooyaBlindEntity, SelectEntity):
    """Auto: the best working controller, switching to another when the motor doesn't answer.

    A controller chosen here is used first while it is online; failover to the others still applies.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "preferred_controller"
    _attr_icon = "mdi:router-network"

    def __init__(self, hub, uid):
        super().__init__(hub, uid, "preferred_controller")

    @property
    def options(self) -> list[str]:
        b = self.blind
        nodes = [n for n in self.hub.controllers if b and n in b.routes]
        return [AUTO, *nodes]

    @property
    def current_option(self) -> str | None:
        b = self.blind
        if not b:
            return None
        return b.preferred if b.preferred in b.routes else AUTO

    @property
    def available(self) -> bool:
        return self.blind is not None

    async def async_select_option(self, option: str) -> None:
        self.hub.set_preferred(self.uid, None if option == AUTO else option)
