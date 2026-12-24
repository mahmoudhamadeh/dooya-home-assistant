# Firmware internals

The hub firmware is ESPHome with one custom component, [`dooya_j3`](../components/dooya_j3). It is a **radio bridge**:
it runs the J3 line and reports what happens. It creates no blind entities.

## Main blocks

| Block | What it does |
| --- | --- |
| Frame reader | Collects bytes into `!…;` frames, then splits off the radio ID and the `,R` signal |
| Send queue | One frame at a time, at least 250 ms apart, NUL added. Stop goes to the front |
| Pending tracker | Matches replies to sent commands for 8 s, so a late error still belongs to the right one |
| Poller | Reads each blind's status |
| Limit setup | Adjust, step, nudge and save |
| Pairing loop | Sends the pairing command and catches the new radio ID |
| Radio ID store | Up to 32 IDs in flash, written immediately after a pairing |

## Commands and retries

- **The newest command wins.** A new command for a blind removes its older ones that are still queued or waiting for a
  retry. An old Open can never fire after a Stop.
- **No answer (`Enl`):** a user command is sent up to 3 times, a poll twice. Only the final failure is reported.
- **Busy (`Ebz`):** polls are repeated after 0.5 s. A user command is **not** repeated, because its echo usually still
  arrives. It is reported only if no echo comes.
- **Repeated presses:** the same command is ignored for 3 s, or up to 10 s while the blind is still moving. For Stop it
  is 2 s.

## Polling

| Situation | Interval |
| --- | --- |
| Blind at rest | 10 min (`poll_interval`) |
| Blind moving, or for up to 2 min after a command | 5 s, until it stops |
| This hub is only the standby for the blind | 60 min (`standby_poll_interval`) |
| Another blind is in limit setup on this hub | Paused |

A blind moved by its own remote is noticed at the next poll, then followed until it stops.

## Limit setup

- **Adjust** puts the motor in limit setup. Only one blind per hub at a time, and only when it is not moving.
- **Step** is the motor's smallest move.
- **Nudge** runs the motor for 1.2 s, counted from its echo, then sends Stop twice in case one is lost. If no echo comes,
  Stop is sent anyway after 2.5 s.
- **Save** is confirmed by the motor's echo, then read back.
- In limit setup, Open and Close become nudges, and going to a position is refused. The old limits do not protect the
  blind then.

## Pairing

`!000&;` is sent every 3 s until a motor joins or the window ends. The window is 60 s from the button on the hub, and
90 s from Dooya Local.

## Safety rules

Every frame passes one check before it is sent. Keep these rules in any change:

- Frames come only from fixed builders. There is no "send raw frame" action.
- A frame containing `*` is always blocked. That is the radio board's wipe command.
- `$` (delete) is allowed only in the exact delete frame, and only when the radio ID was given twice.
- Text published to Home Assistant is limited to printable ASCII. Line noise once broke the API connection.

## Interface to Home Assistant

ESPHome native API, encrypted.

**Actions** (`esphome.<hub name>_<action>`). Dooya Local calls these; you normally do not need to.

| Action | Parameters |
| --- | --- |
| `move` | `alias`, `position` (100 = open) |
| `stop`, `favorite`, `poll` | `alias` |
| `limit` | `alias`, `step`: `adjust_upper`, `adjust_lower`, `step_up`, `step_down`, `nudge_up`, `nudge_down`, `save`, `save_favorite` |
| `set_standby` | `alias`, `standby` |
| `pair` | `seconds` (10-300) |
| `stop_pairing`, `report` | none |
| `add_blind` | `alias`, for a blind already paired on the radio board |
| `delete_blind` | `alias`, `confirm_alias` |

**Events:** Home Assistant event `esphome.dooya` with `controller`, `type`, `alias` and `data` (JSON).

| Type | Data |
| --- | --- |
| `status` | Position, operation, flags, voltage, signal, limit setup, and the raw 16-byte status |
| `paired`, `deleted`, `pairing` | Result or state of the pairing window |
| `model`, `saved` | Motor model; a limit or favorite the motor confirmed |
| `error`, `refused` | Radio error code; a command the firmware refused, with the reason |
| `aliases` | The hub's radio IDs and the radio board firmware, sent when Home Assistant connects |

## Configuration

```yaml
dooya_j3:
  id: radio
  uart_id: j3_uart
  poll_interval: 10min           # optional
  standby_poll_interval: 60min   # optional
  seed_aliases: []               # optional: radio IDs to start with while the list in flash is empty
  radio_version:                 # optional text sensors
    name: Radio board firmware
  last_frame:
    name: Last J3 frame
    disabled_by_default: true
  pairing_result:
    name: Pairing status
  status_led: status_led_out     # optional output
  on_event:                      # required for Dooya Local
    - homeassistant.event:
        event: esphome.dooya
        data:
          controller: ${name}
          type: !lambda return type;
          alias: !lambda return alias;
          data: !lambda return data;
```

The complete file is [`esphome/dooya-controller-1.yaml`](../esphome/dooya-controller-1.yaml). A second hub uses the same
firmware through [`esphome/dooya-controller-2.yaml`](../esphome/dooya-controller-2.yaml), which changes only the name.
