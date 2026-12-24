# Controller V5 carrier board

Joins a Seeed XIAO ESP32-C6 and a Dooya radio board. Built and in use. Wiring, jumpers and antennas are explained in
[Hardware](../../docs/HARDWARE.md).

| File | Contents |
| --- | --- |
| [`kicad/`](kicad) | KiCad project, schematic and board |
| [`schematic.pdf`](schematic.pdf) | Schematic |
| [`gerbers/`](gerbers) | The Gerber zip the working boards were made from |
| [`BOM.csv`](BOM.csv) | Parts |
| [`enclosure/`](enclosure) | 3D-printed case: STL, STEP and OpenSCAD files, a screw test coupon and a model of the board |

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

<img src="../../docs/images/enclosure-exploded.png" width="420" alt="Exploded view: front cover, controller board, wall base">

75 × 73.3 × 24.6 mm, two parts. Four screws go in from the back, through the wall base and the board, into posts in the
front cover. Their heads sit 2 mm below the surface, so the back stays flat for adhesive strips.

| File in [`enclosure/`](enclosure) | Use |
| --- | --- |
| [`front_cover_print_ready.stl`](enclosure/front_cover_print_ready.stl) | Print this: front cover |
| [`wall_base_print_ready.stl`](enclosure/wall_base_print_ready.stl) | Print this: wall base |
| [`single_stem_test_coupon.stl`](enclosure/single_stem_test_coupon.stl) | Print this **first**: one corner of each part, to test your screws |
| [`front_cover.step`](enclosure/front_cover.step), [`wall_base.step`](enclosure/wall_base.step) | For editing in a CAD program |
| [`generate_enclosure.py`](enclosure/generate_enclosure.py) | **The source.** Makes all the STL and STEP files except the coupon |
| [`generate_stem_coupon.py`](enclosure/generate_stem_coupon.py) | Makes the test coupon from the same model |
| [`enclosure_parametric.scad`](enclosure/enclosure_parametric.scad) | The same two parts for OpenSCAD, if you prefer it |
| [`full_assembly_with_pcba.step`](enclosure/full_assembly_with_pcba.step) | Case, board and screws together |
| [`reference_pcba.stl`](enclosure/reference_pcba.stl) | 3D model of the assembled board, for [your own case](#design-your-own-case). Not for printing |

The case fits a XIAO soldered on its plain pin headers. For one on 8.5 mm female sockets, set `u1_option="B"` in
`main()` of `generate_enclosure.py` and run it. That version passes the script's fit check, but has not been printed.

### Changing the case

The dimensions are at the top of `generate_enclosure.py`, in `EnclosureParams`. After a change, run the script; it stops
with an error if the case would touch the board:

```bash
pip install build123d==0.13.0 trimesh
python generate_enclosure.py
python generate_stem_coupon.py
```

### Screws

<img src="../../docs/images/case-screw.jpg" width="420" alt="Case screw from the stock hub next to a tape measure">

Use the **four screws from the stock hub's own case**. To buy them, ask for:

> **M2.3 × 10 mm pan-head self-tapping screws for plastic, Phillips** (sometimes sold as PA2.3 × 10)

| | Measured from the photo | The case allows |
| --- | --- | --- |
| Length under the head | About 9.6 mm | 10 mm |
| Thread diameter | About 2.2 mm | 2.2-2.3 mm |
| Thread pitch | About 1.0 mm (coarse) | |
| Head diameter | About 3.5 mm | Up to 5 mm |

M2.2 × 10 mm (ST2.2) and #2 × 3/8" screws are close, with a finer thread. Test them in the coupon first. Do not use
screws longer than 10 mm or machine screws.

### Printing

| Setting | Front cover | Wall base | Test coupon |
| --- | --- | --- | --- |
| Material | PLA+ | PLA+ | Same as the case |
| Layer height | 0.20 mm | 0.20 mm | 0.20 mm |
| Walls | 4 | 4 | 4 |
| Infill | 20-25 % gyroid | 20-25 % gyroid | 20-25 % gyroid |
| Supports | **On, touching build plate only** | None | None |

Print the parts as they are oriented in the files. The 4 walls matter: they give the screws solid plastic to bite into.

**Test the screw first.** Print the coupon, clamp a scrap of 1.6 mm board between the two pieces and drive one screw in.
It should bite firmly and not split the post. If it is too tight or too loose, change `pilot_bore_dia` in
`generate_enclosure.py`, then make the coupon again.

### Assembly

1. Lay the front cover face down. Tilt the board, pass the SMA connector through its hole, then lower the USB-C end until
   the board rests on the four posts.
2. Fit the SMA washer and nut, hand-tight plus a little (0.57 N·m at most).
3. Put the wall base on with its **arrow pointing to the SMA connector**.
4. Drive in the four screws by hand. Stop as soon as they are snug; more will strip the plastic.
5. Check that a USB-C cable plugs in fully, then mount the case with adhesive strips.

### Counterpoise wire

Only if you fit the optional [counterpoise wire](../../docs/HARDWARE.md#counterpoise-wire-optional). The printed cover
has no hole for it on purpose, as most builds do not need the wire. Drill one **before** the board goes in.

<img src="../../docs/images/counterpoise-hole.png" width="520" alt="USB-C side of the cover, with the drill position to the left of the USB-C opening">

1. Drill a 2.5 mm hole in the USB-C side. A good spot is about **11 mm to the left of the opening's centre** and level with
   it: there the drill passes only through the wall. From about 13 mm it starts to touch the corner screw post. The exact
   place does not matter to the wire. Go slowly, by hand or with a rotary tool at low speed, so the plastic does not melt.
2. Lead the wire from `SR_CP` to the left wall and along the groove inside it, then out through the hole. This keeps it
   off the radio board and the XIAO.
3. Let the rest hang straight out of the case, away from the antenna.

### Design your own case

[`reference_pcba.stl`](enclosure/reference_pcba.stl) shows the space the assembled board needs, with simple blocks for
the parts. Its origin is the board's corner at the USB-C and `J_3V3` end, with the underside of the board at Z = 0.

| Keep in mind | Value |
| --- | --- |
| Board | 66 × 66 × 1.6 mm |
| Mounting holes | 4, at 4 mm from each edge (58 × 58 mm apart) |
| Widest post on the board around a hole | 6 mm |
| Tallest part above the board's top | 12 mm |
| Leads below the board | 2.3 mm |
| SMA centre | X 33, 8.2 mm above the board's underside |
| USB-C centre | X 21, 6.9 mm above the board's underside |

Keep metal away from the antennas.
