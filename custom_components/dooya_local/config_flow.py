"""Config flow (set up a controller, or add one to the house) and options flow (the "Pair a new blind" wizard)."""
from __future__ import annotations

import asyncio
import json

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import Event, callback
from homeassistant.helpers.selector import (
    AreaSelector,
    AreaSelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import CONF_CONTROLLERS, CONF_NODE, DOMAIN, EVENT, short_name
from .hub import JOIN_GIVE_UP_S, REPAIR_SECONDS

PAIR_SECONDS = 90
FINISH = "finish"


class DooyaConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            node = user_input[CONF_NODE].strip().lower()
            await self.async_set_unique_id(node)
            self._abort_if_unique_id_configured()
            house = self.hass.config_entries.async_entries(DOMAIN)
            if any(node in e.data.get(CONF_CONTROLLERS, []) for e in house):
                return self.async_abort(reason="already_configured")
            if not self.hass.services.has_service("esphome", f"{node.replace('-', '_')}_report"):
                errors["base"] = "no_bridge"
            elif house:
                # One house: a second controller joins the existing entry, so a blind paired with both
                # stays one blind (backup), and blinds paired only with it appear next to the others (zone).
                entry = house[0]
                controllers = [*entry.data.get(CONF_CONTROLLERS, []), node]
                self.hass.config_entries.async_update_entry(
                    entry, data={**entry.data, CONF_CONTROLLERS: controllers}
                )
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_abort(reason="controller_added", description_placeholders={"node": node})
            else:
                return self.async_create_entry(title=node, data={CONF_NODE: node})
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_NODE, default="dooya-controller-1"): str}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return PairBlindWizard()


class PairBlindWizard(OptionsFlow):
    """Configure > Pair a new blind: start pairing, wait for the blind, then ask its name and area."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._details_task: asyncio.Task | None = None
        self._add_task: asyncio.Task | None = None
        self._alias: str | None = None
        self._node: str | None = None
        self._uid: str | None = None
        self._known_before: set[str] = set()
        self._add_node: str | None = None
        self._merge: tuple[str, str] | None = None
        self._merge_task: asyncio.Task | None = None

    @property
    def _hub(self):
        return self.config_entry.runtime_data

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        """Configure: pair a new blind, or merge two blinds that are really one motor."""
        return self.async_show_menu(step_id="init", menu_options=["pair", "merge"])

    async def async_step_pair(self, user_input=None) -> ConfigFlowResult:
        controllers = self._hub.controllers
        if user_input is None:
            schema = vol.Schema({})
            if len(controllers) > 1:
                schema = vol.Schema({
                    vol.Required("controller", default=controllers[0]): SelectSelector(
                        SelectSelectorConfig(options=controllers)
                    )
                })
            return self.async_show_form(step_id="pair", data_schema=schema)
        self._node = user_input.get("controller") or controllers[0]
        return await self.async_step_pairing()

    async def _wait_for_blind(self) -> str | None:
        """Start pairing and wait until a blind answers (or the controller gives up)."""
        hub = self._hub
        found: asyncio.Future[str | None] = asyncio.get_running_loop().create_future()

        @callback
        def _on_event(event: Event) -> None:
            if event.data.get("controller") != self._node or found.done():
                return
            etype = event.data.get("type")
            if etype == "paired":
                found.set_result(event.data.get("alias"))
            elif etype == "pairing":
                try:
                    state = json.loads(event.data.get("data") or "{}").get("state", "")
                except ValueError:
                    state = ""
                if state == "Timed out":
                    found.set_result(None)

        # A motor this controller already knows answers with its old radio ID: remember which IDs were known,
        # so that case is shown as "already paired" instead of renaming that blind.
        self._known_before = {
            route.alias for b in hub.blinds.values() for n, route in b.routes.items() if n == self._node
        }
        unsub = self.hass.bus.async_listen(EVENT, _on_event)
        try:
            await hub.async_pair(PAIR_SECONDS, self._node)
            return await asyncio.wait_for(found, PAIR_SECONDS + 10)
        except Exception:  # noqa: BLE001 - timeout or controller offline: end the wizard cleanly
            return None
        finally:
            unsub()

    async def _wait_for_details(self) -> None:
        """The blind answered: wait for its device and model (a few seconds at most)."""
        hub, alias = self._hub, self._alias
        for _ in range(32):  # up to 8 s
            blind = hub.find(self._node, alias)
            if blind and hub.find_device(blind.uid) and blind.model:
                return
            await asyncio.sleep(0.25)

    async def async_step_pairing(self, user_input=None) -> ConfigFlowResult:
        if self._task is None:
            self._task = self.hass.async_create_task(self._wait_for_blind())
        if not self._task.done():
            return self.async_show_progress(
                step_id="pairing", progress_action="pairing", progress_task=self._task
            )
        self._alias = self._task.result()
        if not self._alias:
            return self.async_show_progress_done(next_step_id="not_found")
        if self._alias in self._known_before:
            return self.async_show_progress_done(next_step_id="already_paired")
        return self.async_show_progress_done(next_step_id="answered")

    async def async_step_already_paired(self, user_input=None) -> ConfigFlowResult:
        """The motor was already paired with this controller: nothing new; offer the other controllers."""
        hub = self._hub
        blind = hub.find(self._node, self._alias)
        if blind is None:
            return self.async_abort(reason="pair_timeout")
        self._uid = blind.uid
        if user_input is not None:
            return await self.async_step_more()
        return self.async_show_form(
            step_id="already_paired",
            data_schema=vol.Schema({}),
            description_placeholders={"name": hub.blind_name(blind), "alias": self._alias,
                                      "controller": short_name(self._node)},
        )

    async def async_step_answered(self, user_input=None) -> ConfigFlowResult:
        if self._details_task is None:
            self._details_task = self.hass.async_create_task(self._wait_for_details())
        if not self._details_task.done():
            return self.async_show_progress(
                step_id="answered",
                progress_action="answered",
                progress_task=self._details_task,
                description_placeholders={"alias": self._alias},
            )
        return self.async_show_progress_done(next_step_id="name_blind")

    async def async_step_not_found(self, user_input=None) -> ConfigFlowResult:
        try:
            await self._hub.async_call("stop_pairing", {}, self._node)
        except Exception:  # noqa: BLE001 - controller offline: nothing to stop
            pass
        return self.async_abort(reason="pair_timeout")

    async def async_step_name_blind(self, user_input=None) -> ConfigFlowResult:
        hub, alias = self._hub, self._alias
        blind = hub.find(self._node, alias)
        device = hub.find_device(blind.uid) if blind else None
        if user_input is not None:
            name = user_input["name"].strip() or f"Blind {alias}"
            if blind:
                hub.name_blind(blind.uid, name, user_input.get("area"))
                self._uid = blind.uid
                return await self.async_step_more()
            return self.async_create_entry(data=dict(self.config_entry.options))
        current = (device and (device.name_by_user or device.name)) or f"Blind {alias}"
        area_key = (
            vol.Optional("area", default=device.area_id) if device and device.area_id else vol.Optional("area")
        )
        return self.async_show_form(
            step_id="name_blind",
            data_schema=vol.Schema(
                {vol.Required("name", default=current): str, area_key: AreaSelector(AreaSelectorConfig())}
            ),
            description_placeholders={"alias": alias, "model": (blind and blind.model) or "model not read yet"},
        )

    # ---------- also pair the blind with another controller (backup route) ----------

    async def async_step_more(self, user_input=None) -> ConfigFlowResult:
        """Offer the controllers this blind is not paired with yet; one at a time, until "Finish"."""
        hub = self._hub
        blind = hub.by_uid(self._uid) if self._uid else None
        candidates = [n for n in hub.add_candidates(blind) if hub.controller_online(n)] if blind else []
        if not candidates:
            return self.async_create_entry(data=dict(self.config_entry.options))
        if hub.limits_missing(blind):
            return await self.async_step_limits_first()
        if user_input is not None:
            choice = user_input.get("next", FINISH)
            if choice not in candidates:
                return self.async_create_entry(data=dict(self.config_entry.options))
            self._add_node = choice
            self._add_task = None
            return await self.async_step_adding()
        options = [{"value": FINISH, "label": "No, finish"}] + [
            {"value": n, "label": f"Yes, also pair with {short_name(n)}"} for n in candidates
        ]
        return self.async_show_form(
            step_id="more",
            data_schema=vol.Schema({
                vol.Required("next", default=candidates[0]): SelectSelector(
                    SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
                )
            }),
            description_placeholders={
                "name": hub.blind_name(blind),
                "paired": ", ".join(short_name(n) for n in blind.routes),
            },
        )

    async def _run_add(self) -> str:
        """Open the add-controller window for this blind and wait for its result (join + same-motor check)."""
        hub, uid = self._hub, self._uid
        try:
            await hub.async_add_controller(uid, self._add_node)
        except Exception as err:  # noqa: BLE001 - offline controller or another window busy: show why
            return f"Could not start pairing: {err}"
        for _ in range(int((REPAIR_SECONDS + JOIN_GIVE_UP_S + 20) / 0.5)):
            if hub.repair_pending(uid) is None:
                break
            await asyncio.sleep(0.5)
        blind = hub.by_uid(uid)
        return (blind and blind.repair_result) or "No result"

    async def async_step_adding(self, user_input=None) -> ConfigFlowResult:
        if self._add_task is None:
            self._add_task = self.hass.async_create_task(self._run_add())
        if not self._add_task.done():
            return self.async_show_progress(
                step_id="adding",
                progress_action="adding",
                progress_task=self._add_task,
                description_placeholders={"controller": short_name(self._add_node or "")},
            )
        return self.async_show_progress_done(next_step_id="added")

    async def async_step_added(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return await self.async_step_more()
        result = self._add_task.result() if self._add_task else "No result"
        return self.async_show_form(
            step_id="added", data_schema=vol.Schema({}), description_placeholders={"result": result}
        )

    async def async_step_limits_first(self, user_input=None) -> ConfigFlowResult:
        """A motor without limits (e.g. just factory reset) can't pair a second controller yet."""
        if user_input is not None:
            return self.async_create_entry(data=dict(self.config_entry.options))
        hub = self._hub
        blind = hub.by_uid(self._uid)
        return self.async_show_form(
            step_id="limits_first",
            data_schema=vol.Schema({}),
            description_placeholders={"name": hub.blind_name(blind) if blind else "This blind"},
        )

    # ---------- merge two blinds (one motor that ended up as two HA blinds) ----------

    def _blind_label(self, uid: str) -> str:
        hub = self._hub
        b = hub.by_uid(uid)
        ids = ", ".join(f"{r.alias} on {short_name(n)}" for n, r in b.routes.items())
        return f"{hub.blind_name(b)} ({ids})"

    async def async_step_merge(self, user_input=None) -> ConfigFlowResult:
        hub = self._hub
        errors: dict[str, str] = {}
        placeholders = {"why": ""}
        if user_input is not None:
            keep, other = user_input["keep"], user_input["merge"]
            why = hub.merge_conflict(keep, other)
            if why is None:
                self._merge = (keep, other)
                self._merge_task = None
                return await self.async_step_merge_checking()
            errors["base"] = "merge_conflict"
            placeholders["why"] = why
        uids = sorted(hub.uids(), key=lambda u: hub.blind_name(hub.by_uid(u)).lower())
        options = [{"value": u, "label": self._blind_label(u)} for u in uids]
        # Most useful default: a blind with a single controller (the usual leftover of a failed second pairing).
        single = [u for u in uids if len(hub.by_uid(u).routes) == 1]
        schema = vol.Schema({
            vol.Required("keep"): SelectSelector(SelectSelectorConfig(options=options)),
            vol.Required("merge", default=single[0] if single else vol.UNDEFINED): SelectSelector(
                SelectSelectorConfig(options=options)
            ),
        })
        return self.async_show_form(step_id="merge", data_schema=schema, errors=errors,
                                    description_placeholders=placeholders)

    async def async_step_merge_checking(self, user_input=None) -> ConfigFlowResult:
        keep, other = self._merge
        if self._merge_task is None:
            self._merge_task = self.hass.async_create_task(self._hub.async_merge_check(keep, other))
        if not self._merge_task.done():
            return self.async_show_progress(
                step_id="merge_checking",
                progress_action="merge_checking",
                progress_task=self._merge_task,
                description_placeholders={"keep": self._blind_label(keep), "merge": self._blind_label(other)},
            )
        verdict, _detail = self._merge_task.result()
        if verdict in ("strong", "weak"):
            return self.async_show_progress_done(next_step_id="merge_done")
        if verdict == "no_reply":
            return self.async_show_progress_done(next_step_id="merge_unconfirmed")
        return self.async_show_progress_done(next_step_id="merge_refused")

    async def async_step_merge_done(self, user_input=None) -> ConfigFlowResult:
        keep, other = self._merge
        verdict, detail = self._merge_task.result()
        name, merged = self._hub.blind_name(self._hub.by_uid(keep)), self._blind_label(other)
        self._hub.merge_blinds(keep, other, f"checked: {detail}")
        return self.async_abort(reason="merged", description_placeholders={"keep": name, "merge": merged,
                                                                           "detail": detail})

    async def async_step_merge_unconfirmed(self, user_input=None) -> ConfigFlowResult:
        keep, other = self._merge
        _verdict, detail = self._merge_task.result()
        if user_input is not None:
            if not user_input.get("merge_anyway"):
                return self.async_abort(reason="merge_cancelled")
            name, merged = self._hub.blind_name(self._hub.by_uid(keep)), self._blind_label(other)
            self._hub.merge_blinds(keep, other, f"not checked ({detail}), merged on request")
            return self.async_abort(reason="merged", description_placeholders={
                "keep": name, "merge": merged, "detail": "merged without a check, on your request"})
        return self.async_show_form(
            step_id="merge_unconfirmed",
            data_schema=vol.Schema({vol.Required("merge_anyway", default=False): bool}),
            description_placeholders={"keep": self._blind_label(keep), "merge": self._blind_label(other),
                                      "detail": detail},
        )

    async def async_step_merge_refused(self, user_input=None) -> ConfigFlowResult:
        keep, other = self._merge
        _verdict, detail = self._merge_task.result()
        return self.async_abort(reason="merge_refused", description_placeholders={
            "keep": self._blind_label(keep), "merge": self._blind_label(other), "detail": detail})
