"""The house: every blind, reached through one or more ESPHome radio bridges (controllers).

Each blind has one permanent identity (uid: HA device, entities, Matter tile) and one *route* per controller it is
paired with (that controller's 3-character radio ID for it). Paired with one controller = zone mode; paired with
several = backup mode: commands go through the best route and fail over to the next when the motor does not answer.

Bench facts this is built on (2026-12-02, DM25LEUS):
- one motor accepts several controllers; each radio board gives it its own radio ID (ZNU on hub 1, MUP on hub 2);
- the motor's arrival report goes only to the controller that sent the command, so the state is kept here, per blind,
  and updated from whichever controller reports.
"""
from __future__ import annotations

import asyncio
import functools
import json
import logging
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import (
    ALERT_CODES,
    ANY_BLIND,
    CONF_CONTROLLERS,
    CONF_NODE,
    DOMAIN,
    EVENT,
    FLAG_LOWER_SET,
    FLAG_MOVING,
    FLAG_OBSTACLE,
    FLAG_UPPER_SET,
    MISSED_CODES,
    STORAGE_VERSION,
    short_name,
    signal_new_blind,
    signal_update,
)

LAST_SEEN_MIN_S = 60
SAVE_SETTLE_S = 300
STOPS_SHORT_TOLERANCE = 3     # % off the target that still counts as arrived
STOPS_SHORT_WINDOW_S = 180    # only judge arrivals of a command sent this recently
REPAIR_SECONDS = 90           # pairing window for "Re-pair this blind" / "Pair with another controller"
FAILOVER_WINDOW_S = 20        # a final "no answer" this soon after a command sends it through the next route
DIRECTION_WINDOW_S = 120      # while a move HA sent is this recent, its direction is the blind's direction
RSSI_HYSTERESIS_DB = 6        # keep the current route unless another is this much stronger
FAILOVER_ACTIONS = ("move", "stop", "favorite")
OTHER_ROUTE_OK_S = 900        # another controller heard the blind this recently: a miss is that controller's
JOIN_CHECK_S = 12             # after a motor joins a blind's pairing window: first re-read of both sides after this
JOIN_REPOLL_S = 15            # ...then re-read both sides this often while there is no match yet
JOIN_GIVE_UP_S = 90           # ...and decide at the latest after this, even without a reading from the new ID
                              # (a motor that just paired can stay busy or "moving" for most of a minute: 2026-12-08)
BATTERY_LOW_PCT = 10          # motor's own battery % at or below this: "too low to open" (a honeycomb motor refused to lift at 5 %)
BATTERY_OK_PCT = 15           # ...and the alert clears again at or above this (after charging)
FP_VOLT_TOLERANCE = 0.05      # same motor read twice a few seconds apart: battery volts within this

_LOGGER = logging.getLogger(__name__)


def _fp_from(data: dict, now: datetime) -> dict:
    """What a status read tells about the motor, to compare two radio IDs (see fp_match)."""
    return {
        "raw": data.get("raw") if isinstance(data.get("raw"), str) and len(data["raw"]) == 32 else None,
        "pos": data.get("pos"),
        "volt": data.get("volt"),
        "flags": data.get("flags"),
        "at": now,
    }


def fp_match(a: dict | None, b: dict | None) -> str | None:
    """Are two status reads from the same motor? "strong" (whole status equal), "weak" (position, flags and
    battery equal), or None (different, or not comparable: missing or taken while moving).

    One motor answers every controller with the same 16-byte status (bench 2026-12-02: ZNU and MUP returned
    identical payloads). Favorite position, the unknown bytes and the battery to 1/256 V differ between motors.
    """
    if not a or not b:
        return None
    fa, fb = a.get("flags"), b.get("flags")
    if fa is None or fb is None or fa < 0 or fb < 0 or (fa | fb) & FLAG_MOVING:
        return None
    va, vb = a.get("volt"), b.get("volt")
    volts_close = va is not None and vb is not None and abs(float(va) - float(vb)) <= FP_VOLT_TOLERANCE
    if a.get("raw") and b.get("raw"):
        ra, rb = bytes.fromhex(a["raw"]), bytes.fromhex(b["raw"])
        # b3 (fraction/angle) differed between two reads of ZIU (7E via hub 1, B4 via hub 2); b6-b7 = battery;
        # b13 (probably the motor's own charge estimate) ticked 12 -> 11 between reads of the bench blind (2026-12-07).
        same = all(ra[i] == rb[i] for i in range(16) if i not in (3, 6, 7, 13))
        if not same or abs(ra[13] - rb[13]) > 3:
            return None
        vra, vrb = (ra[6] << 8 | ra[7]) / 256, (rb[6] << 8 | rb[7]) / 256
        return "strong" if abs(vra - vrb) <= FP_VOLT_TOLERANCE else None
    if a.get("pos") == b.get("pos") and fa == fb and volts_close:
        return "weak"
    return None


@dataclass
class Route:
    """One controller's way to the blind."""

    alias: str                       # the radio ID this controller uses for the blind
    rssi: int | None = None          # signal of the last reply through this controller
    last_ok: datetime | None = None  # last real reply
    last_fail: datetime | None = None  # last final "no answer" (Enl) or controller offline
    missed: int = 0                  # final "no answer" count through this controller
    fp: dict | None = None           # last status read through this controller (see fp_match), not stored

    @property
    def healthy(self) -> bool:
        return self.last_fail is None or (self.last_ok is not None and self.last_ok > self.last_fail)


@dataclass
class BlindState:
    uid: str                         # permanent HA identity (device + entity unique IDs); never changes
    routes: dict[str, Route] = field(default_factory=dict)  # controller node -> route
    order: list[str] = field(default_factory=list)  # usable controllers, best first (see DooyaHub.rank)
    preferred: str | None = None     # controller node forced by the user, None = automatic
    old_aliases: list[str] = field(default_factory=list)  # earlier radio IDs, oldest first
    repair_result: str | None = None  # outcome of the last re-pair / add-controller (shown on Radio ID)
    model: str | None = None
    position: int | None = None      # 100 = open
    operation: str = "idle"          # idle / opening / closing
    volts: float | None = None
    motor_pct: int | None = None     # the motor's own battery estimate (status b13), 2026-12-12
    fault_b1: int | None = None      # status b1: non-zero after a refused or interrupted move (0x06 at 5 %)
    flags: int | None = None
    adjust: str = ""                 # limit adjust mode: "", "top", "bottom"
    adjust_node: str | None = None   # the controller running the limit setup (all its steps go there)
    saves: int = 0                   # limit saves the motor echoed
    saved_at: datetime | None = None
    last_seen: datetime | None = None
    last_error: str | None = None
    errors: dict[str, int] = field(default_factory=dict)
    last_error_at: datetime | None = None
    alerts: dict[str, dict] = field(default_factory=dict)  # kind -> {"code", "at", ...} (see ALERT_CODES)
    target: int | None = None        # last position HA asked for (stops-short watch)
    target_at: datetime | None = None
    cmd: dict | None = None          # last command: {"action", "data", "node", "at", "tried", "dir"}

    @property
    def primary(self) -> str | None:
        """The controller commands go through now."""
        if self.order:
            return self.order[0]
        return next(iter(self.routes), None)

    @property
    def alias(self) -> str:
        """Radio ID on the primary controller (what the logs and frames show)."""
        node = self.primary
        return self.routes[node].alias if node else self.uid

    @property
    def rssi(self) -> int | None:
        node = self.primary
        return self.routes[node].rssi if node else None


class DooyaHub:
    """All blinds of one Dooya Local entry, and the controllers that reach them."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        # The first controller names the entry and prefixes every unique ID, even if more controllers join later.
        self.node: str = entry.data[CONF_NODE]
        self.controllers: list[str] = [self.node] + [
            n for n in entry.data.get(CONF_CONTROLLERS, []) if n != self.node
        ]
        self.blinds: dict[str, BlindState] = {}         # uid -> blind
        self._index: dict[tuple[str, str], str] = {}    # (node, radio ID) -> uid
        self.radio_versions: dict[str, str] = {}
        self._store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._unsub = None
        # Radio IDs replaced by a re-pair, per controller: ignored in reports until paired again.
        self.retired: dict[str, set[str]] = {}
        # While a pairing window HA opened for one blind is waiting: {"uid", "node", "mode": replace|add, "until"}
        self.repair: dict | None = None
        self._repair_timer = None
        # What each controller was last told about slow (standby) polling: (node, radio ID) -> standby.
        self._standby_sent: dict[tuple[str, str], bool] = {}
        self._logged_results: dict[str, str] = {}  # uid -> last pairing result written to the logbook

    # ---------- lifecycle ----------

    async def async_load(self) -> None:
        """Load the known blinds before the platforms are set up, so their entities exist at startup."""
        stored = await self._store.async_load() or {}
        if "house" in stored:
            house = stored["house"]
            for uid, info in house.get("blinds", {}).items():
                blind = BlindState(
                    uid=uid,
                    routes={n: Route(alias=a) for n, a in info.get("routes", {}).items()},
                    preferred=info.get("preferred"),
                    old_aliases=list(info.get("old_aliases", [])),
                    model=info.get("model"),
                )
                self.blinds[uid] = blind
            self.retired = {n: set(a) for n, a in house.get("retired", {}).items()}
        else:
            # Single-controller format (before routes): keyed by radio ID on this entry's controller.
            for alias, info in stored.get("blinds", {}).items():
                uid = info.get("uid") or alias
                self.blinds[uid] = BlindState(
                    uid=uid,
                    routes={self.node: Route(alias=alias)},
                    old_aliases=list(info.get("old_aliases", [])),
                    model=info.get("model"),
                )
            self.retired = {self.node: set(stored.get("retired", []))}
        self._reindex()
        for blind in self.blinds.values():
            self.rank(blind)

    async def async_start(self) -> None:
        self._unsub = self.hass.bus.async_listen(EVENT, self._handle_event)
        # Re-pair results are shown on the blind's Radio ID sensor, not as notifications (drop any old one).
        persistent_notification.async_dismiss(self.hass, f"{DOMAIN}_{self.node}_repair")
        await self.async_report_all()

    async def async_stop(self) -> None:
        if self._repair_timer:
            self._repair_timer()
            self._repair_timer = None
        if self._unsub:
            self._unsub()
            self._unsub = None
        # Write now: a reload (e.g. adding a controller) loads the file before a delayed save would land.
        await self._store.async_save(self._data())

    def _save(self) -> None:
        self._store.async_delay_save(self._data, 2)

    def _data(self) -> dict:
        return {
            "house": {
                "blinds": {
                    b.uid: {
                        "routes": {n: r.alias for n, r in b.routes.items()},
                        "preferred": b.preferred,
                        "model": b.model,
                        "old_aliases": b.old_aliases,
                    }
                    for b in self.blinds.values()
                },
                "retired": {n: sorted(a) for n, a in self.retired.items() if a},
            },
            # Also in the single-controller format, so an older version of this integration still loads the
            # blinds (through the first controller) after a rollback.
            "blinds": {
                b.routes[self.node].alias: {"uid": b.uid, "model": b.model, "old_aliases": b.old_aliases}
                for b in self.blinds.values()
                if self.node in b.routes
            },
            "retired": sorted(self.retired.get(self.node, set())),
        }

    def _reindex(self) -> None:
        self._index = {(n, r.alias): b.uid for b in self.blinds.values() for n, r in b.routes.items()}

    # ---------- controllers ----------

    @staticmethod
    def _prefix(node: str) -> str:
        return node.replace("-", "_")

    def controller_online(self, node: str) -> bool:
        """Connected right now. ESPHome keeps an unplugged device's actions registered, so also check that its
        entities are not unavailable (they go unavailable within seconds of the API connection dropping)."""
        if not self.hass.services.has_service("esphome", f"{self._prefix(node)}_move"):
            return False
        device_id = self.controller_device_id(node)
        if device_id is None:
            return True
        ent_reg = er.async_get(self.hass)
        states = [
            self.hass.states.get(ent.entity_id)
            for ent in er.async_entries_for_device(ent_reg, device_id)
            if ent.disabled_by is None
        ]
        states = [st for st in states if st is not None]
        return not states or any(st.state != "unavailable" for st in states)

    async def async_call(self, action: str, data: dict, node: str | None = None) -> None:
        """Run an ESPHome action on one controller (default: the entry's first)."""
        node = node or self.node
        service = f"{self._prefix(node)}_{action}"
        if not self.hass.services.has_service("esphome", service):
            if action == "report":
                return
            raise HomeAssistantError(f"Controller {node} is offline (ESPHome action {service} not available)")
        try:
            await self.hass.services.async_call("esphome", service, data, blocking=True)
        except HomeAssistantError as err:
            if action == "report":
                _LOGGER.debug("Controller %s not connected yet: %s", node, err)
            else:
                raise

    async def async_report_all(self) -> None:
        """Ask every controller for its blind list and a fresh status of each blind."""
        for node in self.controllers:
            await self.async_call("report", {}, node)

    def controller_device_id(self, node: str | None = None) -> str | None:
        """The ESPHome device of a controller, used as 'Connected via'."""
        node = node or self.node
        dev_reg = dr.async_get(self.hass)
        for entry in self.hass.config_entries.async_entries("esphome"):
            if entry.data.get("device_name") == node:
                devices = dr.async_entries_for_config_entry(dev_reg, entry.entry_id)
                if devices:
                    return devices[0].id
        return None

    # ---------- routing ----------

    @callback
    def rank(self, blind: BlindState) -> list[str]:
        """Order the blind's usable controllers, best first.

        Online first, then routes that answered last time, then the user's preferred controller, then signal.
        So a chosen controller that stops reaching the motor is skipped until it answers again (its own polls
        keep checking), instead of costing every command a failover delay.
        The current route is kept unless another is clearly stronger, so a few dB of noise don't flip it.
        """
        usable = [n for n in blind.routes if n in self.controllers]

        def key(node: str):
            r = blind.routes[node]
            return (
                0 if self.controller_online(node) else 1,
                0 if r.healthy else 1,
                0 if node == blind.preferred else 1,
                -(r.rssi if r.rssi is not None else -200),
                self.controllers.index(node),
            )

        order = sorted(usable, key=key)
        current = blind.order[0] if blind.order else None
        if order and current in order and current != order[0]:
            best, cur = key(order[0]), key(current)
            if best[:3] == cur[:3] and (-best[3]) - (-cur[3]) < RSSI_HYSTERESIS_DB:
                order.remove(current)
                order.insert(0, current)
        old_primary = blind.primary
        blind.order = order
        if blind.primary != old_primary and old_primary is not None:
            self._update_via(blind)
        self._sync_standby(blind)
        return order

    @callback
    def _sync_standby(self, blind: BlindState) -> None:
        """Controllers not in use for a backup blind poll it slowly (firmware `set_standby`), to save the motor's
        battery; the one in use polls normally. Sent only on change, and again after a controller reconnects."""
        primary = blind.primary
        for node, route in blind.routes.items():
            if node not in self.controllers:
                continue
            want = len(blind.routes) > 1 and node != primary
            key = (node, route.alias)
            sent = self._standby_sent.get(key)
            if sent == want or (sent is None and not want):
                self._standby_sent[key] = want  # firmware starts with standby off
                continue
            if not self.hass.services.has_service("esphome", f"{self._prefix(node)}_set_standby"):
                continue  # firmware without standby support, or offline
            self._standby_sent[key] = want

            async def _send(node=node, key=key, alias=route.alias, want=want) -> None:
                try:
                    await self.async_call("set_standby", {"alias": alias, "standby": want}, node)
                except HomeAssistantError:
                    self._standby_sent.pop(key, None)  # try again on the next change or reconnect

            self.hass.async_create_task(_send())

    @callback
    def _update_via(self, blind: BlindState) -> None:
        """Show the blind as 'Connected via' the controller it uses now."""
        device = self.find_device(blind.uid)
        ctrl = self.controller_device_id(blind.primary) if blind.primary else None
        if device and ctrl and device.via_device_id != ctrl:
            dr.async_get(self.hass).async_update_device(device.id, via_device_id=ctrl)

    async def _send(
        self, blind: BlindState, action: str, data: dict, *, node: str | None = None,
        tried: list[str] | None = None, direction: str | None = None,
    ) -> str:
        """Send a command for one blind through its best route (or `node`). Returns the controller used."""
        tried = list(tried or [])
        order = [node] if node else [n for n in self.rank(blind) if n not in tried]
        last_err: Exception | None = None
        for n in order:
            route = blind.routes.get(n)
            if route is None:
                continue
            try:
                await self.async_call(action, {"alias": route.alias, **data}, n)
            except HomeAssistantError as err:
                last_err = err
                tried.append(n)
                route.last_fail = dt_util.utcnow()
                _LOGGER.warning("%s: %s through %s failed (%s)", self.blind_name(blind), action, n, err)
                continue
            tried.append(n)
            blind.cmd = {
                "action": action, "data": data, "node": n, "at": dt_util.utcnow(), "tried": tried, "dir": direction,
            }
            return n
        self.rank(blind)
        raise HomeAssistantError(
            f"No controller could send this to {self.blind_name(blind)}" + (f": {last_err}" if last_err else "")
        )

    @callback
    def _failover(self, blind: BlindState, node: str) -> bool:
        """The motor did not answer `node`: resend the last command through the next route. True if resent."""
        cmd = blind.cmd
        if not cmd or cmd["node"] != node or cmd["action"] not in FAILOVER_ACTIONS:
            return False
        if (dt_util.utcnow() - cmd["at"]).total_seconds() > FAILOVER_WINDOW_S:
            return False
        nxt = [n for n in self.rank(blind) if n not in cmd["tried"]]
        if not nxt:
            return False
        _LOGGER.warning(
            "%s did not answer %s: sending %s through %s", self.blind_name(blind), node, cmd["action"], nxt[0]
        )

        async def _resend() -> None:
            try:
                await self._send(blind, cmd["action"], cmd["data"], tried=cmd["tried"], direction=cmd["dir"])
            except HomeAssistantError as err:
                _LOGGER.warning("Failover for %s failed: %s", self.blind_name(blind), err)

        self.hass.async_create_task(_resend())
        return True

    # ---------- commands ----------

    def _blind(self, uid: str) -> BlindState:
        blind = self.blinds.get(uid)
        if blind is None:
            raise ServiceValidationError("Unknown blind")
        return blind

    async def async_move(self, uid: str, position: int) -> None:
        blind = self._blind(uid)
        position = int(position)
        blind.target, blind.target_at = position, dt_util.utcnow()
        direction = None
        if blind.position is not None and position != blind.position:
            direction = "opening" if position > blind.position else "closing"
        await self._send(blind, "move", {"position": position}, direction=direction)

    async def async_stop_blind(self, uid: str) -> None:
        blind = self._blind(uid)
        blind.target = None  # a stop part way is what the user wanted
        await self._send(blind, "stop", {})

    async def async_favorite(self, uid: str) -> None:
        blind = self._blind(uid)
        blind.target = None
        await self._send(blind, "favorite", {})

    async def async_pair(self, seconds: int = 60, node: str | None = None) -> None:
        await self.async_call("pair", {"seconds": int(seconds)}, node)

    async def async_limit(self, uid: str, step: str) -> None:
        """Limit setup step (checked here for a clear message, and again in the firmware).

        The whole setup runs through one controller: two controllers each tracking the adjust mode would fight.
        """
        blind = self._blind(uid)
        others = [b for b in self.blinds.values() if b.adjust and b.uid != uid]
        if step.startswith("adjust_"):
            if others:
                raise ServiceValidationError(f"{self.blind_name(others[0])} is in limit setup: save its limit first")
            if blind.adjust:
                raise ServiceValidationError("Already adjusting a limit: save it first")
            if blind.operation != "idle":
                raise ServiceValidationError("The blind is moving: stop it first")
        elif step == "save_favorite":
            if blind.adjust:
                raise ServiceValidationError("Save the limit first")
        elif not blind.adjust:
            raise ServiceValidationError("Press 'Adjust top limits' or 'Adjust bottom limits' first")
        node = blind.adjust_node if blind.adjust and blind.adjust_node in blind.routes else None
        used = await self._send(blind, "limit", {"step": step}, node=node)
        if step.startswith("adjust_"):
            blind.adjust_node = used

    async def async_delete_route(self, blind: BlindState, node: str) -> None:
        route = blind.routes.get(node)
        if route is not None:
            await self.async_call("delete_blind", {"alias": route.alias, "confirm_alias": route.alias}, node)

    async def async_delete(self, uid: str) -> None:
        """Unpair the blind from every controller (the motor keeps its limits)."""
        blind = self._blind(uid)
        for node in list(blind.routes):
            if node in self.controllers:
                try:
                    await self.async_delete_route(blind, node)
                except HomeAssistantError as err:
                    _LOGGER.warning("Could not remove %s from %s: %s", self.blind_name(blind), node, err)

    @callback
    def set_preferred(self, uid: str, node: str | None) -> None:
        blind = self._blind(uid)
        blind.preferred = node if node in self.controllers else None
        blind.order = []  # re-rank from scratch, no hysteresis
        self.rank(blind)
        self._update_via(blind)
        self._save()
        self._notify_update(blind)

    @callback
    def link_route(self, uid: str, node: str, alias: str) -> None:
        """Attach radio ID `alias` on controller `node` to a blind (it is the same motor).

        A blind that existed only through that radio ID (created when the controller reported it) is merged in.
        """
        blind = self._blind(uid)
        other_uid = self._index.get((node, alias))
        if other_uid and other_uid != uid:
            other = self.blinds[other_uid]
            del other.routes[node]
            if not other.routes:
                self._drop_blind(other)
        old = blind.routes.get(node)
        if old and old.alias != alias:
            self.retired.setdefault(node, set()).add(old.alias)
        self.retired.get(node, set()).discard(alias)
        blind.routes[node] = Route(alias=alias)
        self._reindex()
        self.rank(blind)
        self._save()
        self._notify_update(blind)
        _LOGGER.info("%s: radio ID %s on %s linked", self.blind_name(blind), alias, node)

    @callback
    def unlink_route(self, uid: str, node: str) -> str | None:
        blind = self._blind(uid)
        if node not in blind.routes:
            raise ServiceValidationError(f"{self.blind_name(blind)} has no radio ID on {node}")
        if len(blind.routes) == 1:
            raise ServiceValidationError("That is the blind's only controller: delete the blind instead")
        alias = blind.routes.pop(node).alias
        self.retired.setdefault(node, set()).add(alias)
        if blind.preferred == node:
            blind.preferred = None
        self._reindex()
        self.rank(blind)
        self._update_via(blind)
        self._save()
        self._notify_update(blind)
        return alias

    # ---------- devices ----------

    def device_identifier(self, uid: str) -> tuple[str, str]:
        return (DOMAIN, f"{self.node}_{uid}")

    def uids(self) -> list[str]:
        return list(self.blinds)

    def by_uid(self, uid: str) -> BlindState | None:
        return self.blinds.get(uid)

    def find(self, node: str, alias: str) -> BlindState | None:
        uid = self._index.get((node, alias))
        return self.blinds.get(uid) if uid else None

    def _new_uid(self, alias: str) -> str:
        """A permanent identity for a newly paired blind: its first radio ID, unless that was ever used."""
        used = set(self.blinds)
        dev_reg = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(dev_reg, self.entry.entry_id):
            used |= {i for d, i in device.identifiers if d == DOMAIN}
        uid = alias
        while uid in used or f"{self.node}_{uid}" in used:
            uid = f"{alias}-{secrets.token_hex(2)}"  # radio boards reuse freed IDs
        return uid

    def find_device(self, uid: str) -> dr.DeviceEntry | None:
        dev_reg = dr.async_get(self.hass)
        ident = self.device_identifier(uid)
        for device in dr.async_entries_for_config_entry(dev_reg, self.entry.entry_id):
            if ident in device.identifiers:
                return device
        return None

    def name_blind(self, uid: str, name: str, area_id: str | None) -> bool:
        """Set the blind's device name and area, and rename its entity IDs to match."""
        device = self.find_device(uid)
        if device is None:
            return False
        dr.async_get(self.hass).async_update_device(device.id, name_by_user=name, area_id=area_id)
        ent_reg = er.async_get(self.hass)
        new_slug = slugify(name)
        for ent in er.async_entries_for_device(ent_reg, device.id):
            domain, _object_id = ent.entity_id.split(".", 1)
            key = ent.unique_id.removeprefix(f"{self.node}_{uid}_")  # cover, battery, rf_signal, ...
            new_object_id = new_slug if key == "cover" else f"{new_slug}_{key}"
            new_id = f"{domain}.{new_object_id}"
            if new_slug and new_id != ent.entity_id and ent_reg.async_get(new_id) is None:
                ent_reg.async_update_entity(ent.entity_id, new_entity_id=new_id)
        return True

    def blind_name(self, blind: BlindState) -> str:
        device = self.find_device(blind.uid)
        return (device and (device.name_by_user or device.name)) or f"Blind {blind.alias}"

    def uid_for_entity(self, entity_id: str) -> str | None:
        """The blind behind any of its entities (e.g. its cover)."""
        ent = er.async_get(self.hass).async_get(entity_id)
        if ent is None or ent.config_entry_id != self.entry.entry_id:
            return None
        prefix = f"{self.node}_"
        for uid in self.blinds:
            if ent.unique_id.startswith(f"{prefix}{uid}_"):
                return uid
        return None

    @callback
    def _add_blind(self, node: str, alias: str, paired: bool = False) -> BlindState | None:
        blind = self.find(node, alias)
        if blind is not None:
            return blind
        if paired:
            self.retired.get(node, set()).discard(alias)  # the radio board gave a freed ID to a new blind
            if self.repair is not None and self.repair["node"] == node and not self.repair.get("alias"):
                self._start_check(node, alias)  # whose motor is it? decided once both reads are in
                return None
        elif alias in self.retired.get(node, set()):
            return None  # an ID replaced by a re-pair, still listed somewhere: not a new blind
        blind = BlindState(uid=self._new_uid(alias), routes={node: Route(alias=alias)})
        self.blinds[blind.uid] = blind
        self._index[(node, alias)] = blind.uid
        self.rank(blind)
        self._save()
        async_dispatcher_send(self.hass, signal_new_blind(self.entry.entry_id), blind.uid)
        return blind

    @callback
    def _drop_blind(self, blind: BlindState) -> None:
        """Forget a blind entirely and remove its HA device."""
        device = self.find_device(blind.uid)
        self.blinds.pop(blind.uid, None)
        self._reindex()
        self._save()
        if device:
            dr.async_get(self.hass).async_remove_device(device.id)

    @callback
    def _remove_route(self, node: str, alias: str) -> None:
        """A controller deleted the radio ID: drop that route, and the blind once it has none left."""
        blind = self.find(node, alias)
        if blind is None:
            return  # e.g. the old ID of a re-paired blind
        del blind.routes[node]
        if blind.preferred == node:
            blind.preferred = None
        if not blind.routes:
            self._drop_blind(blind)
            return
        self._reindex()
        self.rank(blind)
        self._update_via(blind)
        self._save()
        self._notify_update(blind)

    # ---------- events from the controllers ----------

    @staticmethod
    def _battery_from_status(blind: BlindState, b: bytes, now: datetime) -> None:
        """Status b13 is the motor's own battery %: across 18 blinds it tracks the pack voltage on both pack types
        (7.14 V -> 12, 8.16 V -> 100 on 2-cell; 10.29 V -> 5, 12.25 V -> 100 on 3-cell), and it is far more
        honest at the low end than a straight line on the voltage. b1 holds the motor's fault detail."""
        if b[13] > 100:
            return
        blind.motor_pct, blind.fault_b1 = b[13], b[1]
        alert = blind.alerts.get("battery_low")
        if blind.motor_pct <= BATTERY_LOW_PCT:
            if alert is None or alert.get("pct") != blind.motor_pct:
                blind.alerts["battery_low"] = {
                    "code": f"motor reports {blind.motor_pct} % ({blind.volts or '?'} V): charge it",
                    "at": alert["at"] if alert else now, "pct": blind.motor_pct, "b1": f"0x{b[1]:02X}",
                }
                if alert is None:
                    _LOGGER.warning("Blind %s battery too low to open: motor reports %s %%, %s V, b1 0x%02X",
                                    blind.alias, blind.motor_pct, blind.volts, b[1])
        elif alert is not None and blind.motor_pct >= BATTERY_OK_PCT:
            blind.alerts.pop("battery_low", None)

    @staticmethod
    def _check_arrival(blind: BlindState) -> None:
        """Stops-short watch: the motor stopped on its own away from where HA sent it.

        Seen on a DM25LEUS (2026-12-01): the motor kept a travel window (27-94 % of its limits) that limit
        saves did not clear; only a factory reset did. This flags it the day it starts.
        """
        target, blind.target = blind.target, None
        if target is None or blind.position is None or blind.adjust or not blind.target_at:
            return
        if (dt_util.utcnow() - blind.target_at).total_seconds() > STOPS_SHORT_WINDOW_S:
            return
        if abs(blind.position - target) <= STOPS_SHORT_TOLERANCE:
            blind.alerts.pop("stops_short", None)  # it reached the target: the fault is gone
        elif "obstacle" not in blind.alerts:
            low = blind.motor_pct is not None and blind.motor_pct <= 2 * BATTERY_LOW_PCT
            blind.alerts["stops_short"] = {
                "code": f"sent to {target} %, stopped at {blind.position} %"
                + (f" (battery {blind.motor_pct} %: charge it first)" if low else ""),
                "at": dt_util.utcnow(),
            }
            _LOGGER.warning("Blind %s stopped short: sent to %s %%, stopped at %s %%", blind.alias, target, blind.position)

    def _recent_cmd(self, blind: BlindState, seconds: float) -> dict | None:
        cmd = blind.cmd
        if cmd and (dt_util.utcnow() - cmd["at"]).total_seconds() <= seconds:
            return cmd
        return None

    @callback
    def _handle_event(self, event: Event) -> None:
        node = event.data.get("controller")
        if node not in self.controllers:
            return
        etype = event.data.get("type", "")
        alias = event.data.get("alias", "")
        try:
            data = json.loads(event.data.get("data") or "{}")
        except ValueError:
            _LOGGER.warning("Bad event data from %s: %s", node, event.data)
            return

        if etype == "aliases":
            if data.get("radio"):
                self.radio_versions[node] = data["radio"]
            for a in data.get("aliases", []):
                if not self._is_checking(node, a):
                    self._add_blind(node, a)
            # The controller (re)connected: it may have rebooted and forgotten which blinds are standby.
            self._standby_sent = {k: v for k, v in self._standby_sent.items() if k[0] != node}
            for b in self.blinds.values():
                if node in b.routes:
                    self._sync_standby(b)
            return
        if etype == "pairing":
            # The controller's own "Pairing status" entity shows this. A re-pair ends with the pairing window:
            # "Timed out" at once; "Ready" (stopped) after 3 s, since the controller also says "Ready" just
            # before it reports a motor that joined.
            if self.repair is not None and self.repair["node"] == node and not self.repair.get("alias"):
                state = data.get("state", "")
                if state == "Timed out":
                    self._repair_timeout(None, "the controller's pairing window ended")
                elif state == "Ready":
                    uid = self.repair["uid"]

                    @callback
                    def _stopped(_now) -> None:
                        if self.repair and self.repair["uid"] == uid and not self.repair.get("alias"):
                            self._repair_timeout(None, "pairing was stopped")

                    async_call_later(self.hass, 3, _stopped)
            return
        if not alias:
            return
        if etype == "deleted":
            if self._is_checking(node, alias):
                self._repair_timeout(None, f"{alias} was removed from {short_name(node)}")
            self._remove_route(node, alias)
            return
        if self._is_checking(node, alias):
            self._check_reading(etype, data)  # the motor that joined: read it before deciding whose it is
            return

        if etype == "paired" and self.repair is not None and self.repair["node"] == node:
            known = self.find(node, alias)
            if known is not None:
                self._repair_known(node, alias, known)  # the motor joined with an ID the controller already had
        blind = self._add_blind(node, alias, paired=etype == "paired")
        if blind is None:
            return
        route = blind.routes[node]
        now = dt_util.utcnow()

        if etype == "status":
            real_reply = "rssi" in data or data.get("flags", -1) >= 0
            if data.get("pos", -1) >= 0:
                blind.position = int(data["pos"])
            prev_op = blind.operation
            op = data.get("op", blind.operation)
            if op in ("opening", "closing"):
                # Each controller guesses the direction from the last position *it* saw, which is stale when
                # another controller moved the blind. A move HA sent knows its direction.
                cmd = self._recent_cmd(blind, DIRECTION_WINDOW_S)
                if cmd and cmd.get("dir"):
                    op = cmd["dir"]
            blind.operation = op
            if "volt" in data:
                blind.volts = float(data["volt"])
            raw = data.get("raw")
            if isinstance(raw, str) and len(raw) == 32 and data.get("flags", -1) >= 0 \
                    and not int(data["flags"]) & FLAG_MOVING:
                self._battery_from_status(blind, bytes.fromhex(raw), now)
            if "rssi" in data:
                route.rssi = int(data["rssi"])
            if data.get("flags", -1) >= 0 and not int(data["flags"]) & FLAG_MOVING:
                # Only reads at rest can be compared (a motor that just paired reports "moving" for a moment).
                route.fp = _fp_from(data, now)
                if self.repair and self.repair.get("alias") and self.repair["uid"] == blind.uid:
                    self.hass.loop.call_soon(self._try_decide)  # a fresh read of the blind a motor joined for
            if data.get("flags", -1) >= 0:
                blind.flags = int(data["flags"])
                settling = blind.saved_at and (now - blind.saved_at).total_seconds() < SAVE_SETTLE_S
                if settling and not data.get("adjust"):
                    blind.flags |= FLAG_UPPER_SET | FLAG_LOWER_SET  # echoed save: some motors lag a few minutes
            if "adjust" in data and (blind.adjust_node is None or blind.adjust_node == node):
                if blind.adjust and not data["adjust"] and data.get("flags", -1) < 0 and blind.flags is not None:
                    # Just saved: the motor sets the limit bits again; show "Set" until the next read confirms.
                    blind.flags |= FLAG_UPPER_SET | FLAG_LOWER_SET
                blind.adjust = data["adjust"]
                if not blind.adjust:
                    blind.adjust_node = None
            if blind.flags is not None and blind.flags & FLAG_OBSTACLE and "obstacle" not in blind.alerts:
                # The motor stopped on an obstacle without an Ecr/Eor reply (seen after rapid commands).
                blind.alerts["obstacle"] = {"code": "flag40", "at": now}
                _LOGGER.warning("Blind %s stopped on an obstacle (status flag 0x40) at %s %%", alias, blind.position)
            if "rssi" in data and prev_op in ("opening", "closing") and blind.operation == "idle":
                self._check_arrival(blind)
            if real_reply:
                route.last_ok = now
                na = blind.alerts.get("not_paired")
                if na and na.get("node") in (None, node):
                    blind.alerts.pop("not_paired", None)  # it answered over the air, so this board knows it
                if blind.operation in ("opening", "closing") or (blind.flags or 0) & FLAG_MOVING:
                    for kind in ("obstacle", "power", "motor_fault"):
                        blind.alerts.pop(kind, None)  # moving again: the earlier fault is over
                # Moves poll every 5 s: keep "Last seen" to one update a minute so the logbook stays readable.
                if blind.last_seen is None or (now - blind.last_seen).total_seconds() >= LAST_SEEN_MIN_S:
                    blind.last_seen = now
                self.rank(blind)
        elif etype == "model":
            if data.get("model") and data["model"] != blind.model:
                blind.model = data["model"]
                self._save()
                device = self.find_device(blind.uid)
                if device:
                    dr.async_get(self.hass).async_update_device(device.id, model=blind.model)
        elif etype == "saved":
            if data.get("what") in ("top", "bottom"):
                blind.saves += 1
                blind.saved_at = now
            _LOGGER.info("%s %s: %s save acknowledged by the motor", node, alias, data.get("what"))
        elif etype == "error":
            code = data.get("code", "?")
            was_primary = blind.primary == node
            counted = True
            if code in MISSED_CODES:
                route.missed += 1
                route.last_fail = now
                resent = self._failover(blind, node)
                # A miss counts against the blind only when no other controller stood in: through its main
                # route, no failover, and no other controller heard the blind recently. Misses of one controller
                # alone show on that controller (Radio ID / Missed replies attributes).
                others_ok = any(
                    r.last_ok and (now - r.last_ok).total_seconds() < OTHER_ROUTE_OK_S
                    for n, r in blind.routes.items() if n != node
                )
                counted = was_primary and not resent and not others_ok
                self.rank(blind)
            if counted:
                blind.last_error = code
                blind.errors[code] = blind.errors.get(code, 0) + 1
                blind.last_error_at = now
            for kind, codes in ALERT_CODES.items():
                if code in codes:
                    blind.alerts[kind] = {"code": code, "at": now, "node": node}
            _LOGGER.info("%s %s: radio reply %s", node, alias, code)
        elif etype == "refused":
            _LOGGER.warning("%s %s: command refused by the controller (%s)", node, alias, data.get("reason"))
        self._notify_update(blind)

    # ---------- re-pair / add a controller: a pairing window for one blind ----------

    def repair_pending(self, uid: str) -> dict | None:
        return self.repair if self.repair and self.repair["uid"] == uid else None

    def add_candidates(self, blind: BlindState) -> list[str]:
        """Controllers this blind could also be paired with."""
        return [n for n in self.controllers if n not in blind.routes]

    @staticmethod
    def limits_missing(blind: BlindState) -> bool:
        """True while the motor has no top or bottom limit, or is in limit setup (e.g. just factory reset: it
        starts in top-limit mode). Such a motor treats P presses as limit setup, so a second controller can't
        be paired until both limits are saved (seen 2026-12-08). Unknown flags (no reply yet) count as set."""
        if blind.adjust:
            return True
        if blind.flags is None:
            return False
        return not (blind.flags & FLAG_UPPER_SET and blind.flags & FLAG_LOWER_SET)

    async def async_repair(self, uid: str) -> None:
        """Re-pair through the blind's main controller: whatever joins becomes this blind (same HA device).

        Pressed again while it waits: cancel.
        """
        blind = self._blind(uid)
        node = blind.primary or self.node
        await self._start_window(blind, node, "replace")

    async def async_add_controller(self, uid: str, node: str | None = None) -> None:
        """Pair this blind with a controller it isn't paired with yet (backup route). Pressed again: cancel."""
        blind = self._blind(uid)
        pending = self.repair_pending(uid)
        if pending and pending["mode"] == "add":
            await self._start_window(blind, pending["node"], "add")  # cancels
            return
        candidates = [n for n in self.add_candidates(blind) if self.controller_online(n)]
        if not candidates:
            raise ServiceValidationError("This blind is already paired with every online controller")
        if self.limits_missing(blind):
            raise ServiceValidationError(
                "Set this blind's top and bottom limits first (Adjust top limits / Adjust bottom limits, then Write "
                "limits). A motor without limits doesn't pair a second controller."
            )
        await self._start_window(blind, node if node in candidates else candidates[0], "add")

    async def _start_window(self, blind: BlindState, node: str, mode: str) -> None:
        uid = blind.uid
        if any(b.adjust for b in self.blinds.values()):
            raise ServiceValidationError("A blind is in limit setup: save its limit first")
        pending = self.repair_pending(uid)
        if pending is not None:
            # Pressed again while waiting: cancel.
            await self.async_call("stop_pairing", {}, pending["node"])
            self._repair_timeout(None, "cancelled")
            return
        if self.repair is not None:
            other = self.blinds.get(self.repair["uid"])
            raise ServiceValidationError(f"Already pairing for {other and self.blind_name(other)}: wait for it")
        self.repair = {
            "uid": uid, "node": node, "mode": mode,
            "until": dt_util.utcnow() + timedelta(seconds=REPAIR_SECONDS + 10),
        }
        blind.repair_result = None
        if self._repair_timer:
            self._repair_timer()
        self._repair_timer = async_call_later(self.hass, REPAIR_SECONDS + 10, self._repair_timeout)
        self._notify_update(blind)
        _LOGGER.info("%s %s on %s: pairing for %s s", "Re-pair" if mode == "replace" else "Add controller",
                     self.blind_name(blind), node, REPAIR_SECONDS)
        try:
            await self.async_pair(REPAIR_SECONDS, node)
        except HomeAssistantError:
            self._repair_timeout(None, f"{node} is offline")
            raise

    @callback
    def _repair_timeout(self, _now, why: str | None = None) -> None:
        if self._repair_timer:
            self._repair_timer()
        self._repair_timer = None
        if self.repair is None:
            return
        repair, self.repair = self.repair, None
        blind = self.blinds.get(repair["uid"])
        if repair.get("alias"):
            # Stopped while checking a motor that had joined: keep it, but as its own blind.
            node, alias = repair["node"], repair["alias"]
            new = self._add_blind(node, alias)
            if new is not None:
                self._seed_route(new, node, repair)
            if blind:
                blind.repair_result = (
                    f"{_now_hm()}: check stopped ({why}): {alias} on {short_name(node)} kept as a separate blind"
                )
                self._notify_update(blind)
            return
        if blind:
            blind.repair_result = f"{_now_hm()}: no motor joined ({why or f'{REPAIR_SECONDS} s passed'})"
            self._notify_update(blind)
            _LOGGER.info("Pairing window for %s ended: no motor joined", self.blind_name(blind))

    @callback
    def _finish_window(self) -> BlindState | None:
        uid = self.repair["uid"] if self.repair else None
        self.repair = None
        if self._repair_timer:
            self._repair_timer()
            self._repair_timer = None
        return self.blinds.get(uid) if uid else None

    @callback
    def _repair_known(self, node: str, alias: str, other: BlindState) -> None:
        """The motor joined with a radio ID this controller already had."""
        mode = self.repair["mode"] if self.repair else "replace"
        blind = self._finish_window()
        if blind is None:
            return
        where = short_name(node)
        if other is blind:
            blind.repair_result = f"{_now_hm()}: joined {where} as {alias} (unchanged)"
        elif mode == "add" and len(other.routes) == 1 and node not in blind.routes and any(
            fp_match(o.fp, b.fp) for o in other.routes.values() for b in blind.routes.values()
        ):
            # Zone blind that is really this motor (paired on that controller earlier, same status): merge it in.
            self.link_route(blind.uid, node, alias)
            blind.repair_result = f"{_now_hm()}: joined {where} as {alias} (merged {self.blind_name(other)})"
        else:
            blind.repair_result = (
                f"{_now_hm()}: a motor joined {where} as {alias}, which is {self.blind_name(other)}: nothing changed"
            )
        _LOGGER.info("%s: %s", self.blind_name(blind), blind.repair_result)
        self._notify_update(blind)

    # A new radio ID joined a window HA opened for one blind. Before it becomes that blind's route, check it is
    # the same motor: someone may have pressed P on a different blind's remote (that motor would then be driven
    # as this blind). The new ID is read through its controller, the blind is read again through its other
    # controllers, and the two status reads are compared (fp_match).

    def _is_checking(self, node: str, alias: str) -> bool:
        r = self.repair
        return bool(r and r.get("alias") == alias and r["node"] == node)

    @callback
    def _start_check(self, node: str, alias: str) -> None:
        repair = self.repair
        repair.update({"alias": alias, "joined_at": dt_util.utcnow(), "fp": None, "model": None, "rssi": None})
        blind = self.blinds.get(repair["uid"])
        if self._repair_timer:
            self._repair_timer()

        @callback
        def _tick(final: bool, _now) -> None:
            if self.repair is repair:  # not a later window
                self._try_decide(force=True, final=final)

        # partial of a @callback: HA runs it in the event loop (a plain lambda would run in a worker thread,
        # where creating tasks or adding entities is refused: 2026-12-08 bug).
        self._repair_timer = async_call_later(self.hass, JOIN_GIVE_UP_S, functools.partial(_tick, True))
        for delay in range(JOIN_CHECK_S, JOIN_GIVE_UP_S - 5, JOIN_REPOLL_S):  # 12, 27, 42, 57, 72 s
            async_call_later(self.hass, delay, functools.partial(_tick, False))
        if blind is None:
            return
        blind.repair_result = f"{_now_hm()}: a motor joined {short_name(node)} as {alias}: checking it is this blind..."
        _LOGGER.info("%s: %s joined %s, checking it is the same motor", self.blind_name(blind), alias, node)
        self._notify_update(blind)
        # Read the blind again through the controllers it already has (the new ID is read by its controller).
        for n, route in blind.routes.items():
            if n in self.controllers and self.controller_online(n):
                self.hass.async_create_task(self._poll_quietly(n, route.alias))

    # ---------- manual merge: two HA blinds that are really one motor (one radio ID on each controller) ----------

    def merge_conflict(self, keep_uid: str, merge_uid: str) -> str | None:
        """Why these two blinds can't be merged, or None. A motor has one radio ID per controller, so two blinds
        that both have an ID on the same controller are two motors."""
        keep, other = self.blinds.get(keep_uid), self.blinds.get(merge_uid)
        if keep is None or other is None:
            return "unknown blind"
        if keep is other:
            return "same blind"
        shared = set(keep.routes) & set(other.routes)
        if shared:
            return "both have a radio ID on " + ", ".join(short_name(n) for n in shared) + ": they are two motors"
        return None

    async def async_merge_check(self, keep_uid: str, merge_uid: str, wait_s: float = 45,
                                retry_after_s: float = 20) -> tuple[str, str]:
        """Read both blinds now through all their controllers and compare (fp_match).

        Returns (verdict, detail): verdict "strong" / "weak" (same motor), "different", or "no_reply".
        """
        keep, other = self.blinds[keep_uid], self.blinds[merge_uid]
        start = dt_util.utcnow()

        def routes(b: BlindState) -> list[tuple[str, Route]]:
            return [(n, r) for n, r in b.routes.items() if n in self.controllers and self.controller_online(n)]

        def fresh(b: BlindState) -> list[dict]:
            return [r.fp for _n, r in routes(b) if r.fp and r.fp["at"] >= start]

        async def poll_silent() -> None:
            for b in (keep, other):
                for n, r in routes(b):
                    if not (r.fp and r.fp["at"] >= start):
                        await self._poll_quietly(n, r.alias)
                        await asyncio.sleep(0.3)

        await poll_silent()
        loop = asyncio.get_running_loop()
        began, retried = loop.time(), False
        while not (fresh(keep) and fresh(other)) and loop.time() - began < wait_s:
            if not retried and loop.time() - began >= retry_after_s:
                retried = True
                await poll_silent()
            await asyncio.sleep(1)
        a, b = fresh(keep), fresh(other)
        if not a or not b:
            silent = [self.blind_name(x) for x, f in ((keep, a), (other, b)) if not f]
            return "no_reply", "no reading at rest from " + " and ".join(silent)
        verdicts = {fp_match(x, y) for x in a for y in b}
        if keep.model and other.model and keep.model != other.model:
            return "different", f"different motor models ({keep.model} / {other.model})"
        if "strong" in verdicts:
            return "strong", "same motor (full status identical)"
        if "weak" in verdicts:
            return "weak", "same position, flags and battery (a hub without the full status firmware)"
        raw = lambda fs: next((f["raw"] for f in fs if f.get("raw")), None)  # noqa: E731
        return "different", f"the status reads differ ({raw(a)} vs {raw(b)})"

    @callback
    def merge_blinds(self, keep_uid: str, merge_uid: str, how: str) -> None:
        """Move every radio ID of `merge_uid` into `keep_uid` (keeps that blind's device, name, history and Matter
        tile) and remove the other blind's HA device. Nothing is sent to the motors or the radio boards."""
        if (why := self.merge_conflict(keep_uid, merge_uid)) is not None:
            raise ServiceValidationError(f"Can't merge: {why}")
        keep, other = self.blinds[keep_uid], self.blinds[merge_uid]
        name = self.blind_name(other)
        moved = [(n, r) for n, r in other.routes.items()]
        if not keep.model and other.model:
            keep.model = other.model
        for n, r in moved:
            fp, rssi, last_ok = r.fp, r.rssi, r.last_ok
            self.link_route(keep_uid, n, r.alias)  # drops `other` once its last route is moved
            new = keep.routes[n]
            new.fp, new.rssi, new.last_ok = fp, rssi, last_ok
        ids = ", ".join(f"{r.alias} on {short_name(n)}" for n, r in moved)
        keep.repair_result = f"{_now_hm()}: merged {name} ({ids}) into this blind ({how})"
        _LOGGER.warning("%s: merged %s (%s), %s", self.blind_name(keep), name, ids, how)
        self.rank(keep)
        self._update_via(keep)
        self._save()
        self._notify_update(keep)

    async def async_check_routes(self, wait_s: float = 45, retry_after_s: float = 20) -> dict:
        """Audit: read every blind paired with more than one controller through each of them now, and say
        whether the reads are the same motor. Waits until every route has answered (up to `wait_s`); routes still
        silent after `retry_after_s` are asked once more (each hub works through its queue one blind at a time,
        and a busy moment gives a single "no answer")."""
        start = dt_util.utcnow()
        multi = [b for b in self.blinds.values() if len(b.routes) > 1]

        def silent() -> list[tuple[str, str]]:
            return [
                (n, r.alias) for b in multi for n, r in b.routes.items()
                if n in self.controllers and self.controller_online(n) and not (r.fp and r.fp["at"] >= start)
            ]

        for n, alias in silent():
            await self._poll_quietly(n, alias)
            await asyncio.sleep(0.3)  # the radio is half duplex: don't flood it
        loop = asyncio.get_running_loop()
        began, retried = loop.time(), False
        while silent() and loop.time() - began < wait_s:
            if not retried and loop.time() - began >= retry_after_s:
                retried = True
                for n, alias in silent():
                    await self._poll_quietly(n, alias)
                    await asyncio.sleep(0.3)
            await asyncio.sleep(1)
        report: dict[str, dict] = {}
        for b in multi:
            reads = {n: r.fp for n, r in b.routes.items() if r.fp and r.fp["at"] >= start}
            missing = [short_name(n) for n in b.routes if n not in reads]
            nodes = list(reads)
            verdicts = {fp_match(reads[nodes[0]], reads[n]) for n in nodes[1:]} if len(nodes) > 1 else set()
            if missing:
                verdict = "no reply from " + ", ".join(missing)
            elif None in verdicts:
                verdict = "MISMATCH: these radio IDs are different motors (or it moved during the check)"
            elif "weak" in verdicts:
                verdict = "same position and battery (flash both hubs for the full check)"
            else:
                verdict = "same motor"
            report[self.blind_name(b)] = {
                "verdict": verdict,
                "routes": {short_name(n): r.alias for n, r in b.routes.items()},
            }
            log = _LOGGER.warning if verdict.startswith("MISMATCH") else _LOGGER.info
            log("Route check %s: %s", self.blind_name(b), verdict)
        return report

    async def _poll_quietly(self, node: str, alias: str) -> None:
        try:
            await self.async_call("poll", {"alias": alias}, node)
        except HomeAssistantError as err:
            _LOGGER.debug("Poll of %s on %s failed: %s", alias, node, err)

    @callback
    def _check_reading(self, etype: str, data: dict) -> None:
        repair = self.repair
        if etype == "status":
            if "rssi" in data:
                repair["rssi"] = int(data["rssi"])
            if data.get("flags", -1) >= 0:
                fp = _fp_from(data, dt_util.utcnow())
                if not (fp["flags"] & FLAG_MOVING):
                    repair["fp"] = fp
                    self._try_decide()
        elif etype == "model" and data.get("model"):
            repair["model"] = data["model"]

    def _fresh_reads(self, blind: BlindState, since: datetime) -> list[dict]:
        return [r.fp for r in blind.routes.values() if r.fp and r.fp["at"] >= since]

    def _matching_blinds(self, fp: dict, model: str | None) -> tuple[list[BlindState], str]:
        """Known blinds whose last read through any controller matches `fp` (strong matches win over weak)."""
        strong, weak = [], []
        for b in self.blinds.values():
            if model and b.model and model != b.model:
                continue
            kinds = {fp_match(fp, r.fp) for r in b.routes.values()}
            if "strong" in kinds:
                strong.append(b)
            elif "weak" in kinds:
                weak.append(b)
        return (strong, "strong") if strong else (weak, "weak")

    @callback
    def _try_decide(self, force: bool = False, final: bool = False) -> None:
        repair = self.repair
        if not repair or not repair.get("alias"):
            return
        blind = self.blinds.get(repair["uid"])
        if blind is None:
            self._finish_window()
            return
        fp = repair["fp"]
        fresh = self._fresh_reads(blind, repair["joined_at"])
        others_online = any(self.controller_online(n) for n in blind.routes if n in self.controllers)
        if fp is not None:
            matches, _ = self._matching_blinds(fp, repair["model"])
            # Decide early only on a positive answer: it is this blind, or (with a fresh read of this blind
            # that differs) another known blind. A mismatch may just be two reads a moment apart.
            if blind in matches or (fresh and matches) or not others_online:
                self._decide(blind, repair, bool(fresh))
                return
        if final:
            self._decide(blind, repair, bool(fresh))
            return
        if force:
            # No agreement yet: read both sides again (every JOIN_REPOLL_S), decide by JOIN_GIVE_UP_S at the latest.
            repair["repolled"] = repair.get("repolled", 0) + 1
            self.hass.async_create_task(self._poll_quietly(repair["node"], repair["alias"]))
            for n, route in blind.routes.items():
                if n in self.controllers and self.controller_online(n):
                    self.hass.async_create_task(self._poll_quietly(n, route.alias))

    @callback
    def _decide(self, blind: BlindState, repair: dict, answered: bool) -> None:
        node, alias, mode, fp = repair["node"], repair["alias"], repair["mode"], repair["fp"]
        self._finish_window()
        where, name = short_name(node), self.blind_name(blind)
        matches, strength = self._matching_blinds(fp, repair["model"]) if fp else ([], "")
        others = [b for b in matches if b is not blind and node not in b.routes]
        if blind in matches and not (strength == "weak" and len(matches) > 1):
            if len(matches) > 1:
                _LOGGER.warning("%s: %s also looks like %s; trusting the blind it was paired for", name, alias,
                                ", ".join(self.blind_name(b) for b in matches if b is not blind))
            self._attach(blind, node, alias, mode, repair, checked=strength)
            return
        if len(others) == 1 and len(matches) == 1:
            other = others[0]
            self.link_route(other.uid, node, alias)
            self._seed_route(other, node, repair)
            blind.repair_result = (
                f"{_now_hm()}: the motor that joined {where} as {alias} is {self.blind_name(other)}, not this "
                f"blind (P pressed on another remote?). It was added to {self.blind_name(other)} instead. "
                f"Try again and press P on this blind's own remote."
            )
            _LOGGER.warning("%s: %s on %s is %s: linked there instead", name, alias, node, self.blind_name(other))
            self._notify_update(blind)
            return
        if mode == "replace" and not answered and not matches:
            # The blind did not answer through any other controller (the usual reason to re-pair) and the new ID
            # matches no other known blind: take it as this blind.
            self._attach(blind, node, alias, mode, repair, checked=None)
            return
        # Different motor, or no way to tell: keep it apart rather than drive the wrong blind.
        new = self._add_blind(node, alias)
        if new is not None:
            self._seed_route(new, node, repair)
        why = (
            "it matches more than one blind (" + ", ".join(self.blind_name(b) for b in matches) + ")"
            if len(matches) > 1
            else "it does not match this blind's own reading" if fp and answered
            else "this blind did not answer its other controller, so it could not be checked" if fp
            else f"the new ID did not answer through {where}"
        )
        blind.repair_result = (
            f"{_now_hm()}: a motor joined {where} as {alias}, but {why}. It was added as a separate blind "
            f"({alias}). If it really is this blind, delete that one and pair again, or use "
            f"dooya_local.link_radio_id."
        )
        _LOGGER.warning(
            "%s: %s on %s not linked: %s. New ID read: %s; this blind's reads: %s", name, alias, node, why,
            fp and (fp.get("raw") or fp), [r.fp and (r.fp.get("raw") or r.fp) for r in blind.routes.values()],
        )
        self._notify_update(blind)

    @callback
    def _seed_route(self, blind: BlindState, node: str, repair: dict) -> None:
        route = blind.routes.get(node)
        if route is None:
            return
        route.fp = repair.get("fp")
        if repair.get("rssi") is not None:
            route.rssi = repair["rssi"]
            route.last_ok = dt_util.utcnow()
        if repair.get("model") and not blind.model:
            blind.model = repair["model"]
            self._save()

    @callback
    def _attach(self, blind: BlindState, node: str, alias: str, mode: str, repair: dict, checked: str | None) -> None:
        """The joined radio ID is this blind: add it as a route (add) or let it take over (replace)."""
        where = short_name(node)
        note = " (checked: same motor)" if checked == "strong" else (
            " (checked: same position and battery)" if checked == "weak" else "")
        old_route = blind.routes.get(node)
        if mode == "replace" and old_route is not None:
            old = old_route.alias
            blind.old_aliases.append(old)
            self.retired.setdefault(node, set()).add(old)
            blind.flags = None
            blind.adjust = ""
            blind.adjust_node = None
            blind.alerts.clear()
            blind.model = None  # read again from the motor (it may be a replacement)
            blind.repair_result = f"{_now_hm()}: joined {where} as new radio ID {alias} (was {old}){note}"
            _LOGGER.warning("Re-pair: %s now uses radio ID %s on %s (was %s)%s", self.blind_name(blind), alias, node,
                            old, note)
            self.hass.async_create_task(self._forget_old_id(node, old))
        else:
            blind.repair_result = f"{_now_hm()}: now also paired with {where} as {alias}{note}"
            _LOGGER.warning("%s is now also paired with %s as %s%s", self.blind_name(blind), node, alias, note)
        blind.routes[node] = Route(alias=alias)
        self._seed_route(blind, node, repair)
        self._reindex()
        self.rank(blind)
        self._save()
        device = self.find_device(blind.uid)
        if device:
            dr.async_get(self.hass).async_update_device(device.id, serial_number=blind.alias)
        self._notify_update(blind)

    async def _forget_old_id(self, node: str, old: str) -> None:
        """Drop the replaced ID from the controller and its radio board (the motor no longer uses it)."""
        try:
            await self.async_call("stop_pairing", {}, node)
            await self.async_call("delete_blind", {"alias": old, "confirm_alias": old}, node)
        except HomeAssistantError as err:
            _LOGGER.warning("Could not remove old radio ID %s from %s: %s", old, node, err)

    @callback
    def _log_result(self, blind: BlindState) -> None:
        """Each pairing-window result goes to HA's logbook once, on the blind's Radio ID entity, so it can be
        read later (Logbook, or the blind's device page > Activity); the attribute shows only the latest."""
        text = blind.repair_result
        if not text or text.endswith("...") or self._logged_results.get(blind.uid) == text:
            return
        self._logged_results[blind.uid] = text
        message = text.split(": ", 1)[1] if text[:2].isdigit() and ": " in text else text  # drop "HH:MM: "
        entity_id = er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"{self.node}_{blind.uid}_radio_id")
        self.hass.bus.async_fire(
            "logbook_entry",
            {"name": self.blind_name(blind), "message": message, "domain": DOMAIN, "entity_id": entity_id},
        )
        _LOGGER.info("Pairing result for %s: %s", self.blind_name(blind), message)

    @callback
    def _notify_update(self, blind: BlindState) -> None:
        self._log_result(blind)
        async_dispatcher_send(self.hass, signal_update(self.entry.entry_id, blind.uid))
        async_dispatcher_send(self.hass, signal_update(self.entry.entry_id, ANY_BLIND))


def _now_hm() -> str:
    return dt_util.now().strftime("%H:%M")
