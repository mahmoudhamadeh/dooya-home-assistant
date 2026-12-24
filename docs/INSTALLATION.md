# Installation

This builds **one hub**, which is all most homes need. Test it with one blind first, and move the rest over once it
works. A second hub can be added at any time; see [Two controllers](TWO_CONTROLLERS.md).

## 1. Before you start

- A [stock Dooya hub](STOCK_HUB.md) whose radio board you can reuse, and the parts in [Hardware](HARDWARE.md#bill-of-materials).
- A soldering iron, solder wick or a solder pump, and a multimeter.
- Home Assistant with the **ESPHome** integration, and ESPHome (the Device Builder add-on or the command line).
- The **remote** of each blind, or access to the button on the motor. Pairing always needs one of them.
- Note each blind's current limits and favorite, in case you need to set them again.

> [!IMPORTANT]
> Taking the radio board out ends the stock hub's control of its blinds. The motors keep their limits and their
> remotes, but each blind must be paired again with the new hub.

## 2. Build the hub

1. Take the radio board out of the stock hub. It is soldered in; follow
   [Take the radio board out](STOCK_HUB.md#take-the-radio-board-out).
2. Assemble the [Controller V5 board](../hardware/controller-v5#assembly), or wire the circuit in
   [Hardware](HARDWARE.md#wiring) by hand.
3. Connect the 433 MHz antenna.

> [!CAUTION]
> Fit the **green** radio board with its components **up**, and the **blue** one with its components **down**. Their
> pinouts are opposite. See the labelled photos in
> [Fitting the radio board](HARDWARE.md#fitting-the-radio-board), and check with a meter before powering up.

## 3. Flash the firmware

1. Copy these into your ESPHome folder (`/config/esphome/` with the add-on):

   | From this repository | To |
   | --- | --- |
   | `components/dooya_j3/` | `my_components/dooya_j3/` |
   | `esphome/dooya-controller-1.yaml` | `dooya-controller-1.yaml` |

2. Add the entries of [`secrets.example.yaml`](../esphome/secrets.example.yaml) to your `secrets.yaml` and fill them
   in. Generate the API key [on this page](https://esphome.io/components/api).
3. Keep the name `dooya-controller-1`, or set your own. Dooya Local shows this one as "controller 1". The same firmware
   works with the green and the blue radio board.
4. If an external Wi-Fi antenna is plugged in, set `wifi_external_antenna: ALWAYS_ON`.
5. Flash over USB-C the first time. Later updates go over Wi-Fi.

**Check:** the LED gives a short blip every 3 seconds once Home Assistant is connected, and **Radio board firmware**
shows `B34`. If it stays empty, see [Troubleshooting](OPERATIONS.md#troubleshooting).

## 4. Add the hub to Home Assistant

1. Accept the discovered ESPHome device, or add it under **Settings → Devices & services → ESPHome**.
2. Open the ESPHome device's options and turn on **Allow the device to perform Home Assistant actions**. Without it, the
   hub's events never reach Dooya Local.

## 5. Install Dooya Local

1. Copy `custom_components/dooya_local/` to `/config/custom_components/dooya_local/`.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → Dooya Local** and enter the hub's ESPHome name, for
   example `dooya-controller-1`.

## 6. Pair the first blind

1. Open **Dooya Local → Configure → Pair a new blind**.
2. Within 90 seconds, press **P twice** on the blind's remote, or hold the button on the motor for about 2 seconds.
3. Give the blind a name and an area.

**Check:** the blind's page shows its model, battery and signal, and Open, Stop and Close work.

## 7. Set the limits

Skip this if the blind already stops in the right places. The motor keeps its limits when it is paired with a new hub.

> [!WARNING]
> During limit setup the motor ignores its old limits. Stay next to the blind and use small moves.

1. Press **Adjust top limits**.
2. Move the blind to the top position with **nudge** (about a second of travel) and **step** (the smallest move).
3. Press **Write limits**.
4. Do the same with **Adjust bottom limits**.
5. For a favorite, move the blind there and press **Write preferred position**.

**Check:** **Limits** shows *Set*, and the blind stops by itself at both ends.

## 8. Matter (optional)

Expose the blinds' **cover** entities through a Matter bridge; see
[Home Assistant](HOME_ASSISTANT.md#google-home-apple-home-and-homey).

## 9. Acceptance checks

- [ ] Every blind opens and closes fully, stops on command and reaches 50 %.
- [ ] **Limits** is *Set* for every blind.
- [ ] No alert is on, and **Pairing mismatch** is OK on every hub.
- [ ] Signal is better than about -70 dBm. If some blinds are weaker, see
      [Do you need a second one?](TWO_CONTROLLERS.md#do-you-need-a-second-one)
- [ ] After a Home Assistant restart, all blinds come back with the right position.
