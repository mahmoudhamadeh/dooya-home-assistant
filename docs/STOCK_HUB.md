# The stock hub

This project reuses one part of a hub you may already own: the small white box that connects Dooya two-way 433 MHz
blinds to a phone app. Dooya makes it, and many blind brands sell it under their own names. This page helps you
recognise yours and get the right part out of it.

<img src="images/stock-hub-dd7006.jpg" width="460" alt="White DD7006 hub with USB-C, Ethernet, light and button labelled">

*A stock DD7006. The brand's logo, if any, may differ.*

The DD7002B looks different: a taller white case with curved sides, two keyhole slots on the back for wall mounting, and
a label there that says `Model:DD7002B`.

## Which hub do you have?

Go by the **model number on the label**, not the brand. One brand may sell several different hubs.

| | DD7006 / DD7006A | DD7002B |
| --- | --- | --- |
| Also called | P-Box, Pro Hub, Smart Link Pro | Connector Bridge |
| Power | USB-C, or Ethernet cable (PoE) | Micro-USB |
| Network | Wi-Fi 2.4 GHz or Ethernet | Wi-Fi 2.4 GHz |
| Size | About 75 × 75 × 30 mm | |
| App | Connector / Connector+ | Connector |
| Radio board inside | Green, DD7006-RF | Blue, DD7002B-RF |
| This project | **Validated** | **Validated** |
| More pictures of the outside | [SmartWings guide](https://cdn.shopify.com/s/files/1/0573/0215/5461/files/SmartWings_Smart-Link_Pro_Hub_Quick_Start_Guide.pdf), [iSmart Window](https://www.autoblinds.co.nz/product/dd7006-p-box-connector-bridge) | [Hurricane Shutters](https://hurricaneshutterswholesale.com/dooya-home-automation-smart-hub) |

The board color comes from the hubs we opened. Yours may differ, so read the name printed on the board.

### Names it is sold under

| Name | Hub | Where this comes from |
| --- | --- | --- |
| SmartWings Smart Link Pro | DD7006 | [Its quick start guide](https://cdn.shopify.com/s/files/1/0573/0215/5461/files/SmartWings_Smart-Link_Pro_Hub_Quick_Start_Guide.pdf). Used in this project |
| P-Box | DD7006 | [iSmart Window](https://www.autoblinds.co.nz/product/dd7006-p-box-connector-bridge) |
| Wintec | DD7006 | [Home Assistant forum](https://community.home-assistant.io/t/motionblinds-integration-dooya-motors-wintec-dd7006-box-rolling-code/915005) |
| Sunny P-Box, Sunny Smart Bridge | DD7006, DD7002B | [Sunny Shutter](https://sunnyshutter.ca/hub-setup/) |
| Brel Home, iSmart Window, Hurricane Shutters Wholesale | DD7002B | [Home Assistant's list](https://www.home-assistant.io/integrations/motion_blinds/) and shops |
| Zemismart, Yoolax, SmartWings | DD7002B | Reported by users. Check the label |

Home Assistant's [Motionblinds page](https://www.home-assistant.io/integrations/motion_blinds/) lists more brands with
related hubs.

### Similar names that are different hubs

| Hub | Why to be careful |
| --- | --- |
| SmartWings **Smart Link** (without "Pro") | Uses the [Smart Life app](https://www.smartwingshome.com/blogs/smart-home/best-smart-hubs-for-home-automation-discover-smart-link-and-smart-link-pro) instead of Connector. Not tested |
| **M-Box**, DD7006**M** | The newer Matter hub. Not tested |
| Mini bridges and USB sticks, such as D1554 | Not tested |

If you try one of these, please [report what you find](../CONTRIBUTING.md).

## What is inside

The DD7006 has three boards stacked together:

| Board | Job | In this project |
| --- | --- | --- |
| **Radio board** | Talks to the blinds on 433 MHz | **Reused, unchanged** |
| Main board | An ESP32 that connects to the app and the cloud | Replaced by our controller. Keep it |
| Power board | Takes power from the Ethernet cable (PoE) | Not used. Keep it |

<img src="images/stock-hub-main-board.jpg" width="560" alt="DD7006 main board with the 433 MHz antenna, J3 pins, ESP32, USB-C, Ethernet and button labelled">

*DD7006 main board, with the radio board and power board removed.*

| Radio board in place | Power board |
| --- | --- |
| <img src="images/stock-hub-radio-fitted.jpg" width="380" alt="Green radio board on the main board, with the pin names SLEEP, TX, RX, +3.3V, GND and ANT"> | <img src="images/stock-hub-power-board.jpg" width="330" alt="DD7006-POWER board"> |

*Left: the pin names are printed next to `J3`. The three wires are from our own measurements; your hub does not have them.*

## Take the radio board out

> [!IMPORTANT]
> The boards are **soldered** together, so you need a soldering iron and some practice. Removing the radio board ends the
> stock hub's control of its blinds. Read [Before you start](INSTALLATION.md#1-before-you-start) first.

1. Unplug USB **and** the Ethernet cable, which can also carry power.
2. Remove the case screws and keep them: they fit [our printed case](../hardware/controller-v5/README.md#screws).
3. Take photos of both sides before you unsolder anything.
4. On the DD7006, unsolder the pin headers that hold the power board, and lift it off.
5. Unsolder the six `J3` pins of the radio board. Clear them with solder wick or a pump until the board comes off by
   itself. **Do not pull or pry it**: that tears the pads.
6. Check that all six holes are open and no two pads are bridged.

White glue on the boards is normal. Remove only what is in the way.

Next: [Hardware](HARDWARE.md), to fit the radio board to the new controller.
