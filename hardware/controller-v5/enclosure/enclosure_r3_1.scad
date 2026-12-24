// ============================================================================
// HAMADEH DOOYA CONTROLLER V5 — 3-PART SEAMLESS ENCLOSURE (REV 3.1)
// ============================================================================
// Rev 3.1 Fix (Zero Floating Geometry — 100% Support-Free):
//   - FIXED the 4x Front_Cap catch tabs on Middle_Frame's top rim:
//     * Anchored 0.40 mm directly onto the top of the 2.40 mm perimeter wall
//       (1.70 mm thick solid stem) AND backed underneath by a 45.0° integral
//       gusset rising cleanly from the inner wall (Z = 23.50 -> 24.80 mm).
//     * Every overhang angle on the entire tab is <= 45° (ZERO floating edges,
//       ZERO supports, >= 3.10 mm clear of wire clips, SMA boss, and C2 cap!).
//     * Updated Front_Cap underside clip pockets to match (leaves 1.85 mm solid
//       outer wall and 1.05 mm uninterrupted smooth front exterior skin).
//     * Shifted Front_Cap hidden bottom pry notch to X = 59.5 mm (clear of clip).
//     * Added a 45° lower bevel under the 0.60 mm internal SMA backing boss.
//
// Printer target: Bambu Lab A1 | Material: PLA+ | Layer: 0.20 mm | Supports: NONE
// ============================================================================

/* [View & Export Selection] */
view_mode = "print_plate"; // [print_plate, assembled, exploded, back_tray, middle_frame, front_cap]

// Show ghosted V5 PCB, XIAO, RF board & SMA in assembled/exploded views
show_pcb_mockup = true;

// Make Front Cap translucent in assembled view to inspect internal snap-fits
xray_front_cap = false;

/* [Tolerances & Fit Tuning (PLA+ on Bambu Lab A1)] */
fit_tol             = 0.20;   // General mating clearance (0.15 tighter, 0.25 looser)
pin_clear           = 0.25;   // PCB Ø3.20mm hole -> Ø2.95mm locating pin
sma_hole_d          = 6.60;   // CONSMA002-L-G spec Ø6.50mm + 0.10mm clearance
sma_flat_w          = 6.05;   // CONSMA002-L-G spec 6.00mm flat + 0.05mm clearance
sma_flat_side       = 1;      // +1 = flat on +X (per datasheet), -1 = -X, 0 = round
usbc_w              = 12.60;  // USB-C cable overmolded plug boot width
usbc_h              = 7.00;   // USB-C cable overmolded plug boot height (leaves 1.74mm rim below)
usbc_z_extra        = 0.00;   // Set to +6.0 if using 8.5mm female sockets instead of male pins
include_wire_guides = true;   // 3x 20-22 AWG wire clips on Middle_Frame inner Left wall

/* [Core Enclosure Dimensions (74 x 74 x 28 mm Factory Cuboid Match)] */
W           = 74.00;
H           = 74.00;
D           = 28.00;
R_out       = 8.00;
wall        = 2.40;

// Z-stackup (Z = 0 is wall-facing back, Z = 28.0 is smooth visible front)
z_back        = 1.60;   // Wall-facing back plate / keyhole retaining lip
z_kh_cav      = 4.90;   // Keyhole screw-head cavity top (3.30 mm deep)
z_kh_roof     = 5.55;   // Keyhole insulating roof top (0.25 mm air gap below PCB)
z_pcb_bot     = 5.80;   // V5 PCB bottom (B.Cu)
pcb_t         = 1.60;   // Standard 1.6 mm FR-4
z_pcb_top     = z_pcb_bot + pcb_t;            // 7.40 mm
z_back_split  = 7.50;   // Clean uniform horizontal seam: Back_Tray | ONE-PIECE Middle_Frame
z_sma_ctr     = z_pcb_top + 6.60;             // 14.00 mm EXACTLY = D / 2!
z_usbc_ctr    = z_pcb_top + 2.54 + 1.20 + 1.60 + usbc_z_extra; // 12.74 mm (male pins)
z_front_split = 24.80;  // Clean uniform horizontal seam: Middle_Frame | Front_Cap
cap_t         = D - z_front_split;            // 3.20 mm

// V5 PCB coordinates inside 74 x 74 mm enclosure
pcb_w       = 66.00;
pcb_h       = 66.00;
off_x       = (W - pcb_w) / 2.0;              // 4.00 mm
off_y       = 4.60;                           // +0.60 mm upward bias for SMA thread + USB-C clearance
sma_x       = off_x + 33.00;                  // 37.00 mm (dead center X)
sma_y_pin   = off_y + 61.80;                  // 66.40 mm
usbc_x      = off_x + 21.00;                  // 25.00 mm
standoffs   = [
    [off_x + 4.0,  off_y + 4.0],
    [off_x + 62.0, off_y + 4.0],
    [off_x + 4.0,  off_y + 62.0],
    [off_x + 62.0, off_y + 62.0]
];

// Wall-mount keyholes (55.0 mm = 5.5 cm center-to-center horizontally)
kh_pitch    = 55.00;
kh_xs       = [W/2 - kh_pitch/2, W/2 + kh_pitch/2]; // 9.50, 64.50 mm
kh_y_entry  = 44.00;   // Ø9.0 mm entry hole center (BOTTOM)
kh_slot_len = 7.00;    // Closed-end narrow throat runs UP to Y = 51.0 mm
kh_entry_d  = 9.00;
kh_slot_w   = 4.50;
kh_cav_d    = 9.80;

// 4x Symmetric Rear Snap Stations on Left & Right walls (verified >= 1.1 mm clear of ALL PCB parts)
rear_snap_ys = [22.0, 56.5];

$fn = 64;
eps = 0.02;

// ============================================================================
// UTILITY 2D / 3D PRIMITIVES
// ============================================================================
module rrect2d(w, h, r) {
    hull() {
        translate([r,     r])     circle(r = r);
        translate([w - r, r])     circle(r = r);
        translate([w - r, h - r]) circle(r = r);
        translate([r,     h - r]) circle(r = r);
    }
}

module stadium2d(w, h, r) {
    rr = min(r, min(w, h) / 2 - 0.01);
    hull() {
        translate([-w/2 + rr, -h/2 + rr]) circle(r = rr);
        translate([ w/2 - rr, -h/2 + rr]) circle(r = rr);
        translate([ w/2 - rr,  h/2 - rr]) circle(r = rr);
        translate([-w/2 + rr,  h/2 - rr]) circle(r = rr);
    }
}

// Rigid bevelled Rear Catch Post on Back_Tray (Left side profile in XZ, mirrored for Right)
module rear_catch_post(side, y_ctr, len_y = 7.5) {
    pts_L = [
        [1.80, z_back - eps],
        [2.40, z_back - eps],
        [2.40, 5.20],
        [3.55, 6.35],   // 45° self-supporting gusset -> solid 1.75 mm stem below Z=7.50!
        [3.55, 8.25],
        [4.30, 9.00],   // 0.75 mm hook peak (45° disengagement ramp below!)
        [3.55, 9.75],   // 45° engagement lead-in ramp above!
        [1.80, 9.75]
    ];
    pts = (side < 0) ? pts_L : [for (p = pts_L) [W - p[0], p[1]]];
    translate([0, y_ctr + len_y/2, 0])
        rotate([90, 0, 0])
            linear_extrude(height = len_y)
                polygon(points = pts);
}

// Open-backed XY-Plane Cantilever Leaf-Spring Arm on Middle_Frame (printed FLAT at Z = z_back_split!)
module rear_leaf_spring_middle(side, y_ctr, root_dir = 1) {
    y_root0 = (root_dir > 0) ?  8.2 : -10.8;
    y_root1 = (root_dir > 0) ? 10.8 :  -8.2;
    y_beam0 = (root_dir > 0) ? -4.2 : -10.8;
    y_beam1 = (root_dir > 0) ? 10.8 :   4.2;

    x_anc = (side < 0) ? 2.20 : W - 5.80;
    translate([x_anc, y_ctr + y_root0, z_back_split])
        cube([3.60, y_root1 - y_root0, 2.80]);

    x_bm = (side < 0) ? 4.45 : W - 5.80;
    translate([x_bm, y_ctr + y_beam0, z_back_split])
        cube([1.35, y_beam1 - y_beam0, 2.80]);

    x_lip = (side < 0) ? 3.70 : W - 4.50;
    translate([x_lip, y_ctr - 3.9, z_back_split])
        cube([0.80, 7.8, 0.85]);
}

// FIXED (Rev 3.1): Self-Supporting Front Cap Catch Tab with 45.0° Integral Backing Gusset!
// Local origin = inner wall face (Y = wall) at Z = z_front_split; +Y points INWARD toward box center.
//   - Anchored 0.40 mm directly onto the top of the 2.40 mm perimeter wall (y = -0.40 .. 0.00)
//   - 45.0° backing gusset rises smoothly from inner wall (y=0.00, z=-1.30) to stem (y=1.30, z=0.00)
//   - 1.70 mm thick vertical stem (y = -0.40 .. +1.30, z = 0.00 .. +0.65)
//   - 45.0° inward hook peak at (y = +2.10, z = +1.45) + lead-in ramp to z = +2.00
//   -> ZERO floating geometry, ZERO overhangs > 45°, ZERO supports!
module front_catch_tab(len_x = 8.0) {
    pts = [
        [-0.40, -1.70],  // Fused solidly inside the 2.40 mm perimeter wall
        [ 0.00, -1.30],  // Inner wall face (Z = 23.50 mm — 3.1 mm above wire clips & 5.1 mm above C2!)
        [ 1.30,  0.00],  // Exact 45.0° self-supporting gusset ramp up to rim Z = 24.80 mm!
        [ 1.30,  0.65],  // 1.70 mm thick stem inner face
        [ 2.10,  1.45],  // Exact 45.0° hook peak (0.65 mm positive snap behind Front_Cap lip!)
        [ 1.30,  2.00],  // Lead-in chamfer ramp
        [-0.40,  2.00]   // Flat top back onto wall
    ];
    translate([-len_x/2, 0, 0])
        rotate([90, 0, 90])
            linear_extrude(height = len_x)
                polygon(points = pts);
}

// Self-supporting 20–22 AWG wire retainer clip on Middle_Frame INNER LEFT WALL (TP_CP wire)
module tp_cp_wire_clip(y_center, clip_len = 6.0) {
    pts = [
        [wall - 0.20, 14.50],  // 45° self-supporting lower gusset (0 supports!)
        [wall + 3.00, 17.50],
        [wall + 3.00, 20.40],
        [wall + 2.00, 20.40],
        [wall + 2.00, 18.20],  // 2.0 mm wide x 2.2 mm deep channel for 20-22 AWG wire
        [wall - 0.20, 18.20]
    ];
    translate([0, y_center + clip_len/2, 0])
        rotate([90, 0, 0])
            linear_extrude(height = clip_len)
                polygon(points = pts);
}

// ============================================================================
// PART 1: BACK TRAY (Z = 0.00 .. 7.50 mm)
// Print orientation: Z = 0 flat on build plate (wall-facing back DOWN)
// ============================================================================
module part1_back_tray() {
    difference() {
        union() {
            // 1. Wall-facing solid floor (Z = 0 .. z_back)
            linear_extrude(height = z_back)
                rrect2d(W, H, R_out);

            // 2. Continuous Perimeter Skirt Wall (Z = 0 .. z_back_split) with crisp 0.40mm top reveal chamfer
            difference() {
                union() {
                    linear_extrude(height = z_back_split - 0.40)
                        rrect2d(W, H, R_out);
                    hull() {
                        translate([0, 0, z_back_split - 0.40])
                            linear_extrude(height = 0.01) rrect2d(W, H, R_out);
                        translate([0, 0, z_back_split - 0.01])
                            linear_extrude(height = 0.01) offset(delta = -0.40) rrect2d(W, H, R_out);
                    }
                }
                translate([wall, wall, z_back])
                    linear_extrude(height = z_back_split - z_back + 1.0)
                        rrect2d(W - 2*wall, H - 2*wall, R_out - wall);
            }

            // 3. Keyhole protective housings (Z = z_back .. z_kh_roof; 0.25 mm air gap below PCB!)
            for (kx = kh_xs) {
                translate([kx, kh_y_entry, z_back - eps])
                    linear_extrude(height = z_kh_roof - z_back + eps)
                        hull() {
                            circle(d = kh_cav_d + 2.2);
                            translate([0, kh_slot_len]) circle(d = kh_cav_d + 2.2);
                        }
            }

            // 4. 4x PCB Corner Locating Posts (58.0 x 58.0 mm pitch; seat into Middle_Frame sockets!)
            for (p = standoffs) {
                translate([p[0], p[1], z_back - eps]) {
                    cylinder(d = 5.80, h = z_pcb_bot - z_back + eps);
                    translate([0, 0, z_pcb_bot - z_back])
                        cylinder(d = 3.20 - pin_clear, h = pcb_t + 1.40);
                    translate([0, 0, z_pcb_bot - z_back + pcb_t + 1.40])
                        cylinder(d1 = 3.20 - pin_clear, d2 = 1.80, h = 0.60);
                }
            }

            // 5. 4x Chunky RIGID Bevelled Catch Posts (Left & Right, Y = 22.0 & 56.5)
            for (side = [-1, 1]) {
                for (yc = rear_snap_ys) {
                    rear_catch_post(side, yc, 7.5);
                }
            }
        }

        // --- SUBTRACTIONS ON PART 1 ---

        // A. 2x Stepped Undercut Keyholes (55.0 mm = 5.5 cm center-to-center, 0 supports!)
        for (kx = kh_xs) {
            translate([kx, kh_y_entry, -0.2])
                linear_extrude(height = 1.32) {
                    circle(d = kh_entry_d);
                    hull() {
                        circle(d = kh_slot_w);
                        translate([0, kh_slot_len]) circle(d = kh_slot_w);
                    }
                }
            hull() {
                translate([kx, kh_y_entry, 1.10])
                    linear_extrude(height = 0.02) {
                        circle(d = kh_entry_d);
                        hull() {
                            circle(d = kh_slot_w);
                            translate([0, kh_slot_len]) circle(d = kh_slot_w);
                        }
                    }
                translate([kx, kh_y_entry, z_back + 0.02])
                    linear_extrude(height = 0.02) {
                        circle(d = kh_entry_d + 0.80);
                        hull() {
                            circle(d = kh_slot_w + 1.00);
                            translate([0, kh_slot_len]) circle(d = kh_slot_w + 1.00);
                        }
                    }
            }
            translate([kx, kh_y_entry, z_back - eps])
                linear_extrude(height = z_kh_cav - z_back + eps)
                    hull() {
                        circle(d = kh_cav_d);
                        translate([0, kh_slot_len]) circle(d = kh_cav_d);
                    }
        }

        // B. HIDDEN UNCLIP PRY NOTCHES (2x on BOTTOM wall seam Z = z_back_split, facing floor/outlet!)
        for (px = [45.0, 58.0]) {
            translate([px - 3.5, -0.2, z_back_split - 1.50])
                cube([7.0, 1.60, 1.70]);
        }
    }
}

// ============================================================================
// PART 2: ONE-PIECE 4-WALL MIDDLE FRAME (Z = 7.50 .. 24.80 mm)
// Print orientation: Flat on Z = z_back_split -> ALL 4 exterior walls vertical!
// ZERO vertical side seams! ZERO supports! ZERO floating tabs!
// ============================================================================
module part2_middle_frame() {
    difference() {
        union() {
            // 1. ONE-PIECE Continuous 4-Wall Shell (Z = z_back_split .. z_front_split)
            translate([0, 0, z_back_split])
                linear_extrude(height = z_front_split - z_back_split)
                    difference() {
                        rrect2d(W, H, R_out);
                        translate([wall, wall])
                            rrect2d(W - 2*wall, H - 2*wall, R_out - wall);
                    }

            // 2. Internal 0.60 mm SMA Backing Boss with 45° self-supporting lower bevel!
            hull() {
                translate([sma_x, H - wall - 0.60, z_sma_ctr])
                    rotate([-90, 0, 0])
                        cylinder(d = 11.40, h = 0.70);
                translate([sma_x, H - wall - 0.02, z_sma_ctr - 0.60])
                    rotate([-90, 0, 0])
                        cylinder(d = 11.40, h = 0.12);
            }

            // 3. 4x Corner PCB Stop & Pin-Alignment Bosses (Z = z_back_split .. 10.60)
            for (p = standoffs) {
                sx = (p[0] < W/2) ? wall - 0.2 : W - wall + 0.2;
                sy = (p[1] < H/2) ? wall - 0.2 : H - wall + 0.2;
                translate([0, 0, z_back_split])
                    linear_extrude(height = 3.10)
                        hull() {
                            translate([p[0], p[1]]) circle(d = 5.60);
                            translate([sx, p[1]])   circle(r = 0.8);
                            translate([p[0], sy])   circle(r = 0.8);
                        }
            }

            // 4. 4x Open-Backed XY-Plane Leaf-Spring Snap Arms (printed FLAT on build plate!)
            for (side = [-1, 1]) {
                rear_leaf_spring_middle(side, rear_snap_ys[0], +1);
                rear_leaf_spring_middle(side, rear_snap_ys[1], -1);
            }

            // 5. 3x Self-Supporting 20–22 AWG Wire Retainer Clips on Inner Left Wall (TP_CP)
            if (include_wire_guides) {
                for (wy = [22.0, 40.0, 58.0]) {
                    tp_cp_wire_clip(wy, 6.0);
                }
            }

            // 6. FIXED: 4x Self-Supporting Gusseted Front Cap Catch Tabs (Top, Bottom, Left, Right)
            //    Origin placed exactly at inner wall face (`wall` / `W-wall` / `H-wall`) at `z_front_split`!
            translate([49.0, wall, z_front_split])
                front_catch_tab(8.0);
            translate([W/2, H - wall, z_front_split])
                rotate([0, 0, 180])
                    front_catch_tab(8.0);
            translate([wall, 42.0, z_front_split])
                rotate([0, 0, -90])
                    front_catch_tab(8.0);
            translate([W - wall, 42.0, z_front_split])
                rotate([0, 0, 90])
                    front_catch_tab(8.0);
        }

        // --- SUBTRACTIONS ON PART 2 ---

        // A. Exact 100% Solid Single-Wall SMA D-Hole (Outer 1.40 mm = exact tight D-hole @ Z=14.00)
        //    + Hidden 1.60 mm Internal Lead-In Funnel so V5 PCB tilts cleanly into one-piece frame!
        translate([sma_x, H - 1.50, z_sma_ctr])
            rotate([-90, 0, 0])
                linear_extrude(height = 2.00)
                    intersection() {
                        circle(d = sma_hole_d);
                        if (sma_flat_side != 0) {
                            x_shift = (sma_flat_side > 0)
                                ? (sma_flat_w - sma_hole_d) / 2.0
                                : -(sma_flat_w - sma_hole_d) / 2.0;
                            translate([x_shift, 0])
                                square([sma_flat_w, sma_hole_d + 2.0], center = true);
                        }
                    }
        hull() {
            translate([sma_x, H - 1.45, z_sma_ctr])
                rotate([-90, 0, 0]) cylinder(d = sma_hole_d, h = 0.05);
            translate([sma_x, H - wall - 0.70, z_sma_ctr - 0.55])
                rotate([-90, 0, 0]) cylinder(d = sma_hole_d + 1.40, h = 0.05);
        }

        // B. Exact 100% Solid Single-Wall USB-C Rounded Stadium Cutout (X = 25.0, Z = 12.74)
        translate([usbc_x, -0.5, z_usbc_ctr])
            rotate([-90, 0, 0])
                linear_extrude(height = wall + 1.5)
                    stadium2d(usbc_w, usbc_h, 3.00);
        translate([usbc_x, -0.01, z_usbc_ctr])
            rotate([-90, 0, 0])
                linear_extrude(height = 0.65, scale = [usbc_w/(usbc_w+1.2), usbc_h/(usbc_h+1.2)])
                    stadium2d(usbc_w + 1.2, usbc_h + 1.2, 3.40);

        // C. 4x Corner Alignment Pin Sockets (receive Ø2.95 mm Back_Tray pins cleanly!)
        for (p = standoffs) {
            translate([p[0], p[1], z_back_split - eps])
                cylinder(d = 3.40, h = 2.60);
        }

        // D. 4x Inner Wall Recesses (0.80 mm deep, leaving 1.60 mm solid outer wall, 45° ceiling)
        for (side = [-1, 1]) {
            for (yc = rear_snap_ys) {
                pts_L = [
                    [1.60, z_back_split - eps],
                    [2.50, z_back_split - eps],
                    [2.50, 10.90],
                    [1.60, 10.00]
                ];
                pts = (side < 0) ? pts_L : [for (p = pts_L) [W - p[0], p[1]]];
                translate([0, yc + 4.2, 0])
                    rotate([90, 0, 0])
                        linear_extrude(height = 8.4)
                            polygon(points = pts);
            }
        }
    }
}

// ============================================================================
// PART 3: FRONT CAP (Z = 24.80 .. 28.00 mm)
// Print orientation: Interior face (Z = 24.80) FLAT on build plate ->
//   Smooth EXTERIOR FACE UP! Zero bed texture! Enable Top Ironing in Bambu Studio!
// ============================================================================
module xy_leaf_clip_cutout(slot_len = 13.5, clip_t = 1.35, depth_z = 2.15) {
    // Matched to Rev 3.1 anchored catch tab (outer face y=-0.40, stem y=+1.30, peak y=+2.10, top z=+2.00):
    //   - Pocket outer wall at y = -0.55 (0.15 mm clearance to tab outer face; leaves 1.85 mm Front_Cap rim!)
    //   - Lower entry throat (z = 0..0.85): y = -0.55 .. +1.45 -> engages 0.65 mm behind y=+2.10 hook!
    //   - Upper capture chamber (z = 0.80..2.15): widens to y = +2.35 (ZERO overhang!)
    //   - Leaves 1.05 mm uninterrupted solid smooth exterior front skin on top!
    translate([-4.5, -0.55, -eps])
        cube([9.0, 2.00, 0.85 + eps]);
    translate([-4.5, -0.55, 0.80])
        cube([9.0, 2.90, depth_z - 0.80 + eps]);
    translate([-slot_len/2, 2.35 + clip_t, -eps])
        cube([slot_len, 1.50, depth_z + eps]);
    translate([4.5, 1.25, -eps])
        cube([1.6, 2.35 + clip_t - 1.25 + 1.50, depth_z + eps]);
}

module part3_front_cap() {
    difference() {
        union() {
            // Crisp 0.40 mm bottom shadow-groove bevel (matches Back_Tray reveal seam!)
            hull() {
                translate([0, 0, z_front_split])
                    linear_extrude(height = 0.01)
                        offset(delta = -0.40) rrect2d(W, H, R_out);
                translate([0, 0, z_front_split + 0.40])
                    linear_extrude(height = 0.01)
                        rrect2d(W, H, R_out);
            }
            translate([0, 0, z_front_split + 0.40])
                linear_extrude(height = cap_t - 1.40)
                    rrect2d(W, H, R_out);
            // Smooth 1.00 mm 45-deg front exterior chamfer
            hull() {
                translate([0, 0, D - 1.00])
                    linear_extrude(height = 0.01)
                        rrect2d(W, H, R_out);
                translate([0, 0, D - 0.01])
                    linear_extrude(height = 0.01)
                        offset(delta = -1.00) rrect2d(W, H, R_out);
            }
        }

        // 4x XY-plane leaf-spring snap pockets carved into underside
        translate([49.0, wall, z_front_split])
            xy_leaf_clip_cutout();
        translate([W/2, H - wall, z_front_split])
            rotate([0, 0, 180])
                xy_leaf_clip_cutout();
        translate([wall, 42.0, z_front_split])
            rotate([0, 0, -90])
                xy_leaf_clip_cutout();
        translate([W - wall, 42.0, z_front_split])
            rotate([0, 0, 90])
                xy_leaf_clip_cutout();

        // Hidden bottom pry notch shifted to X = 59.5 mm (100% clear of X=49.0 clip pocket & USB-C!)
        translate([59.5 - 3.5, -0.2, z_front_split - eps])
            cube([7.0, 1.50, 1.30]);
    }
}

// ============================================================================
// OPTIONAL: GHOSTED V5 PCB + COMPONENTS MOCKUP
// ============================================================================
module v5_pcb_mockup() {
    color("#16a34a", 0.90)
        translate([off_x, off_y, z_pcb_bot])
            difference() {
                linear_extrude(height = pcb_t) rrect2d(pcb_w, pcb_h, 3.0);
                for (p = standoffs)
                    translate([p[0] - off_x, p[1] - off_y, -0.5])
                        cylinder(d = 3.20, h = pcb_t + 1.0);
            }
    color("#1e293b", 0.95)
        translate([off_x + 21.0 - 8.9, off_y, z_pcb_top + 2.54])
            cube([17.8, 21.0, 1.20]);
    color("#94a3b8", 0.95)
        translate([usbc_x - 4.5, off_y - 1.5, z_pcb_top + 2.54 + 1.20])
            cube([9.0, 7.2, 3.20]);
    color("#15803d", 0.90)
        translate([off_x + 5.0, off_y + 27.5, z_pcb_top + 2.0])
            cube([39.0, 19.0, 2.2]);
    color("#334155", 0.95)
        translate([off_x + 53.0, off_y + 39.0, z_pcb_top])
            cylinder(d = 5.0, h = 11.0);
    color("#eab308", 0.95) {
        translate([sma_x - 3.5, sma_y_pin - 3.5, z_pcb_top + 1.2])
            cube([7.0, 7.0, 8.8]);
        translate([sma_x, sma_y_pin + 3.5, z_sma_ctr])
            rotate([-90, 0, 0])
                cylinder(d = 6.35, h = 12.5);
        translate([sma_x, H + 0.05, z_sma_ctr])
            rotate([-90, 0, 0])
                cylinder(d = 10.2, h = 0.50);
        translate([sma_x, H + 0.55, z_sma_ctr])
            rotate([-90, 0, 0])
                cylinder(d = 9.2, h = 1.60, $fn = 6);
    }
}

// ============================================================================
// MAIN RENDER DISPATCH
// ============================================================================
if (view_mode == "print_plate") {
    color("#38bdf8") part1_back_tray();
    color("#a78bfa") translate([W + 10, 0, -z_back_split])      part2_middle_frame();
    color("#f8fafc") translate([2*(W + 10), 0, -z_front_split]) part3_front_cap();
}
else if (view_mode == "back_tray") {
    part1_back_tray();
}
else if (view_mode == "middle_frame") {
    translate([0, 0, -z_back_split]) part2_middle_frame();
}
else if (view_mode == "front_cap") {
    translate([0, 0, -z_front_split]) part3_front_cap();
}
else if (view_mode == "assembled") {
    color("#38bdf8") part1_back_tray();
    color("#a78bfa") part2_middle_frame();
    if (xray_front_cap)
        color("#f8fafc", 0.35) part3_front_cap();
    else
        color("#f8fafc") part3_front_cap();
    if (show_pcb_mockup) v5_pcb_mockup();
}
else if (view_mode == "exploded") {
    color("#38bdf8") part1_back_tray();
    if (show_pcb_mockup) translate([0, 0, 16]) v5_pcb_mockup();
    color("#a78bfa") translate([0, 0, 30]) part2_middle_frame();
    color("#f8fafc") translate([0, 0, 56]) part3_front_cap();
}
