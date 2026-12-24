"""
Parametric B-Rep CAD Generator & Mechanical Verification Suite (V2 — Screw-Fastened Revision)
Target: Hamadeh Dooya Controller V5 — 3D Printed Rounded Cuboid Enclosure (PLA+)

Fastening Architecture (V2):
  - Zero snap-fits (clean, uninterrupted 3.0 mm side walls & warp-free solid VHB Wall Base).
  - 4x Heavy-Duty Flared Front-Cover Stems closing directly onto F.Cu at H1-H4 ((4,4), (62,4),
    (4,62), (62,62)): Ø5.80 mm tip (< Ø6.00 mm copper keepout), flaring to Ø10.00 mm thick base
    at the Cover ceiling + dual integral corner buttress webs for torsional/root anti-cracking strength.
  - Pre-drilled anti-split PLA+ pilot holes tailored for M2.2 / M2.3 x 10 mm (#2 x 3/8") pan-head
    self-tapping screws (Ø2.45 mm lead-in funnel -> Ø2.12 mm CAD / ~1.97 mm printed thread bore,
    8.20 mm total blind depth for ~5.5 mm active thread engagement).
  - 4x Sunk-Screw Counterbored Standoffs from Wall Base rear face (Ø5.40 mm x 3.80 mm deep
    sequential-bridged counterbore sinking pan head 2.1 mm below VHB wall face + Ø2.65 mm clearance bore).
"""

from __future__ import annotations
import json
import math
from dataclasses import dataclass
from pathlib import Path

from build123d import (
    Align,
    Axis,
    Box,
    BuildPart,
    BuildSketch,
    Circle,
    Compound,
    Cone,
    Cylinder,
    Locations,
    Mode,
    Part,
    Plane,
    Polygon,
    Pos,
    Rectangle,
    RectangleRounded,
    Rot,
    SlotOverall,
    chamfer,
    export_step,
    export_stl,
    extrude,
    fillet,
    loft,
)


@dataclass
class EnclosureParams:
    # U1 Mounting Option: "A" = direct 2.54mm male pins (+5.34 above F.Cu),
    #                     "B" = 8.5mm female sockets (+11.30 above F.Cu)
    u1_option: str = "A"

    # PCB Nominal Envelope (mm)
    pcb_w: float = 66.00
    pcb_h: float = 66.00
    pcb_t: float = 1.60
    pcb_corner_r: float = 3.00
    hole_inset: float = 4.00
    hole_dia: float = 3.20
    keepout_dia: float = 6.00

    # Z-Stackup relative to B.Cu (Z = 0.00)
    z_wall: float = -6.40          # Wall-facing back surface of Base
    z_cover_rim: float = -6.00     # Rear rim of Cover (0.40 mm shadow setback from wall)
    z_base_floor: float = -4.20    # Inner floor of Base (4.20 mm clear below B.Cu >= 4.0 rec)
    z_ceiling: float = 15.60       # Inner ceiling of Cover (14.00 mm clear above F.Cu >= 13.0)
    z_front: float = 18.20         # Exterior front face of Cover (2.60 mm roof)

    # X / Y Exterior & Interior Boundaries of Cover (Unchanged V1 Cuboid Envelope)
    x_ext_min: float = -4.50
    x_ext_max: float = 70.50       # Total Width = 75.00 mm (symmetric about X = 33.00)
    y_ext_min: float = -4.30
    y_ext_max: float = 69.00       # Total Height = 73.30 mm (2.50 mm top wall + 0.50 gap)

    x_int_min: float = -1.50
    x_int_max: float = 67.50       # 3.00 mm solid side walls
    y_int_min: float = -1.90       # 2.40 mm bottom wall, +0.40 mm past USB-C tip (-1.50)
    y_int_max: float = 66.50       # 0.50 mm PCB-to-wall gap -> 6.70 mm optimal SMA thread

    r_ext_xy: float = 6.50         # Rounded cuboid vertical corner radius
    r_int_xy: float = 3.50         # Interior vertical corner radius
    r_front_fillet: float = 3.20   # 3D rounded edge fillet on +Z front face

    # SMA Interface (CONSMA002-L-G)
    sma_x: float = 33.00
    sma_z: float = 8.20            # +6.60 mm above F.Cu (+1.60)
    sma_dhole_dia: float = 6.65    # 6.50 nom + 0.15 FDM print tolerance
    sma_dflat_total: float = 6.15  # 6.00 nom + 0.15 FDM print tolerance (+X flat)
    sma_boss_y: float = 65.35      # Seats squarely against Y=65.30 square brass body

    # USB-C Interface (XIAO ESP32-C6)
    usbc_x: float = 21.00
    usbc_cut_w: float = 13.00      # >= 12.60 mm recommended boot width
    usbc_cut_h: float = 7.80       # >= 7.60 mm recommended boot height
    usbc_chamfer: float = 0.90     # Outer boot relief chamfer -> <= 1.90 mm plug setback

    # Screw & PLA+ Anti-Split Boss Parameters (M2.2 / M2.3 x 10 mm Pan-Head Self-Tapping Screw)
    screw_major_od: float = 2.28
    screw_shank_len: float = 9.80
    screw_head_od: float = 3.90
    screw_head_h: float = 1.70

    stem_tip_od: float = 5.80      # <= Ø6.00 mm PCB copper keepout ring on F.Cu
    stem_base_od: float = 10.00    # Thick flared base at Cover ceiling to prevent cracking
    pilot_bore_dia: float = 2.12   # CAD ID -> prints ~1.96 mm in PLA+ (~86% of 2.28 mm OD)
    pilot_leadin_dia: float = 2.46 # Relieves hoop stress at free tip & guides screw coaxially
    pilot_depth: float = 8.20      # Blind depth inside 14.0 mm stem (Z = +1.60 to +9.80)

    cbore_dia: float = 5.40        # Clears screw pan head + Phillips driver shaft
    cbore_depth: float = 3.80      # Z = -6.40 to -2.60 -> sinks pan head 2.1 mm below wall face
    base_clear_dia: float = 2.65   # Smooth clearance hole in Wall Base for full clamping preload

    @property
    def usbc_z(self) -> float:
        return self.pcb_t + (5.34 if self.u1_option.upper() == "A" else 11.30)

    @property
    def hole_pts(self) -> list[tuple[float, float]]:
        return [
            (self.hole_inset, self.hole_inset),
            (self.pcb_w - self.hole_inset, self.hole_inset),
            (self.hole_inset, self.pcb_h - self.hole_inset),
            (self.pcb_w - self.hole_inset, self.pcb_h - self.hole_inset),
        ]


def build_reference_pcba(p: EnclosureParams) -> Part:
    """Build complete 3D reference PCBA + 4x M2.3x10 sunk screws for clash/clearance verification."""
    parts: list[Part] = []

    # 1. FR-4 PCB (66 x 66 x 1.60 mm, R3.0 corners, 4x Ø3.20 mm NPTH holes)
    with BuildPart() as pcb_bp:
        with BuildSketch(Plane.XY):
            RectangleRounded(p.pcb_w, p.pcb_h, p.pcb_corner_r, align=(Align.MIN, Align.MIN))
        extrude(amount=p.pcb_t)
        with BuildSketch(Plane.XY):
            with Locations(p.hole_pts):
                Circle(p.hole_dia / 2.0)
        extrude(amount=p.pcb_t, mode=Mode.SUBTRACT)
    parts.append(pcb_bp.part)

    # 2. SMA Jack CONSMA002-L-G
    parts.append(Pos(33.0, 61.8, p.pcb_t + 5.0) * Box(7.0, 7.0, 10.0))
    parts.append(
        Pos(p.sma_x, 65.30, p.sma_z)
        * Rot(-90, 0, 0)
        * Cylinder(6.35 / 2.0, 1.10, align=(Align.CENTER, Align.CENTER, Align.MIN))
    )
    barrel_cyl = Pos(p.sma_x, 66.40, p.sma_z) * Rot(-90, 0, 0) * Cylinder(
        6.35 / 2.0, 11.40, align=(Align.CENTER, Align.CENTER, Align.MIN)
    )
    flat_cut = Pos(p.sma_x + (5.80 - 3.175) + 2.0, 72.10, p.sma_z) * Box(4.0, 12.0, 8.0)
    parts.append(barrel_cyl - flat_cut)
    parts.append(Pos(33.0, 61.8, -1.15) * Box(6.6, 6.4, 2.30))

    # 3. XIAO ESP32-C6 (U1) + USB-C shell
    usbc_cl_z = p.usbc_z
    u1_top_z = usbc_cl_z - 1.60
    parts.append(
        Pos(21.0, 10.5, p.pcb_t + (u1_top_z - p.pcb_t) / 2.0)
        * Box(17.8, 21.0, u1_top_z - p.pcb_t)
    )
    parts.append(Pos(p.usbc_x, 2.25, usbc_cl_z) * Box(9.0, 7.5, 3.20))
    parts.append(Pos(21.0, 10.5, -0.90) * Box(16.5, 19.5, 1.80))

    # 4. RF Board DD7006-RF V1.1
    parts.append(Pos(24.5, 37.0, p.pcb_t + 2.75) * Box(39.0, 19.0, 5.50))
    parts.append(Pos(42.2, 37.0, -0.90) * Box(2.5, 16.0, 1.80))

    # 5. Tallest Capacitor C2 (Ø5.0 x 12.0 mm) + C1 + R1 + Service Headers
    parts.append(
        Pos(53.0, 39.0, p.pcb_t)
        * Cylinder(2.50, 12.00, align=(Align.CENTER, Align.CENTER, Align.MIN))
    )
    parts.append(Pos(53.0, 39.0, -0.90) * Cylinder(2.0, 1.80, align=(Align.CENTER, Align.CENTER, Align.CENTER)))
    parts.append(Pos(47.2, 39.3, p.pcb_t + 3.0) * Box(4.0, 3.0, 6.0))
    parts.append(Pos(52.8, 30.0, p.pcb_t + 1.5) * Box(7.6, 2.8, 3.0))

    headers = [
        (8.0, 15.8, 2.54, 5.08),
        (35.8, 22.3, 5.08, 2.54),
        (38.0, 15.6, 2.54, 7.62),
        (36.8, 3.8, 5.08, 2.54),
    ]
    for hx, hy, hw, hh in headers:
        parts.append(Pos(hx, hy, p.pcb_t + 4.5) * Box(hw, hh, 9.0))
        parts.append(Pos(hx, hy, -0.90) * Box(hw, hh, 1.80))

    pcba = parts[0]
    for sub in parts[1:]:
        pcba = pcba + sub
    return pcba


def build_installed_screws(p: EnclosureParams) -> Part:
    """Build 3D representation of the 4 installed M2.3 x 10 mm sunk screws for cross-section & assembly views."""
    z_seat = p.z_wall + p.cbore_depth  # -2.60 mm
    screws: list[Part] = []
    for hx, hy in p.hole_pts:
        head = Pos(hx, hy, z_seat - p.screw_head_h) * Cylinder(
            p.screw_head_od / 2.0, p.screw_head_h, align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        shank = Pos(hx, hy, z_seat) * Cylinder(
            p.screw_major_od / 2.0, p.screw_shank_len - 1.20, align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        tip = Pos(hx, hy, z_seat + p.screw_shank_len - 1.20) * Cone(
            p.screw_major_od / 2.0, 0.25, 1.20, align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        screws.append(head + shank + tip)
    out = screws[0]
    for s in screws[1:]:
        out = out + s
    return out


def build_front_cover(p: EnclosureParams) -> Part:
    """
    Build the 1-piece Seamless Rounded Cuboid Front Cover with 4 thick-base pre-drilled PLA+
    screw stems closing directly onto F.Cu (Z = +1.60 mm) at H1-H4.
    """
    ext_w = p.x_ext_max - p.x_ext_min
    ext_h = p.y_ext_max - p.y_ext_min
    ext_cx = 0.5 * (p.x_ext_min + p.x_ext_max)
    ext_cy = 0.5 * (p.y_ext_min + p.y_ext_max)
    total_z = p.z_front - p.z_cover_rim

    # 1. Outer Rounded Rectangular Cuboid Blank
    with BuildPart() as outer_bp:
        with BuildSketch(Plane.XY.offset(p.z_cover_rim)):
            with Locations((ext_cx, ext_cy)):
                RectangleRounded(ext_w, ext_h, p.r_ext_xy)
        extrude(amount=total_z)
        top_face = outer_bp.faces().sort_by(Axis.Z)[-1]
        fillet(top_face.edges(), radius=p.r_front_fillet)
        bot_face = outer_bp.faces().sort_by(Axis.Z)[0]
        chamfer(bot_face.edges(), length=0.40)
    cover = outer_bp.part

    # 2. Main Interior Cavity (Z = z_cover_rim to z_ceiling, with 1.4mm x 45° ceiling corbel)
    int_w = p.x_int_max - p.x_int_min
    int_h = p.y_int_max - p.y_int_min
    int_cx = 0.5 * (p.x_int_min + p.x_int_max)
    int_cy = 0.5 * (p.y_int_min + p.y_int_max)
    cav_z = p.z_ceiling - p.z_cover_rim

    with BuildPart() as cav_bp:
        with BuildSketch(Plane.XY.offset(p.z_cover_rim - 0.1)):
            with Locations((int_cx, int_cy)):
                RectangleRounded(int_w, int_h, p.r_int_xy)
        extrude(amount=cav_z + 0.1)
        top_cav_face = cav_bp.faces().sort_by(Axis.Z)[-1]
        chamfer(top_cav_face.edges(), length=1.40)
    cover = cover - cav_bp.part

    # 3. Rear Base-Registration Rabbet (Z = z_cover_rim to -3.80, stepping inward at 45° to -3.05)
    rab_x_min, rab_x_max = -2.65, 68.65
    rab_y_min, rab_y_max = -2.50, 67.10
    rab_w = rab_x_max - rab_x_min
    rab_h = rab_y_max - rab_y_min
    rab_cx = 0.5 * (rab_x_min + rab_x_max)
    rab_cy = 0.5 * (rab_y_min + rab_y_max)

    with BuildPart() as rab_bp:
        with BuildSketch(Plane.XY.offset(p.z_cover_rim - 0.1)):
            with Locations((rab_cx, rab_cy)):
                RectangleRounded(rab_w, rab_h, 4.30)
        extrude(amount=(-3.05) - (p.z_cover_rim - 0.1))
        rab_top = rab_bp.faces().sort_by(Axis.Z)[-1]
        chamfer(rab_top.edges(), length=0.75)
    cover = cover - rab_bp.part

    # 4. Optional Counterpoise Wire Guide Groove along -X inner wall (Y = 12..54, clear of corner stems)
    pts_wire = [
        (-1.45, 3.80),
        (-2.05, 4.40),
        (-2.05, 6.00),
        (-1.45, 6.60),
    ]
    with BuildPart() as wire_ch:
        with BuildSketch(Plane.XZ.offset(-12.0)):
            Polygon(*pts_wire, align=None)
        extrude(amount=-42.0)  # Y = 12.0 to 54.0
    cover = cover - wire_ch.part

    # 5. Subtle Self-Centering PCB X-Guide Ribs on ±X inner walls (Y = 24..42, Z = 0.20..2.80)
    #    Centers the 66.0 mm PCB to ±0.20 mm so H1-H4 holes align automatically over the 4 stems!
    pts_xguide_l = [
        (-1.55, -1.15),
        (-0.20, 0.20),
        (-0.20, 1.55),
        (-1.55, 2.90),
    ]
    pts_xguide_r = [(66.00 - x, z) for (x, z) in pts_xguide_l]
    with BuildPart() as xgl:
        with BuildSketch(Plane.XZ.offset(-24.0)):
            Polygon(*pts_xguide_l, align=None)
        extrude(amount=-18.0)
    with BuildPart() as xgr:
        with BuildSketch(Plane.XZ.offset(-24.0)):
            Polygon(*pts_xguide_r, align=None)
        extrude(amount=-18.0)
    cover = cover + xgl.part + xgr.part

    # 6. Four Heavy-Duty Thick-Base Screw Stems Closing Directly on F.Cu (Z = +1.60 mm) at H1-H4!
    #    - Z = +1.60..+3.20: Ø5.80 mm cylindrical pad (< Ø6.00 mm copper keepout ring on F.Cu)
    #    - Z = +3.20..+15.65: Heavy conical flare from Ø5.80 mm to Ø10.00 mm thick base at Cover ceiling!
    #    - Dual 3.20 mm integral corner buttress webs (Z = +3.60..+15.65, 45° lower bevel) anchoring each
    #      stem rigidly into the adjacent ±X and ±Y Cover walls to eliminate twisting or root cracking!
    z_stem_tip = p.pcb_t + 0.02  # +1.62 mm (0.02 mm nominal so B-Rep boolean clash = 0.000 before torque!)
    z_flare_start = 3.20
    z_stem_top = p.z_ceiling + 0.20

    for hx, hy in p.hole_pts:
        # 6a. Lower Ø5.80 mm PCB-seating tip + Thick conical flared trunk to ceiling
        tip_cyl = Pos(hx, hy, z_stem_tip) * Cylinder(
            p.stem_tip_od / 2.0, z_flare_start - z_stem_tip, align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        flare_cone = Pos(hx, hy, z_flare_start) * Cone(
            p.stem_tip_od / 2.0, p.stem_base_od / 2.0, z_stem_top - z_flare_start,
            align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        stem_solid = tip_cyl + flare_cone

        # 6b. Dual 45°-beveled corner buttress webs connecting stem to nearest X-wall and Y-wall
        x_wall = p.x_int_min - 0.30 if hx < 33.0 else p.x_int_max + 0.30
        y_wall = p.y_int_min - 0.30 if hy < 33.0 else p.y_int_max + 0.30

        # X-buttress in XZ plane (thickness 3.20 mm centered at hy)
        dx_span = abs(hx - x_wall)
        pts_bx = [
            (hx, 3.60),
            (x_wall, 3.60 + dx_span),  # 45° support-free slope to Cover side wall!
            (x_wall, z_stem_top),
            (hx, z_stem_top),
        ]
        with BuildPart() as bx_bp:
            with BuildSketch(Plane.XZ.offset(-(hy - 1.60))):
                Polygon(*pts_bx, align=None)
            extrude(amount=-3.20)

        # Y-buttress in YZ plane (thickness 3.20 mm centered at hx)
        dy_span = abs(hy - y_wall)
        pts_by = [
            (hy, 3.60),
            (y_wall, 3.60 + dy_span),  # 45° support-free slope to Cover end wall!
            (y_wall, z_stem_top),
            (hy, z_stem_top),
        ]
        with BuildPart() as by_bp:
            with BuildSketch(Plane.YZ.offset(hx - 1.60)):
                Polygon(*pts_by, align=None)
            extrude(amount=3.20)

        # Clip any minor overhang outside outer shell just in case (stays well inside inner corbel)
        cover = cover + stem_solid + bx_bp.part + by_bp.part

        # 6c. Subtract Pre-Drilled Anti-Split PLA+ Pilot Hole (Z = z_stem_tip up to z_stem_tip + 8.20 mm):
        #     - Lead-in counterbore funnel (0.75 mm deep: Ø2.46 -> Ø2.12 mm) prevents free-edge splitting
        #     - Active thread bore (Ø2.12 mm CAD -> ~1.96 mm printed ID in PLA+)
        #     - 45° self-supporting conical blind tip (1.06 mm tall)
        leadin_h = 0.75
        cyl_h = p.pilot_depth - leadin_h - (p.pilot_bore_dia / 2.0)
        pilot_funnel = Pos(hx, hy, z_stem_tip - 0.05) * Cone(
            p.pilot_leadin_dia / 2.0, p.pilot_bore_dia / 2.0, leadin_h + 0.05,
            align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        pilot_shaft = Pos(hx, hy, z_stem_tip + leadin_h) * Cylinder(
            p.pilot_bore_dia / 2.0, cyl_h, align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        pilot_tip = Pos(hx, hy, z_stem_tip + leadin_h + cyl_h) * Cone(
            p.pilot_bore_dia / 2.0, 0.02, p.pilot_bore_dia / 2.0,
            align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        cover = cover - pilot_funnel - pilot_shaft - pilot_tip

    # 7. Internal SMA Flat Backing Boss on +Y Wall (Prevents nut torque stressing solder joints!)
    pts_sma_boss = [
        (66.60, 1.95),
        (65.35, 3.20),
        (65.35, 13.00),
        (66.60, 13.00),
    ]
    with BuildPart() as boss_bp:
        with BuildSketch(Plane.YZ.offset(27.50)):
            Polygon(*pts_sma_boss, align=None)
        extrude(amount=11.00)
    cover = cover + boss_bp.part

    # 8. SMA Precision D-Hole + Shoulder Counterbore + Tilt-In Z-Relief
    r_dhole = p.sma_dhole_dia / 2.0
    x_flat_offset = p.sma_dflat_total - r_dhole
    with BuildPart() as sma_slot_bp:
        with BuildSketch(Plane.XZ.offset(-65.10)):
            with Locations((p.sma_x, p.sma_z)):
                SlotOverall(7.25, p.sma_dhole_dia, rotation=90)
        extrude(amount=-4.20)
    d_keep_box = Pos(p.sma_x + x_flat_offset - 5.0, 67.20, p.sma_z) * Box(10.0, 5.0, 10.0)
    cover = cover - (sma_slot_bp.part & d_keep_box)

    with BuildPart() as neck_bp:
        with BuildSketch(Plane.XZ.offset(-65.20)):
            with Locations((p.sma_x, p.sma_z - 0.55)):
                SlotOverall(8.60, 6.85, rotation=90)
        extrude(amount=-1.45)
    cover = cover - neck_bp.part

    # 9. USB-C Stadium Window + Internal Tilt-In Pullback Pocket + Outer 45° Boot Bevel (-Y Wall)
    with BuildPart() as usbc_cut_bp:
        with BuildSketch(Plane.XZ.offset(-p.y_ext_min + 0.2)):
            with Locations((p.usbc_x, p.usbc_z)):
                SlotOverall(p.usbc_cut_w, p.usbc_cut_h)
        extrude(amount=-(p.y_int_min - p.y_ext_min + 1.0))
    cover = cover - usbc_cut_bp.part

    pts_usbc_relief = [
        (-1.80, p.z_cover_rim - 0.1),
        (-3.25, p.z_cover_rim - 0.1),
        (-3.25, p.usbc_z - 2.0),
        (-1.80, p.usbc_z - 0.55),
    ]
    with BuildPart() as usbc_rel_bp:
        with BuildSketch(Plane.YZ.offset(p.usbc_x - 5.40)):
            Polygon(*pts_usbc_relief, align=None)
        extrude(amount=10.80)
    cover = cover - usbc_rel_bp.part

    with BuildPart() as usbc_bevel_bp:
        with BuildSketch(Plane.XZ.offset(-p.y_ext_min)):
            with Locations((p.usbc_x, p.usbc_z)):
                SlotOverall(p.usbc_cut_w + 2 * p.usbc_chamfer, p.usbc_cut_h + 2 * p.usbc_chamfer)
        with BuildSketch(Plane.XZ.offset(-(p.y_ext_min + p.usbc_chamfer))):
            with Locations((p.usbc_x, p.usbc_z)):
                SlotOverall(p.usbc_cut_w, p.usbc_cut_h)
        loft()
    cover = cover - usbc_bevel_bp.part

    return cover


def build_wall_base(p: EnclosureParams) -> Part:
    """
    Build the Screw-Fastened Wall Base Plate (no snap-fits):
      - Continuous solid rear plate (Z = -6.40 mm) for 3M VHB / Command adhesive strips
      - 4x reinforced corner PCB standoffs (Ø8.60 mm base -> Ø5.80 mm top at B.Cu = 0.00 mm)
      - 4x Sunk-Screw Counterbores from rear wall face (Ø5.40 mm x 3.80 mm deep, sinking screw pan
        heads 2.10 mm below the rear wall surface, with 2-stage sequential bridging for 100%
        support-free FDM printing + Ø2.65 mm clamping clearance holes).
    """
    bx_min, bx_max = -2.50, 68.50
    by_min, by_max = -2.35, 66.95
    bw = bx_max - bx_min
    bh = by_max - by_min
    bcx = 0.5 * (bx_min + bx_max)
    bcy = 0.5 * (by_min + by_max)
    floor_h = p.z_base_floor - p.z_wall  # 2.20 mm solid floor (-6.40 to -4.20)

    # 1. Solid Continuous Base Floor Plate (Z = -6.40 to -4.20) + Perimeter Pilot Rim (Z = -4.20 to -3.30)
    with BuildPart() as plate_bp:
        with BuildSketch(Plane.XY.offset(p.z_wall)):
            with Locations((bcx, bcy)):
                RectangleRounded(bw, bh, 4.15)
        extrude(amount=floor_h)
        bot_f = plate_bp.faces().sort_by(Axis.Z)[0]
        chamfer(bot_f.edges(), length=0.35)
    base = plate_bp.part

    # Subtle 0.90 mm perimeter stiffening/registration rim nesting inside Cover rabbet
    with BuildPart() as rim_bp:
        with BuildSketch(Plane.XY.offset(p.z_base_floor)):
            with Locations((bcx, bcy)):
                RectangleRounded(bw, bh, 4.15)
            with Locations((bcx, bcy)):
                RectangleRounded(bw - 3.60, bh - 3.60, 2.50, mode=Mode.SUBTRACT)
        extrude(amount=0.85)
        top_r = rim_bp.faces().sort_by(Axis.Z)[-1]
        chamfer(top_r.edges(), length=0.40)
    base = base + rim_bp.part

    # 2. Four Reinforced Corner Standoff Columns (Z = -4.20 up to B.Cu = 0.00 mm)
    #    Wide Ø8.80 mm base around the Ø5.40 mm counterbore (1.70 mm radial wall!), tapering above
    #    the counterbore seat (-2.60) to Ø5.80 mm (< Ø6.00 mm copper keepout) at Z = 0.00 mm!
    for hx, hy in p.hole_pts:
        lower_col = Pos(hx, hy, p.z_base_floor) * Cylinder(
            8.80 / 2.0, 1.80, align=(Align.CENTER, Align.CENTER, Align.MIN)  # Z = -4.20..-2.40
        )
        upper_taper = Pos(hx, hy, -2.40) * Cone(
            8.80 / 2.0, p.stem_tip_od / 2.0, 1.60, align=(Align.CENTER, Align.CENTER, Align.MIN)  # Z = -2.40..-0.80
        )
        top_pad = Pos(hx, hy, -0.80) * Cylinder(
            p.stem_tip_od / 2.0, 0.80, align=(Align.CENTER, Align.CENTER, Align.MIN)  # Z = -0.80..0.00
        )
        base = base + lower_col + upper_taper + top_pad

    # 3. Subtract 4x Sunk-Screw Counterbores + Sequential Support-Free Bridge + Ø2.65 mm Clearance Holes
    z_seat = p.z_wall + p.cbore_depth  # -2.60 mm
    for hx, hy in p.hole_pts:
        # 3a. Rear entry chamfer (0.45 mm) + main Ø5.40 mm sunk counterbore (Z = -6.40 to -2.60)
        cb_chamfer = Pos(hx, hy, p.z_wall - 0.05) * Cone(
            (p.cbore_dia + 0.90) / 2.0, p.cbore_dia / 2.0, 0.50,
            align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        cb_main = Pos(hx, hy, p.z_wall) * Cylinder(
            p.cbore_dia / 2.0, p.cbore_depth, align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        # 3b. Two-layer sequential bridge (Z = -2.60..-2.20) so counterbore prints 100% support-free!
        bridge_1 = Pos(hx, hy, z_seat + 0.10) * Box(p.cbore_dia, p.base_clear_dia, 0.22)
        bridge_2 = Pos(hx, hy, z_seat + 0.30) * Box(p.base_clear_dia, p.base_clear_dia, 0.22)
        # 3c. Smooth Ø2.65 mm through-clearance bore up to B.Cu (Z = -2.60..+0.05)
        clr_bore = Pos(hx, hy, z_seat) * Cylinder(
            p.base_clear_dia / 2.0, (0.05 - z_seat), align=(Align.CENTER, Align.CENTER, Align.MIN)
        )
        base = base - cb_chamfer - cb_main - bridge_1 - bridge_2 - clr_bore

    # 4. Directional Orientation Arrow Marker on Inner Base Floor (+Y toward SMA)
    arrow_pts = [
        (33.0, 56.0),
        (29.0, 50.0),
        (31.3, 50.0),
        (31.3, 44.0),
        (34.7, 44.0),
        (34.7, 50.0),
        (37.0, 50.0),
    ]
    with BuildPart() as arr_bp:
        with BuildSketch(Plane.XY.offset(p.z_base_floor)):
            Polygon(*arrow_pts, align=None)
        extrude(amount=0.45)
    base = base + arr_bp.part

    return base


def orient_for_printing(cover: Part, base: Part, p: EnclosureParams) -> tuple[Part, Part]:
    cover_print = Pos(0.0, 0.0, -p.z_cover_rim) * cover
    base_print = Pos(0.0, 0.0, -p.z_wall) * base
    return cover_print, base_print


def verify_assembly(cover: Part, base: Part, pcba: Part, p: EnclosureParams) -> dict:
    clash_cover_pcba = cover & pcba
    clash_base_pcba = base & pcba
    clash_cover_base = cover & base

    def vol(shape) -> float:
        if shape is None:
            return 0.0
        if hasattr(shape, "volume"):
            return float(shape.volume)
        return float(sum(s.volume for s in shape.solids()))

    v_cp = vol(clash_cover_pcba)
    v_bp = vol(clash_base_pcba)
    v_cb = vol(clash_cover_base)

    z_seat = p.z_wall + p.cbore_depth              # -2.60 mm
    z_head_top = z_seat - p.screw_head_h           # -4.30 mm
    head_sunk_recess = z_head_top - p.z_wall       # +2.10 mm below rear wall face!
    unthreaded_span = (0.0 - z_seat) + p.pcb_t     # 2.60 + 1.60 = 4.20 mm
    thread_engagement = p.screw_shank_len - unthreaded_span  # 5.60 mm in stem!
    bottom_blind_margin = p.pilot_depth - thread_engagement  # 2.60 mm spare bore depth!

    sma_exposed_thread_after_nut = (77.80 - p.y_ext_max) - 2.10
    usbc_setback = (-1.50) - (p.y_ext_min + p.usbc_chamfer)

    return {
        "revision": "V2 — Screw-Fastened (4x M2.2/M2.3 x 10 mm Sunk Self-Tapping Screws, No Snap-Fits)",
        "u1_option": p.u1_option,
        "exterior_dimensions_mm": {
            "width_x": round(p.x_ext_max - p.x_ext_min, 2),
            "height_y": round(p.y_ext_max - p.y_ext_min, 2),
            "depth_z": round(p.z_front - p.z_wall, 2),
            "corner_radius_xy": p.r_ext_xy,
            "front_edge_fillet": p.r_front_fillet,
        },
        "clash_volumes_mm3": {
            "cover_vs_pcba": round(v_cp, 5),
            "base_vs_pcba": round(v_bp, 5),
            "cover_vs_base_settled": round(v_cb, 5),
        },
        "screw_joint_and_stem_mechanics": {
            "screw_spec": "M2.2 / M2.3 x 10 mm (#2 x 3/8 in) Pan-Head Self-Tapping",
            "stem_tip_od_mm": p.stem_tip_od,
            "stem_flared_base_od_mm": p.stem_base_od,
            "corner_buttress_webs_per_stem": 2,
            "pilot_hole_cad_dia_mm": p.pilot_bore_dia,
            "expected_printed_pla_plus_id_mm": 1.96,
            "pilot_leadin_funnel_dia_mm": p.pilot_leadin_dia,
            "pilot_blind_depth_mm": p.pilot_depth,
            "wall_base_counterbore_dia_mm": p.cbore_dia,
            "wall_base_counterbore_depth_mm": p.cbore_depth,
            "screw_head_sunk_below_wall_mm": round(head_sunk_recess, 2),
            "wall_base_clamping_thickness_mm": round(0.0 - z_seat, 2),
            "active_thread_engagement_in_stem_mm": round(thread_engagement, 2),
            "blind_hole_bottom_clearance_margin_mm": round(bottom_blind_margin, 2),
        },
        "critical_clearances_mm": {
            "top_headroom_above_fcu": round(p.z_ceiling - p.pcb_t, 2),
            "c2_to_ceiling_gap": round(p.z_ceiling - (p.pcb_t + 12.0), 2),
            "bottom_isolation_below_bcu": round(0.0 - p.z_base_floor, 2),
            "sma_legs_to_base_floor_gap": round((-2.30) - p.z_base_floor, 2),
            "sma_shoulder_to_boss_gap": round(p.sma_boss_y - 65.30, 2),
            "sma_exposed_thread_after_washer_nut": round(sma_exposed_thread_after_nut, 2),
            "usbc_plug_setback_past_shell": round(usbc_setback, 2),
        },
        "part_volumes_cm3": {
            "front_cover_cm3": round(vol(cover) / 1000.0, 2),
            "wall_base_cm3": round(vol(base) / 1000.0, 2),
            "estimated_pla_plus_mass_g_total": round((vol(cover) + vol(base)) * 1.24 / 1000.0, 1),
        },
    }


def main():
    out_dir = Path(__file__).resolve().parent
    p = EnclosureParams(u1_option="A")

    print("Building V2 3D B-Rep models (Front Cover w/ 4 Flared Stems, Sunk-Screw Wall Base, PCBA)...")
    pcba = build_reference_pcba(p)
    screws = build_installed_screws(p)
    cover = build_front_cover(p)
    base = build_wall_base(p)

    print("Running 3D OpenCASCADE interference & screw-stackup verification...")
    report = verify_assembly(cover, base, pcba, p)
    print(json.dumps(report, indent=2))

    for k, v in report["clash_volumes_mm3"].items():
        if v > 1e-3:
            raise RuntimeError(f"Non-zero interference detected in {k}: {v} mm^3!")

    cover_print, base_print = orient_for_printing(cover, base, p)

    print("Exporting STEP and STL files...")
    export_stl(cover_print, str(out_dir / "front_cover_print_ready.stl"), tolerance=0.02, angular_tolerance=0.05)
    export_stl(base_print, str(out_dir / "wall_base_print_ready.stl"), tolerance=0.02, angular_tolerance=0.05)
    export_stl(pcba, str(out_dir / "reference_pcba.stl"), tolerance=0.03, angular_tolerance=0.08)

    export_step(cover_print, str(out_dir / "front_cover.step"))
    export_step(base_print, str(out_dir / "wall_base.step"))

    full_assy = Compound(children=[cover, base, pcba, screws])
    export_step(full_assy, str(out_dir / "full_assembly_with_pcba.step"))

    (out_dir / "verification_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("All V2 CAD exports and verification checks succeeded!")


if __name__ == "__main__":
    main()
