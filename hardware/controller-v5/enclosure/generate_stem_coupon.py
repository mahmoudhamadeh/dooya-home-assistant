"""
Generate 6-Minute Single-Stem & Sunk-Counterbore PLA+ Calibration Test Coupon
Exports:
  - single_stem_test_coupon.stl  (Ready to slice at 0.20mm layer height, 4 wall loops, Supports OFF)
  - single_stem_test_coupon.step (Exact B-Rep STEP model)

Includes two small side-by-side pieces (~3.1 g total PLA+, ~6-8 min print):
  1. Corner Stem Coupon (18 x 18 x 16.6 mm): Exact 1:1 corner cut of the V2 Front Cover stem
     (Ø10.0 mm flared base -> Ø5.80 mm PCB pad, dual 3.2 mm corner buttress webs, Ø2.46 mm funnel
     -> Ø2.12 mm x 8.20 mm pre-drilled PLA+ pilot hole), oriented roof-down on Z=0 so XY hole
     shrinkage and Z-layer orientation match the full print identically.
  2. Sunk-Screw Base Coupon (15 x 15 x 6.4 mm): Exact 1:1 corner cut of the V2 Wall Base standoff
     (Ø5.40 x 3.80 mm deep counterbore + 2-layer sequential bridge + Ø2.65 mm clearance bore) so
     you can test-clamp an actual 1.60 mm PCB corner with your M2.2/M2.3 x 10 mm screw!
"""

from pathlib import Path
import json
import trimesh
from build123d import (
    Align,
    Axis,
    Box,
    BuildPart,
    BuildSketch,
    Compound,
    Cone,
    Cylinder,
    Locations,
    Plane,
    Polygon,
    Pos,
    RectangleRounded,
    Rot,
    chamfer,
    export_step,
    export_stl,
    extrude,
)
from generate_enclosure import EnclosureParams, build_front_cover, build_wall_base


def build_test_coupon():
    out_dir = Path(__file__).resolve().parent
    p = EnclosureParams(u1_option="A")

    # Extract exact 1:1 B-Rep corner H1 (around X=4.0, Y=4.0) directly from the real Cover & Base models!
    cover = build_front_cover(p)
    base = build_wall_base(p)

    # 1. Exact H1 Corner Cut of Front Cover: X in [-4.50..13.50] (18mm), Y in [-4.30..13.70] (18mm),
    #    Z in [pcb_t (+1.60)..z_front (+18.20)] (16.60 mm tall -> exact ceiling + walls + stem + buttresses!)
    #    Note: clipping Y >= -1.85 on the low-Z side avoids half-cutting the USB-C window at X=21 (which starts at X=14.6 anyway!)
    crop_cov_box = Pos(4.50, 4.70, 0.5 * (1.60 + p.z_front)) * Box(18.20, 18.20, p.z_front - 1.60 + 0.10)
    stem_piece_datum = cover & crop_cov_box

    # Flip 180 deg around X so the flat Z = z_front (+18.20) ceiling slice sits flat on Z = 0,
    # and the stem + pre-drilled pilot hole point straight UP (+Z) for zero-support 6-minute printing!
    stem_coupon = Pos(0.0, 0.0, p.z_front) * Rot(180, 0, 0) * stem_piece_datum
    # Shift XY cleanly near origin
    bb1 = stem_coupon.bounding_box()
    stem_coupon = Pos(-bb1.min.X, -bb1.min.Y, -bb1.min.Z) * stem_coupon

    # 2. Exact H1 Corner Cut of Wall Base: X in [-2.50..12.50] (15mm), Y in [-2.35..12.65] (15mm),
    #    Z in [z_wall (-6.40)..0.00] (6.40 mm tall)
    crop_bas_box = Pos(5.00, 5.15, 0.5 * (p.z_wall + 0.10)) * Box(15.20, 15.20, 0.10 - p.z_wall + 0.20)
    base_piece_datum = base & crop_bas_box
    bb2 = base_piece_datum.bounding_box()
    # Place 5.0 mm to the +X right of the Stem Coupon, flat on Z = 0!
    base_coupon = Pos((bb1.max.X - bb1.min.X) + 5.0 - bb2.min.X, 1.5 - bb2.min.Y, -bb2.min.Z) * base_piece_datum

    coupon_compound = Compound(children=[stem_coupon, base_coupon])

    stl_path = out_dir / "single_stem_test_coupon.stl"
    step_path = out_dir / "single_stem_test_coupon.step"
    export_stl(coupon_compound, str(stl_path), tolerance=0.015, angular_tolerance=0.04)
    export_step(coupon_compound, str(step_path))

    m = trimesh.load_mesh(stl_path)
    vol_cm3 = float(m.volume) / 1000.0
    info = {
        "stl_file": str(stl_path),
        "step_file": str(step_path),
        "is_watertight": bool(m.is_watertight),
        "body_count": int(m.body_count),
        "bounds_min_mm": [round(v, 3) for v in m.bounds[0].tolist()],
        "bounds_max_mm": [round(v, 3) for v in m.bounds[1].tolist()],
        "volume_cm3": round(vol_cm3, 2),
        "estimated_pla_plus_grams": round(vol_cm3 * 1.24, 2),
    }
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    build_test_coupon()
