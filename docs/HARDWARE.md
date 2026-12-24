# Hardware

One hub is a stock Dooya radio board, a XIAO ESP32-C6 and a few passive parts. Use the
[Controller V5 carrier board](#controller-v5-carrier-board), or wire the same circuit by hand.

## The radio board

It comes out of a stock Dooya hub, where it plugs into the main board through a 6-pin header. It keeps its original
firmware and is not modified.

| | DD7006-RF V1.1 | DD7002B-RF V1.1 |
| --- | --- | --- |
| Colour | Green | Blue |
| Microcontroller | STM32L051K8 | STM32L051K6 |
| Radio chip | CMT2300A, 26 MHz crystal | Si4460, 30 MHz crystal |
| Size | 39 × 19 mm | Same size and header |
| Firmware reply | `B34` | `B34` |
| Status | Validated | Validated |

Both speak the same protocol and run the same hub firmware from this repository.

<img src="images/j3-header.jpg" width="380" alt="J3 header on the green radio board, labelled ANT, GND, 3.3V, RX, TX, SLEEP">

*The `J3` header. `SLEEP` is pin 1, the square pad.*

> [!NOTE]
> Keep the stock main board. Putting the radio board back on it returns the hub to stock
> (see [Going back to stock](OPERATIONS.md#going-back-to-stock)).

## Bill of materials

| Part | Qty | Notes |
| --- | --- | --- |
| Stock Dooya hub | 1 | For its radio board |
| Seeed XIAO ESP32-C6 | 1 | Runs ESPHome |
| 433 MHz antenna with SMA plug | 1 | On the radio board's `ANT` pin |
| 2.4 GHz antenna with U.FL plug | 1 | Optional. Gained 14 and 23 dB on the two validated hubs |
| 10 kΩ resistor | 1 | Pull-up on J3 `RX`, so the line idles high while the ESP32 boots |
| 100 nF and 100 µF capacitors | 1 each | Across +3.3 V and GND, next to J3 |
| USB-C supply, 5 V | 1 | Powers everything |

The carrier board adds an SMA connector and jumpers; its exact parts are in
[BOM.csv](../hardware/controller-v5/BOM.csv).

## Wiring

| XIAO ESP32-C6 | Radio board `J3` | Notes |
| --- | --- | --- |
| `D4` / GPIO22 (UART TX) | `RX` | 10 kΩ pull-up to 3.3 V |
| `D5` / GPIO23 (UART RX) | `TX` | |
| `3V3` | `+3.3V` | Through jumper `J_3V3` on the carrier board |
| `GND` | `GND` | |
| not connected | `SLEEP` | Leave open |
| | `ANT` | To the 433 MHz antenna |

The names on `J3` are the radio board's, so TX goes to RX and RX to TX.

`D6` and `D7` are avoided on purpose: the ESP32-C6 prints its boot log there, and the radio board would receive it as
garbage on every restart.

## Controller V5 carrier board

<img src="images/controller-v5-top.png" width="460" alt="Top view of the Controller V5 carrier board">

66 × 66 mm, 2 layers, 1.6 mm FR-4, all through-hole parts, so it can be soldered by hand. Everything needed to order
and build it is in [`hardware/controller-v5/`](../hardware/controller-v5).

| Jumper or header | Normal state | Purpose |
| --- | --- | --- |
| `J_3V3` | **Fitted** | Feeds the radio board. Replace it with an ammeter to measure the board's current |
| `J_SLP` | Open | Would connect GPIO21 to `SLEEP`. Not needed |
| `J_5V` | Empty | 5 V input as an alternative to USB-C. **Never use both at once** |
| `J_DBG` | Empty | GND, J3 TX and J3 RX, for listening with the [PC tools](TOOLS.md) |
| `TP_CP` / `SR_CP` | Empty | Optional 16.5 cm counterpoise wire for the 433 MHz antenna |

The 433 MHz feed is laid out for 50 Ω on **1.6 mm** board, so order that thickness.

## Antennas

- **433 MHz:** any 433 MHz whip with an SMA plug. Compared with a 10 cm wire on the bench, a whip gained 6-12 dB on the
  nearer blinds.
- **Wi-Fi:** the XIAO has a built-in antenna and a U.FL socket. With an external antenna plugged in, set
  `wifi_external_antenna: ALWAYS_ON` in the YAML. Leave it `ALWAYS_OFF` otherwise, or Wi-Fi will be very weak.
- **Placement matters most.** Moving the hub closer took the farthest blind from about -85 to -55 dBm.
- Do not add an RF amplifier. It is not needed, and would break the radio rules the stock module meets.

## Enclosure

A 74 × 74 × 28 mm, three-part, screwless case for the carrier board: back tray, middle frame and front cap. It prints
in PLA+ without supports. Files and assembly order are in
[`hardware/controller-v5/`](../hardware/controller-v5#enclosure).

## Status LED

The XIAO's yellow user LED:

| Pattern | Meaning |
| --- | --- |
| Short blip every 3 s | All good |
| Fast blink | Pairing |
| Slow blink, once a second | No Wi-Fi |
| Double blink | Wi-Fi, but no Home Assistant |
| Quick flash | A frame sent or received |

## Range

Signal is shown per blind and per hub in Home Assistant.

| Signal | Expect |
| --- | --- |
| -40 to -70 dBm | Reliable |
| -70 to -88 dBm | Still worked in tests, with no missed replies |
| Weaker | Move the hub, or add a second one |
