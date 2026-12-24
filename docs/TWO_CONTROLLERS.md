# Two controllers

Optional. One controller does everything in this project; build it first with [Installation](INSTALLATION.md) and come
back here if you need more range or a backup.

```mermaid
flowchart TB
    subgraph HA[Home Assistant]
      DL[Dooya Local<br/>still one device per blind]
    end
    DL <-->|Wi-Fi| E1
    DL <-->|Wi-Fi| E2
    subgraph H1[Controller 1]
      E1[XIAO ESP32-C6] <-->|J3 serial| R1[Stock radio board]
    end
    subgraph H2[Controller 2]
      E2[XIAO ESP32-C6] <-->|J3 serial| R2[Stock radio board]
    end
    R1 <-->|433 MHz| B[Blinds]
    R2 <-->|433 MHz| B
```

## Do you need a second one?

| Your situation | Suggestion |
| --- | --- |
| Every blind is better than about -70 dBm | One is enough |
| A few blinds are weak | Try moving the controller to a central place first. That gained about 30 dB on our farthest blind |
| Some blinds stay weak or miss replies | Add a second one near them |
| Blinds must keep working if a controller fails | Add a second one and pair every blind with both |

## What it adds

These appear in Dooya Local by themselves once a second controller is added. There is nothing to turn on.

| Feature | What it does |
| --- | --- |
| Failover | If a motor does not answer, or a controller is offline, the command goes through the other one. It took 1-5 s in tests |
| Best signal | On **Auto**, each blind uses the controller that hears it best |
| **Controller** setting | Prefer one controller for a blind. Failover still works |
| **Pair with another controller** button | Gives a blind its second link |
| Second-controller step in the pairing wizard | Pairs a new blind with both in one session |
| Same-motor check | A link is made only after both controllers read the same motor |
| **Check routes** action | Confirms the links of the whole house |
| Standby polling | The controller not in use asks each blind only once an hour |

How the choice is made is in [Architecture](ARCHITECTURE.md#routing-and-failover), and how a wrong pairing is caught is
in [Pairing safety](ARCHITECTURE.md#pairing-safety).

## The firmware is the same

Both controllers run the same firmware, whichever radio board (green or blue) each one has. Only the name differs, so
the second configuration is a few lines that reuse the first:

| Controller | File |
| --- | --- |
| 1 | [`esphome/dooya-controller-1.yaml`](../esphome/dooya-controller-1.yaml) |
| 2 | [`esphome/dooya-controller-2.yaml`](../esphome/dooya-controller-2.yaml) |

## Add the second controller

1. Build it like the first ([Hardware](HARDWARE.md)). It needs its own stock radio board.
2. Copy `dooya-controller-2.yaml` next to `dooya-controller-1.yaml` in your ESPHome folder. Set
   `wifi_external_antenna` for this controller, then flash it over USB-C.
3. Accept it in Home Assistant's ESPHome integration and turn on **Allow the device to perform Home Assistant actions**.
4. **Add integration → Dooya Local** again and enter `dooya-controller-2`. It joins the existing entry.

**Check:** both controllers are listed, and each blind's page now has **Pair with another controller**.

## Pair your blinds with it

Set a blind's limits before this. A motor without limits does not pair with a second controller.

For each blind that should use both:

1. Press **Pair with another controller** on the blind's page.
2. Within 90 seconds, press **P twice** on **that blind's** remote.
3. Wait for the result. It usually takes seconds, and up to 90 s with a slow motor.

New blinds are offered this in the wizard. A blind may also use only one of the controllers; mixing both ways is fine.

**Check:** run the **Dooya Local: Check routes** action. Every blind paired with both should say `same motor`.

If one motor ends up as two blinds, use [Merge two blinds](HOME_ASSISTANT.md#merge-two-blinds).

## Test the backup

1. Unplug the controller a blind is using. Its **Radio ID** attributes show which one that is.
2. Move the blind. It should move through the other one.
3. Plug the controller back in.

More than two controllers may work, but has not been tested.
