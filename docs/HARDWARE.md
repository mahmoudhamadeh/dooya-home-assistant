# Hardware

One hub is a stock Dooya radio board, a XIAO ESP32-C6 and a few passive parts. Use the
[Controller V5 carrier board](#controller-v5-carrier-board), or wire the same circuit by hand.

## The radio board

It comes out of a [stock Dooya hub](STOCK_HUB.md), where it is soldered to the main board through a 6-pin header. It keeps its original
firmware and is not modified.

| | DD7006-RF V1.1 | DD7002B-RF V1.1 |
| --- | --- | --- |
| Colour | Green | Blue |
| Microcontroller | STM32L051K8 | STM32L051K6 |
| Radio chip | CMT2300A, 26 MHz crystal | Si4460, 30 MHz crystal |
| Size | 39 × 19 mm | Same size and header |
| Firmware reply | `B34` | `B34` |
| Status | Validated | Validated |

| Green: DD7006-RF | Blue: DD7002B-RF |
| --- | --- |
| <img src="images/radio-board-green.jpg" width="400" alt="Green DD7006-RF radio board, component side, J3 on the left"> | <img src="images/radio-board-blue.jpg" width="400" alt="Blue DD7002B-RF radio board, component side, 6-pin header on the left"> |

Either one works. Both speak the same protocol and use the same hub firmware from this repository.

### Fitting the radio board

> [!CAUTION]
> The two boards have **opposite pinouts**, so they are fitted opposite ways up. The wrong way up puts 3.3 V on the
> wrong pin.

| | Green: DD7006-RF | Blue: DD7002B-RF |
| --- | --- | --- |
| **Fit it with** | **Components facing up** | **Components facing down** |
| `J3` seen from the component side, header on the left | <img src="images/j3-pinout-green.jpg" width="360" alt="Green board, top to bottom: 1 SLEEP (square pad), 2 TX, 3 RX, 4 +3.3V, 5 GND, 6 ANT"> | <img src="images/j3-pinout-blue.jpg" width="360" alt="Blue board, top to bottom: 6 ANT, 5 GND, 4 +3.3V, 3 RX, 2 TX, 1 SLEEP (square pad)"> |
| Order, top to bottom | SLEEP, TX, RX, +3.3V, GND, ANT | ANT, GND, +3.3V, RX, TX, SLEEP |

On both boards pin 1 (`SLEEP`) is the square pad, and it goes in the square pad of `J3` on the carrier board.

Before powering up, use a meter to check that `GND` on `J3` reaches the radio board's ground, and that `+3.3V` and
`GND` are not shorted. With the blue board, also check that no component touches the carrier board.

> [!NOTE]
> Keep the stock main board. Putting the radio board back on it returns the hub to stock
> (see [Going back to stock](OPERATIONS.md#going-back-to-stock)).

## Bill of materials

| Part | Qty | Notes |
| --- | --- | --- |
| [Stock Dooya hub](STOCK_HUB.md), DD7006 or DD7002B | 1 | For its radio board |
| Seeed XIAO ESP32-C6 | 1 | Runs ESPHome |
| 433 MHz antenna with SMA plug | 1 | On the radio board's `ANT` pin |
| 2.4 GHz antenna with U.FL plug | 1 | Optional. Gained 14 and 23 dB on the two validated hubs |
| 10 kΩ resistor | 1 | Pull-up on J3 `RX`, so the line idles high while the ESP32 boots |
| 100 nF and 100 µF capacitors | 1 each | Across +3.3 V and GND, next to J3 |
| USB-C supply, 5 V | 1 | Powers everything |
| M2.3 × 10 mm pan-head self-tapping screws | 4 | For the [case](../hardware/controller-v5/README.md#screws). The stock hub's own case screws fit |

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
| `TP_CP` / `SR_CP` | Empty | Optional [counterpoise wire](#counterpoise-wire-optional) for the 433 MHz antenna |

The 433 MHz feed is laid out for 50 Ω on **1.6 mm** board, so order that thickness.

## Antennas

- **433 MHz:** any 433 MHz whip with an SMA plug. Compared with a 10 cm wire on the bench, a whip gained 6-12 dB on the
  nearer blinds.
- **Wi-Fi:** the XIAO has a built-in antenna and a U.FL socket. With an external antenna plugged in, set
  `wifi_external_antenna: ALWAYS_ON` in the YAML. Leave it `ALWAYS_OFF` otherwise, or Wi-Fi will be very weak.
- **Placement matters most.** Moving the hub closer took the farthest blind from about -85 to -55 dBm.
- **Counterpoise wire:** optional, see below.
- Do not add an RF amplifier. It is not needed, and would break the radio rules the stock module meets.

### Counterpoise wire (optional)

A whip antenna needs a ground surface to work against, and a 66 mm board is small for 433 MHz. A wire on the board's
`TP_CP` pad (ground) makes up for some of that. On our controller it improved the signal by **3-6 dB**. It was not needed:
the controller works without it, so add it only if some blinds are weak.

1. Cut about **17 cm** of insulated 20-22 AWG wire, a quarter wavelength at 433 MHz, and strip 3-4 mm at **one end only**.
2. With the power off, thread the stripped end through the `SR_CP` hole, which holds the wire, and solder it to `TP_CP`
   next to it. Do not solder it to the antenna pin.
3. Lead it **away from the antenna**, toward the USB-C end and out of the case, and keep the part outside straight.
   In the printed case, use the [drilled hole](../hardware/controller-v5/README.md#counterpoise-wire).
4. Leave the free end insulated and connected to nothing.

To see whether it helps, compare **RF signal** on the same blinds for a few hours with and without the wire. Single
readings can differ by 10 dB.

## Enclosure

<img src="images/enclosure-exploded.png" width="380" alt="Exploded view: front cover, controller board, wall base">

A 75 × 73.3 × 24.6 mm case for the carrier board: a front cover and a flat wall base, closed by four small screws from
the back. It prints in PLA+ and mounts on the wall with adhesive strips. The files, screw size, print settings and
assembly are in [`hardware/controller-v5/`](../hardware/controller-v5#enclosure), along with a 3D model of the board for
designing your own case.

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
| Weaker | Move the hub, or [add a second one](TWO_CONTROLLERS.md) |
