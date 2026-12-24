# Controller V5 carrier board

Joins a Seeed XIAO ESP32-C6 and a Dooya radio board. Built and in use. Wiring, jumpers and antennas are explained in
[Hardware](../../docs/HARDWARE.md).

| File | Contents |
| --- | --- |
| [`kicad/`](kicad) | KiCad project, schematic and board |
| [`schematic.pdf`](schematic.pdf) | Schematic |
| [`gerbers/`](gerbers) | The Gerber zip the working boards were made from |
| [`BOM.csv`](BOM.csv) | Parts |
| [`enclosure/`](enclosure) | OpenSCAD source and STL |

The ground pours are not stored filled. In KiCad, press `B` (fill all zones) before you check or export the board;
KiCad's DRC then reports no unconnected items.

## Ordering the board

Upload the Gerber zip as it is.

| Setting | Value |
| --- | --- |
| Size | 66 × 66 mm |
| Layers | 2 |
| Material | FR-4 |
| **Thickness** | **1.6 mm** (the antenna feed depends on it) |
| Track / spacing | 6 / 6 mil |
| Smallest hole | 0.3 mm |
| Finish | Lead-free HASL or ENIG |
| Vias | Tented |
| Copper | 1 oz |

## Assembly

1. Solder `R1`, `C1` and `C2`. `C2` is polarised: **+** goes to the square pad.
2. Solder the jumpers and `J_DBG`, then the SMA connector.
3. Solder the XIAO on its headers, **USB-C toward the bottom edge**.
4. Solder the radio board into `J3` with its square pad (`SLEEP`) in the square pad: **green board components up, blue
   board components down**. See the labelled photos in
   [Fitting the radio board](../../docs/HARDWARE.md#fitting-the-radio-board).
5. Fit the jumper on `J_3V3`. Leave `J_SLP` open and `J_5V` empty.
6. Before powering it, check that +3.3 V and GND are not shorted.

> [!WARNING]
> `J_5V` is wired straight to the XIAO's 5 V pin. Never power it while USB-C is plugged in.

## Enclosure

74 × 74 × 28 mm, three parts that click together without screws, with two keyholes 55 mm apart for the wall.

| Print setting | Value |
| --- | --- |
| Material | PLA+ |
| Layer height | 0.20 mm |
| Walls | 4-6 |
| Infill | 20 % gyroid |
| Supports | None |

Assembly:

1. Hold the middle frame face down. Tilt the board slightly, pass the SMA connector through the top hole and lay the
   board flat.
2. Fit the SMA washer and nut, hand-tight plus a little (0.57 N·m at most).
3. Press the back tray on until its 4 clips click.
4. Press the front cap on until its 4 clips click.

To open it, use the small notches along the bottom edge. Clearances for other printers and plugs are parameters at the
top of the `.scad` file.
