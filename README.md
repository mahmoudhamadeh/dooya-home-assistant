# Dooya blinds in Home Assistant, fully local

Local Home Assistant control of **Dooya two-way 433 MHz blinds** (sold as SmartWings and other brands) **without the
vendor app or cloud**, including the two things the stock hub only does through its app: **pairing** and **setting
limits**.

It reuses the stock hub's own radio board, untouched. A small ESP32 takes the place of the hub's main board and
speaks the radio board's serial protocol. Home Assistant does the rest.

- **Radio hub:** a Seeed XIAO ESP32-C6 running ESPHome, wired to the stock radio board's `J3` header.
- **Dooya Local:** a Home Assistant integration that makes one device per blind, however many hubs reach it.

```mermaid
flowchart TB
    APPS[Google Home, Apple Home, Homey] <-->|Matter bridge, optional| DL
    subgraph HA[Home Assistant]
      DL[Dooya Local integration<br/>one device per blind]
    end
    DL <-->|ESPHome API, Wi-Fi| E1
    subgraph H1[Hub]
      E1[XIAO ESP32-C6<br/>dooya_j3 firmware] <-->|J3 serial| R1[Stock radio board]
    end
    R1 <-->|433 MHz| B[Blinds]
```

**Start with one hub.** It has every blind feature: movement, pairing, limits, battery and alerts. A second hub is
optional and adds range and a backup; see [Two controllers](docs/TWO_CONTROLLERS.md).

## Why does this exist?

I have 18 motorized blinds at home, and most of them kept dying on me. Not the motors, the connection. Every so often a
random blind would stop responding in the vendor's app, and the only fix was to delete it, pair it again and set it up
from the start. Hold the button on the hub a little too long and it forgets **every** blind, so you get to do that for
the whole house.

Home Assistant's Motionblinds integration already moved the blinds locally, and it did that well. But the two jobs I
kept having to repeat, pairing a blind and setting its limits, still sent me back to the app. Pairing even goes through
the vendor's cloud, just to connect a blind to a box in the same house.

I didn't want a better app. I wanted no app. The motors are fine and so is the radio inside the hub, so I kept both and
replaced everything in between. Now pairing, limits, battery level and problem alerts are all in Home Assistant. When a
blind misbehaves, I can see why instead of guessing. The remotes still work too.

## Do you have the right hub?

Dooya makes the hub, and blind brands sell it under many names: **P-Box**, **Smart Link Pro**, **Connector Bridge** and
others, from sellers such as SmartWings, Zemismart and Yoolax. Look for model **DD7006** or **DD7002B** on its label.

<img src="docs/images/stock-hub-dd7006.jpg" width="380" alt="A stock DD7006 hub: small white box with USB-C, Ethernet, light and button">

[The stock hub](docs/STOCK_HUB.md) shows how to recognise yours, what is inside, and how to take out the one part this
project reuses, the radio board:

| Stock radio board, green | Stock radio board, blue |
| --- | --- |
| <img src="docs/images/radio-board-green.jpg" width="380" alt="Green DD7006-RF radio board"> | <img src="docs/images/radio-board-blue.jpg" width="380" alt="Blue DD7002B-RF radio board"> |

*Your Dooya hub contains one of these. Both work, with the same firmware.*

## Status

| Part | Status |
| --- | --- |
| Hub firmware and Dooya Local integration | In daily use: 18 blinds on 2 hubs, ESPHome 2026.12, Home Assistant 2026.12 |
| Controller V5 carrier board | Built, in use |
| Radio boards | Validated: DD7006-RF V1.1 (green, CMT2300A) and DD7002B-RF V1.1 (blue, Si4460) |
| Motors | Validated: DM25LEUS (roller) and WM24LEUZ (honeycomb) |
| Learn-mode module for the motor end cap | Designed, not built yet; see the [Roadmap](docs/ROADMAP.md) |

How this was checked is in [Validation](docs/VALIDATION.md).

## Features

- **Open, close, stop, position and favorite**, with live position updates.
- **Pairing from Home Assistant**, with a wizard for the name and area.
- **Top, bottom and favorite limits** set from Home Assistant, confirmed by the motor.
- **Telemetry the motor reports itself:** battery %, voltage, signal per hub, limit state, last seen.
- **Problem alerts:** obstacle, power supply, motor fault, stops short, battery too low to open, pairing mismatch.
- **Safe pairing:** a motor is linked to a blind only after its status proves it is the same motor.
- **Stable identity:** a re-pair keeps the same device, entity IDs, history and Matter tile.
- **Google Home, Apple Home and Homey** through a Matter bridge.
- **Optional second hub:** commands use the better one and fail over to the other in seconds.

## Repository layout

| Path | What it is |
| --- | --- |
| [`components/dooya_j3/`](components/dooya_j3) | ESPHome external component: the radio bridge (C++ and Python schema) |
| [`esphome/dooya-controller-1.yaml`](esphome/dooya-controller-1.yaml) | Hub configuration. All a single hub needs |
| [`esphome/dooya-controller-2.yaml`](esphome/dooya-controller-2.yaml) | Optional second hub: same firmware, different name |
| [`esphome/secrets.example.yaml`](esphome/secrets.example.yaml) | Template for the secrets the YAML expects |
| [`custom_components/dooya_local/`](custom_components/dooya_local) | The Home Assistant integration |
| [`hardware/controller-v5/`](hardware/controller-v5) | Carrier board: KiCad project, Gerbers, BOM, schematic, 3D-printed enclosure |
| [`tests/`](tests) | Offline tests of the pairing, merge, battery and limit rules (run in CI) |
| [`tools/`](tools) | PC tools for listening to and querying the J3 link |
| [`docs/`](docs) | Full documentation (below) |

## Documentation

| Document | Contents |
| --- | --- |
| [The stock hub](docs/STOCK_HUB.md) | Is your hub the right one? Names, models, what is inside, taking the radio board out |
| [Architecture](docs/ARCHITECTURE.md) | The layers, who owns what, a command from start to finish, routing and failover, pairing safety |
| [Hardware](docs/HARDWARE.md) | Parts, the radio boards, J3 pinout, wiring, antennas, carrier board and enclosure |
| [Protocol](docs/PROTOCOL.md) | The J3 serial protocol: framing, commands, replies, status bytes, error codes |
| [Firmware](docs/FIRMWARE.md) | Inside `dooya_j3`: queue, retries, polling, limit setup, pairing, safety rules |
| [Home Assistant](docs/HOME_ASSISTANT.md) | Entities, wizard, actions, alerts, Matter |
| [Installation](docs/INSTALLATION.md) | **Start here.** One hub, step by step: build, flash, install, pair, set limits |
| [Two controllers](docs/TWO_CONTROLLERS.md) | Optional second hub: when it helps, what it adds, how to add it |
| [Operations](docs/OPERATIONS.md) | Everyday tasks, updates, backups, troubleshooting, going back to stock |
| [PC tools](docs/TOOLS.md) | Capturing and querying J3 from a PC |
| [Validation](docs/VALIDATION.md) | What was tested, how, and the results |
| [Roadmap](docs/ROADMAP.md) | What is planned, and what is still unknown |
| [Changelog](docs/CHANGELOG.md) | How the project got here |

## Quick start (one hub)

1. [Take the radio board out](docs/STOCK_HUB.md#take-the-radio-board-out) of a stock Dooya hub and build the new hub in
   [Hardware](docs/HARDWARE.md).
2. Flash [`esphome/dooya-controller-1.yaml`](esphome/dooya-controller-1.yaml) and add the hub to Home Assistant through
   ESPHome, with **Allow the device to perform Home Assistant actions** turned on.
3. Copy `custom_components/dooya_local` to `/config/custom_components/`, restart, and add **Dooya Local**.
4. Open **Dooya Local → Configure → Pair a new blind** and press **P twice** on the blind's remote.

Full steps, with the checks for each one, are in [Installation](docs/INSTALLATION.md). To add another hub later, see
[Two controllers](docs/TWO_CONTROLLERS.md).

## Compatibility

| Item | Status |
| --- | --- |
| Dooya hubs with a DD7006-RF or DD7002B-RF radio board (firmware `B34`) | Validated |
| Other Dooya hubs with a separate radio board | May work. Send `!BR1v?;` first (see [PC tools](docs/TOOLS.md)): the answer should start with `!BR1v` |
| DM25LEUS and WM24LEUZ motors | Validated |
| Other Dooya two-way 433 MHz motors | Expected to work: the radio board handles the motor side |
| One-way (receive-only) motors | Not supported; untested |

If you want to keep the stock hub as it is and only need movement, use Home Assistant's built-in
[Motionblinds](https://www.home-assistant.io/integrations/motion_blinds/) integration instead. It does not pair
blinds or set limits.

## Safety

- A blind in limit setup ignores its old limits. Stay next to it and keep **Stop** within reach.
- The hub never sends the radio board's wipe command, which would erase every pairing.
- Work on the hub unpowered, and use one power source at a time.

This is an independent hobby project, not affiliated with or endorsed by Dooya or any blind brand. It talks to the
radio board through the serial port the stock hub uses, and contains no vendor firmware. Use at your own risk.

## Credits

Thank you to the people whose work made this easier:

| Project | How it helped |
| --- | --- |
| [motion-blinds](https://github.com/starkillerOG/motion-blinds) by starkillerOG, and Home Assistant's [Motionblinds integration](https://www.home-assistant.io/integrations/motion_blinds/) | Showed that these hubs can be controlled locally. We used it to move blinds through the stock hub while listening to `J3`, and to check our position and signal readings |
| The people in [motion-blinds issue 33](https://github.com/starkillerOG/motion-blinds/issues/33) | Background on the favorite position, with links to integration documents for these hubs |
| [ConnectorBridge](https://github.com/Paul-McGowan/ConnectorBridge), shared by Paul McGowan and started by [alexbacchin](https://github.com/alexbacchin/ConnectorBridge) | Collects the manufacturer's documents, including *Connector Bridge RS485 Interface*. It describes a close relative of the `J3` protocol, and the meanings of the error codes come from it |
| [Home-Assistant-Matter-Hub](https://github.com/riddix/home-assistant-matter-hub) by RiDDiX, continuing [t0bst4r](https://github.com/t0bst4r/home-assistant-matter-hub)'s work | Brings the blinds to Google Home, Apple Home and Homey |

Also worth a look if your motors are wired with **RS-485** instead of 433 MHz:
[esp-iot-curtains](https://github.com/dev-lab/esp-iot-curtains) and
[dooya-rs485](https://github.com/shbmx/dooya-rs485). They use a different protocol from this project.

The firmware and the integration were written for this project and contain no code from the blind projects above. All
names and trademarks belong to their owners.

## License

MIT. See [LICENSE](LICENSE).
