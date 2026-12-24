"""Offline test of dooya_local's same-motor check (pairing windows), with fake Home Assistant modules.

Run:  python tests/test_pairing_logic.py
The fakes are strict where HA is: timer targets must run in the event loop (a @callback or a partial of one),
and dispatcher / task calls made from a timer are checked the same way.
"""
import asyncio
import datetime as _dt
import functools
import json
import os
import sys
import types

# ---------------- fake homeassistant ----------------
LOGBOOK, TIMERS = [], []
IN_WORKER = [False]


def callback(f):
    f._hass_callback = True
    return f


def _runs_in_loop(fn):
    while isinstance(fn, functools.partial):
        fn = fn.func
    return getattr(fn, "_hass_callback", False) or getattr(getattr(fn, "__func__", None), "_hass_callback", False)


def async_call_later(hass, delay, fn):
    t = {"delay": delay, "fn": fn, "on": True, "loop": _runs_in_loop(fn)}
    TIMERS.append(t)

    def cancel():
        t["on"] = False

    return cancel


def _loop_only(name):
    def f(*a, **k):
        if IN_WORKER[0]:
            raise RuntimeError(f"{name} called from a thread other than the event loop")
    return f


def mod(name, **kw):
    m = types.ModuleType(name)
    m.__dict__.update(kw)
    sys.modules[name] = m
    return m


class HAErr(Exception):
    pass


class SVErr(HAErr):
    pass


for n in ["homeassistant", "homeassistant.components", "homeassistant.helpers", "homeassistant.util"]:
    mod(n)
mod("homeassistant.components.persistent_notification", async_dismiss=lambda *a: None)
mod("homeassistant.config_entries", ConfigEntry=object)
mod("homeassistant.core", Event=object, HomeAssistant=object, callback=callback)
mod("homeassistant.exceptions", HomeAssistantError=HAErr, ServiceValidationError=SVErr)
mod("homeassistant.helpers.device_registry",
    async_get=lambda h: types.SimpleNamespace(async_update_device=lambda *a, **k: None,
                                              async_remove_device=lambda *a: None),
    async_entries_for_config_entry=lambda r, e: [])
mod("homeassistant.helpers.entity_registry",
    async_get=lambda h: types.SimpleNamespace(async_get_entity_id=lambda d, p, u: "sensor." + u.lower()),
    async_entries_for_device=lambda *a: [])
mod("homeassistant.helpers.dispatcher", async_dispatcher_send=_loop_only("async_dispatcher_send"))
mod("homeassistant.helpers.event", async_call_later=async_call_later)


class Store:
    def __init__(self, *a):
        pass

    def async_delay_save(self, *a):
        pass


mod("homeassistant.helpers.storage", Store=Store)
NOW = [_dt.datetime(2026, 12, 8, 12, 0, 0, tzinfo=_dt.timezone.utc)]
mod("homeassistant.util.dt", utcnow=lambda: NOW[0], now=lambda: NOW[0])
mod("homeassistant.util", slugify=lambda s: s, dt=sys.modules["homeassistant.util.dt"])

sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_components"))
pkg = types.ModuleType("dooya_local")
pkg.__path__ = [sys.path[0] + "/dooya_local"]
sys.modules["dooya_local"] = pkg
import importlib  # noqa: E402

hubm = importlib.import_module("dooya_local.hub")


class Loop:
    def call_soon(self, fn, *a):
        fn(*a)


class Hass:
    loop = Loop()
    services = types.SimpleNamespace(has_service=lambda *a: True)
    bus = types.SimpleNamespace(async_listen=lambda *a: (lambda: None),
                                async_fire=lambda ev, data: LOGBOOK.append((ev, data)))

    def async_create_task(self, coro):
        coro.close()
        if IN_WORKER[0]:
            raise RuntimeError("async_create_task called from a thread other than the event loop")


ENTRY = types.SimpleNamespace(data={"node": "c1", "controllers": ["c2"]}, entry_id="e")


def new_hub():
    TIMERS.clear()
    h = hubm.DooyaHub(Hass(), ENTRY)
    h.controller_online = lambda n: True
    h.controller_device_id = lambda n=None: None
    h.find_device = lambda uid: None
    h.blind_name = lambda b: b.uid
    h._new_uid = lambda alias: alias
    h._update_via = lambda b: None
    return h


def ev(h, node, etype, alias, data):
    h._handle_event(types.SimpleNamespace(data={"controller": node, "type": etype, "alias": alias,
                                                "data": json.dumps(data)}))


def status(h, node, alias, raw, moving=False):
    b = bytes.fromhex(raw)
    flags = b[0] | (0x10 if moving else 0)
    ev(h, node, "status", alias, {"pos": 100 - b[2], "op": "idle", "flags": flags,
                                  "volt": round((b[6] << 8 | b[7]) / 256, 2), "rssi": -60, "raw": raw})


def fire(final):
    """Run the join-check timer (12 s or 30 s) the way HA would: in the loop, or in a worker thread."""
    for t in list(TIMERS):
        if t["on"] and ((t["delay"] == hubm.JOIN_GIVE_UP_S) == final):
            t["on"] = False
            IN_WORKER[0] = not t["loop"]
            try:
                t["fn"](NOW[0])
            finally:
                IN_WORKER[0] = False


def advance(s):
    NOW[0] += _dt.timedelta(seconds=s)


TOW = "0E0064B4000B0C3F0200C80000600B40"
ZIU = "0E0064B400210C410100A80000640A57"
OTHER = "0E0064B4000C0B100200B10000550B40"


def setup(blinds=None):
    h = new_hub()
    blinds = blinds or [("TOW", {"c1": "TOW"}, TOW), ("ZIU", {"c1": "ZIU", "c2": "UUP"}, ZIU)]
    for uid, routes, raw in blinds:
        h.blinds[uid] = hubm.BlindState(uid=uid, routes={n: hubm.Route(alias=a) for n, a in routes.items()},
                                        model="WM24LEUZ")
    h._reindex()
    for uid, routes, raw in blinds:
        for n, a in routes.items():
            status(h, n, a, raw)

    async def go():
        async def fake_pair(*a, **k):
            return None
        h.async_pair = fake_pair
        await h.async_add_controller("TOW", "c2")

    asyncio.run(go())
    return h


OK = [True]


def check(name, cond, h):
    OK[0] &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name, "|",
          {u: {n: r.alias for n, r in b.routes.items()} for u, b in h.blinds.items()}, "|",
          h.blinds["TOW"].repair_result)


# 1. Right remote; first reads say "moving" (just paired), then at rest
h = setup(); advance(1)
ev(h, "c2", "paired", "PSG", {"rssi": -60}); advance(1)
status(h, "c1", "TOW", TOW, moving=True)
status(h, "c2", "PSG", TOW, moving=True)
advance(2); status(h, "c2", "PSG", TOW)
check("right remote -> linked", h.blinds["TOW"].routes.get("c2") is not None and h.repair is None, h)

# 2. Wrong remote, already known on that hub -> nothing changed
h = setup(); advance(1)
ev(h, "c2", "paired", "UUP", {"rssi": -60})
check("wrong remote, known ID -> nothing changed", "c2" not in h.blinds["TOW"].routes and h.repair is None, h)

# 3. Wrong remote, other blind known only on hub 1 -> linked to that blind
h = setup([("TOW", {"c1": "TOW"}, TOW), ("ZIU", {"c1": "ZIU"}, ZIU)]); advance(1)
ev(h, "c2", "paired", "QQQ", {"rssi": -60}); advance(2)
status(h, "c2", "QQQ", ZIU); advance(1); status(h, "c1", "TOW", TOW)
check("wrong remote, other blind -> linked there",
      h.blinds["ZIU"].routes.get("c2") is not None and "c2" not in h.blinds["TOW"].routes, h)

# 4. Unknown motor: waits, re-reads at 12 s, kept apart at 30 s (timers run like HA runs them)
h = setup(); advance(1)
ev(h, "c2", "paired", "NEW", {"rssi": -60}); advance(2)
status(h, "c2", "NEW", OTHER); advance(1); status(h, "c1", "TOW", TOW)
check("unknown motor -> waits", h.repair is not None, h)
advance(9); fire(False)
check("12 s timer ran in the loop and asked for a re-read", h.repair is not None and h.repair.get("repolled"), h)
advance(18); fire(True)
check("unknown motor -> separate blind at 30 s", "NEW" in h.blinds and h.repair is None, h)

# 5. The new ID never reads at rest (stays "moving"), blind TOW fresh: decided at 30 s, kept apart
h = setup(); advance(1)
ev(h, "c2", "paired", "SLW", {"rssi": -60}); status(h, "c2", "SLW", TOW, moving=True)
advance(12); fire(False); advance(18); fire(True)
check("no at-rest read of the new ID -> kept apart, window closed", h.repair is None and "SLW" in h.blinds, h)

# 6. Right remote but the match only comes after the 12 s re-read
h = setup(); advance(1)
ev(h, "c2", "paired", "LAT", {"rssi": -60}); status(h, "c2", "LAT", TOW, moving=True)
advance(12); fire(False); advance(2); status(h, "c2", "LAT", TOW)
check("match after re-read -> linked", h.blinds["TOW"].routes.get("c2") is not None and h.repair is None, h)

# 8. The new ID only reads at rest after ~1 minute (seen on a real motor): still linked
h = setup(); advance(1)
ev(h, "c2", "paired", "SLO", {"rssi": -60})
for t in (TIMERS[:]):
    pass
status(h, "c2", "SLO", TOW, moving=True)
advance(60); fire(False)            # re-reads at 12..57 s: still nothing at rest
check("slow motor -> still waiting at 60 s", h.repair is not None, h)
advance(5); status(h, "c2", "SLO", TOW)
check("slow motor -> linked when it finally reads at rest", h.blinds["TOW"].routes.get("c2") is not None and h.repair is None, h)

# 9. Manual merge (Configure > Merge two blinds)
def merge_hub(raw_a, raw_b, reply=True):
    h = new_hub()
    for uid, node, raw in (("ILX", "c2", raw_a), ("GGV", "c1", raw_b)):
        h.blinds[uid] = hubm.BlindState(uid=uid, routes={node: hubm.Route(alias=uid)}, model="DM25LEUS")
    h._reindex()
    raws = {"ILX": raw_a, "GGV": raw_b}

    async def fake_poll(node, alias):
        if reply:
            advance(1)
            status(h, node, alias, raws[alias])
    h._poll_quietly = fake_poll
    return h

SAME = "0E0064B40016072C0200DB00000F0B44"
h = merge_hub(SAME, SAME)
verdict, detail = asyncio.run(h.async_merge_check("ILX", "GGV", wait_s=2, retry_after_s=1))
ok9 = verdict == "strong"
h.merge_blinds("ILX", "GGV", "checked: " + detail)
ok9 &= set(h.blinds) == {"ILX"} and {n: r.alias for n, r in h.blinds["ILX"].routes.items()} == {"c2": "ILX", "c1": "GGV"}
print(("PASS " if ok9 else "FAIL ") + "merge, same motor -> merged into the kept blind |", verdict, "|", h.blinds["ILX"].repair_result)
OK[0] &= ok9

h = merge_hub(SAME, "0E0064B40016072C0200C80000600B44")
verdict, detail = asyncio.run(h.async_merge_check("ILX", "GGV", wait_s=2, retry_after_s=1))
print(("PASS " if verdict == "different" else "FAIL ") + "merge, different motors -> refused |", detail)
OK[0] &= verdict == "different"

h = merge_hub(SAME, SAME, reply=False)
verdict, detail = asyncio.run(h.async_merge_check("ILX", "GGV", wait_s=2, retry_after_s=1))
print(("PASS " if verdict == "no_reply" else "FAIL ") + "merge, no reading -> asks to confirm |", detail)
OK[0] &= verdict == "no_reply"

h = merge_hub(SAME, SAME)
h.blinds["GGV"].routes["c2"] = hubm.Route(alias="XXX"); h._reindex()
why = h.merge_conflict("ILX", "GGV")
print(("PASS " if why and "two motors" in why else "FAIL ") + "merge, both on the same hub -> rejected |", why)
OK[0] &= bool(why and "two motors" in why)

# 10. Battery: the motor's own % (status b13) and the "too low to open" alert (seen on a honeycomb motor at 5 %)
h = new_hub()
h.blinds["TOW"] = hubm.BlindState(uid="TOW", routes={"c2": hubm.Route(alias="PSG")}, model="WM24LEUZ")
h._reindex()
status(h, "c2", "PSG", "0E0664B4000A0A4A0300A8B400050A57")          # 10.29 V, b1 0x06, b13 = 5
b = h.blinds["TOW"]
ok10 = b.motor_pct == 5 and "battery_low" in b.alerts and b.alerts["battery_low"]["b1"] == "0x06"
print(("PASS " if ok10 else "FAIL ") + "5 % -> battery-low alert |", b.alerts.get("battery_low", {}).get("code"))
b.target, b.target_at, b.position = 100, NOW[0], 0
h._check_arrival(b)
ok10b = "charge it first" in b.alerts.get("stops_short", {}).get("code", "")
print(("PASS " if ok10b else "FAIL ") + "stops short at 5 % names the battery |", b.alerts.get("stops_short", {}).get("code"))
status(h, "c2", "PSG", "0E0064B4000A0C410100A80000640A57")          # charged: 12.25 V, b13 = 100
ok10c = b.motor_pct == 100 and "battery_low" not in b.alerts
print(("PASS " if ok10c else "FAIL ") + "charged -> alert cleared, 100 %")
status(h, "c2", "PSG", "1E0064B4000A0A4A0300A8B400050A57")          # a moving read is ignored
ok10d = b.motor_pct == 100
print(("PASS " if ok10d else "FAIL ") + "moving read does not change the battery %")
OK[0] &= ok10 and ok10b and ok10c and ok10d

# 7. A motor without limits (factory reset: starts in top-limit mode) is not offered a second controller
h = new_hub()
h.blinds["RST"] = hubm.BlindState(uid="RST", routes={"c1": hubm.Route(alias="RST")}, model="DM25LEUS")
h._reindex()
status(h, "c1", "RST", "060064B4000A07330200000000120B44")   # b0 0x06: top limit missing
refused = False
try:
    asyncio.run(h.async_add_controller("RST", "c2"))
except hubm.ServiceValidationError as err:
    refused = "limits" in str(err)
OK[0] &= refused and h.repair is None
print(("PASS " if refused and h.repair is None else "FAIL ") + "no limits -> second controller refused, no window opened")
status(h, "c1", "RST", "0E0064B4000A07330200000000120B44")   # limits saved
print(("PASS " if not h.limits_missing(h.blinds["RST"]) else "FAIL ") + "limits saved -> allowed again")
OK[0] &= not h.limits_missing(h.blinds["RST"])

print("--- logbook")
for e, d in LOGBOOK:
    print(e, "|", d["name"], "|", d["message"])
OK[0] &= all(e == "logbook_entry" for e, d in LOGBOOK)
print("ALL PASS" if OK[0] else "SOME FAILED")
sys.exit(0 if OK[0] else 1)
