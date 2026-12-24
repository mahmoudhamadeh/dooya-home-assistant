"""Dooya Local: one HA device per blind, behind one or more ESPHome radio bridges."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later

from .const import DOMAIN, PLATFORMS
from .hub import DooyaHub

type DooyaConfigEntry = ConfigEntry[DooyaHub]

ALIAS = vol.All(cv.string, vol.Upper, vol.Match(r"^[A-Z0-9]{3}$"))


async def async_setup_entry(hass: HomeAssistant, entry: DooyaConfigEntry) -> bool:
    hub = DooyaHub(hass, entry)
    entry.runtime_data = hub
    # The entry is the whole house: list every controller in its title (unless the user renamed it).
    title = ", ".join(hub.controllers)
    auto_titles = {hub.node, ", ".join(hub.controllers[:-1])}
    if entry.title != title and entry.title in auto_titles:
        hass.config_entries.async_update_entry(entry, title=title)
    await hub.async_load()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await hub.async_start()

    # A controller may connect after us: ask again for its blind list shortly after startup.
    async def _retry_report(_now) -> None:
        await hub.async_report_all()

    entry.async_on_unload(async_call_later(hass, 30, _retry_report))
    entry.async_on_unload(hub.async_stop)

    if not hass.services.has_service(DOMAIN, "pair"):
        _register_services(hass)
    return True


def _register_services(hass: HomeAssistant) -> None:
    def _hubs() -> list[DooyaHub]:
        return [e.runtime_data for e in hass.config_entries.async_loaded_entries(DOMAIN)]

    def _hub_for(call: ServiceCall) -> tuple[DooyaHub, str]:
        node = call.data.get("controller")
        for hub in _hubs():
            if node is None:
                return hub, hub.node
            if node in hub.controllers:
                return hub, node
        raise ServiceValidationError(f"No Dooya controller named {node}")

    def _blind_for(call: ServiceCall) -> tuple[DooyaHub, str]:
        entity_id = call.data["entity_id"]
        for hub in _hubs():
            if (uid := hub.uid_for_entity(entity_id)) is not None:
                return hub, uid
        raise ServiceValidationError(f"{entity_id} is not a Dooya Local blind")

    async def _pair(call: ServiceCall) -> None:
        hub, node = _hub_for(call)
        await hub.async_pair(call.data.get("seconds", 60), node)

    async def _add_blind(call: ServiceCall) -> None:
        hub, node = _hub_for(call)
        await hub.async_call("add_blind", {"alias": call.data["alias"]}, node)

    async def _link(call: ServiceCall) -> None:
        hub, uid = _blind_for(call)
        node = call.data["controller"]
        if node not in hub.controllers and not call.data.get("before_adding_controller"):
            raise ServiceValidationError(f"{node} is not a controller of this Dooya Local entry")
        hub.link_route(uid, node, call.data["alias"])

    async def _unlink(call: ServiceCall) -> None:
        hub, uid = _blind_for(call)
        node = call.data["controller"]
        blind = hub.by_uid(uid)
        route = blind.routes.get(node) if blind else None
        alias = hub.unlink_route(uid, node)
        if call.data.get("unpair") and route is not None and node in hub.controllers:
            await hub.async_call("delete_blind", {"alias": alias, "confirm_alias": alias}, node)

    async def _check_routes(call: ServiceCall) -> ServiceResponse:
        report: dict = {}
        for hub in _hubs():
            report.update(await hub.async_check_routes())
        return {"blinds": report}

    hass.services.async_register(
        DOMAIN, "check_routes", _check_routes, schema=vol.Schema({}), supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN, "pair", _pair,
        schema=vol.Schema({vol.Optional("controller"): cv.string,
                           vol.Optional("seconds", default=60): vol.All(int, vol.Range(10, 300))}),
    )
    hass.services.async_register(
        DOMAIN, "add_blind", _add_blind,
        schema=vol.Schema({vol.Optional("controller"): cv.string, vol.Required("alias"): ALIAS}),
    )
    hass.services.async_register(
        DOMAIN, "link_radio_id", _link,
        schema=vol.Schema({
            vol.Required("entity_id"): cv.entity_id,
            vol.Required("controller"): cv.string,
            vol.Required("alias"): ALIAS,
            vol.Optional("before_adding_controller", default=False): cv.boolean,
        }),
    )
    hass.services.async_register(
        DOMAIN, "unlink_radio_id", _unlink,
        schema=vol.Schema({
            vol.Required("entity_id"): cv.entity_id,
            vol.Required("controller"): cv.string,
            vol.Optional("unpair", default=False): cv.boolean,
        }),
    )


async def async_unload_entry(hass: HomeAssistant, entry: DooyaConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: DooyaConfigEntry, device: dr.DeviceEntry
) -> bool:
    """'Delete' on a blind's device page: unpair it from every controller (the motor keeps its limits)."""
    hub = entry.runtime_data
    for domain, ident in device.identifiers:
        if domain == DOMAIN and ident.startswith(f"{hub.node}_"):
            uid = ident[len(hub.node) + 1:]
            if hub.by_uid(uid) is None:
                return True  # already gone from the controllers: just remove the HA device
            await hub.async_delete(uid)
            hub.blinds.pop(uid, None)
            hub._reindex()
            hub._save()
            return True
    return False
