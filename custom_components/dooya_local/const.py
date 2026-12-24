"""Constants for Dooya Local."""

DOMAIN = "dooya_local"
EVENT = "esphome.dooya"          # fired by the ESPHome radio bridge
CONF_NODE = "node"               # ESPHome device name, e.g. "dooya-controller-1" (the entry's first controller)
CONF_CONTROLLERS = "controllers"  # more controllers in the same house (backup / zone routes)

PLATFORMS = ["cover", "sensor", "binary_sensor", "button", "select"]


def short_name(node: str) -> str:
    """'dooya-controller-2' -> 'controller 2' (for states and messages)."""
    return node.removeprefix("dooya-").replace("-", " ")

STORAGE_VERSION = 1


def signal_new_blind(entry_id: str) -> str:
    return f"{DOMAIN}_{entry_id}_new_blind"


ANY_BLIND = "*"  # signal_update(entry_id, ANY_BLIND) fires after any blind changes


def signal_update(entry_id: str, alias: str) -> str:
    return f"{DOMAIN}_{entry_id}_update_{alias}"


def battery_percent(volts: float | None, model: str | None) -> int | None:
    """Rough linear curves: 3-cell honeycombs (WM..) 9.3-12.6 V, 2-cell rollers 6.2-8.4 V."""
    if volts is None:
        return None
    three_cell = (model or "").startswith("WM") or volts > 9.0
    lo, hi = (9.3, 12.6) if three_cell else (6.2, 8.4)
    return max(0, min(100, round((volts - lo) / (hi - lo) * 100)))


# Status b0 bits (bench-verified): 0x10 moving, 0x08 top limit set, 0x04 bottom limit set.
FLAG_OBSTACLE = 0x40  # bench 2026-12-01: set when the motor stops itself on a (false) obstacle, b1 non-zero
FLAG_MOVING = 0x10
FLAG_UPPER_SET = 0x08
FLAG_LOWER_SET = 0x04

# Radio-board error replies (`E` + code), meanings from Dooya's Connector Bridge RS485 document:
#   nl no answer (offline), np device not existing (not paired on the board), nc no position limits,
#   bz busy, or/cr obstacle up/down, pl/ph supply power low/high, mh/sh hall sensor fault, df pairing table full.
MISSED_CODES = ("Enl",)  # dropout watch: the blind did not answer

# Problem alerts: kind -> codes that raise it. "not_paired" (shown once, on the controller as "Pairing mismatch")
# clears on the next real reply from the blind;
# the others clear when the blind next reports it is moving (it accepted a command again).
ALERT_CODES = {
    "not_paired": ("Enp",),
    "obstacle": ("Eor", "Ecr"),
    "power": ("Epl", "Eph"),
    "motor_fault": ("Emh", "Esh"),
}
CODE_TEXT = {
    "Enl": "no answer", "Enp": "not paired on the radio board", "Enc": "no position limits",
    "Ebz": "busy", "Eor": "obstacle going up", "Ecr": "obstacle going down",
    "Epl": "supply power low", "Eph": "supply power high", "Emh": "master hall sensor fault",
    "Esh": "slave hall sensor fault", "flag40": "stopped on an obstacle (status flag)", "Edf": "pairing table full", "Eec": "undefined error",
}
