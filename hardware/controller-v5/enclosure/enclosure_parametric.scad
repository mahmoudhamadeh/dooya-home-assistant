// ============================================================================
// Parametric OpenSCAD Source (V2 — Screw-Fastened Revision, No Snap-Fits)
// Target: Hamadeh Dooya Controller V5 — Rounded Cuboid PLA+ Enclosure
// Fasteners: 4x M2.2 / M2.3 x 10 mm (#2 x 3/8") Sunk Pan-Head Self-Tapping Screws
// ============================================================================

/* [Configuration] */
// "cover_print" | "base_print" | "assembly" | "section_yz" | "section_xz_screw"
render_mode = "assembly";

// XIAO ESP32-C6 mounting: "A" = direct male pins (+5.34mm), "B" = female socket (+11.30mm)
u1_option = "A";

$fn = 72;

/* [Master Dimensions (Assembled PCB Datum)] */
pcb_w = 66.00;
pcb_h = 66.00;
pcb_t = 1.60;

z_wall       = -6.40;
z_cover_rim  = -6.00;
z_base_floor = -4.20;
z_ceiling    = 15.60;
z_front      = 18.20;

x_ext_min = -4.50;
x_ext_max = 70.50; // 75.00 mm wide
y_ext_min = -4.30;
y_ext_max = 69.00; // 73.30 mm tall

x_int_min = -1.50;
x_int_max = 67.50;
y_int_min = -1.90;
y_int_max = 66.50;

r_ext_xy = 6.50;
r_int_xy = 3.50;
r_front  = 3.20;

sma_x = 33.00;
sma_z = 8.20;
sma_dhole_d = 6.65;
sma_dflat_w = 6.15;

usbc_x = 21.00;
usbc_z = pcb_t + ((u1_option == "A") ? 5.34 : 11.30);
usbc_w = 13.00;
usbc_h = 7.80;
usbc_chamfer = 0.90;

/* [PLA+ Screw Stem & Counterbore Parameters (M2.2/M2.3 x 10mm)] */
stem_tip_od     = 5.80;  // <= Ø6.00 mm F.Cu keepout
stem_base_od    = 10.00; // Thick flared base at ceiling to prevent PLA+ cracking
pilot_bore_d    = 2.12;  // Prints ~1.96 mm ID in PLA+
pilot_leadin_d  = 2.46;  // 0.75 mm anti-split entry funnel
pilot_depth     = 8.20;  // Blind hole depth (Z = +1.62..+9.82)

cbore_d         = 5.40;  // Clears pan head & Phillips screwdriver bit
cbore_depth     = 3.80;  // Sinks head 2.10 mm below rear VHB wall surface
base_clear_d    = 2.65;  // Through-clearance hole in Wall Base

module rrect2d(x0, x1, y0, y1, r) {
    hull() {
        for (x = [x0 + r, x1 - r])
            for (y = [y0 + r, y1 - r])
                translate([x, y]) circle(r = r);
    }
}

module rounded_top_cuboid(x0, x1, y0, y1, z0, z1, r_xy, r_top, c_bot) {
    hull() {
        translate([0, 0, z0])
            linear_extrude(height = 0.01)
                rrect2d(x0 + c_bot, x1 - c_bot, y0 + c_bot, y1 - c_bot, r_xy - c_bot);
        translate([0, 0, z0 + c_bot])
            linear_extrude(height = (z1 - r_top) - (z0 + c_bot))
                rrect2d(x0, x1, y0, y1, r_xy);
        for (x = [x0 + r_xy, x1 - r_xy])
            for (y = [y0 + r_xy, y1 - r_xy])
                translate([x, y, z1 - r_top])
                    rotate_extrude()
                        translate([r_xy - r_top, 0, 0])
                            circle(r = r_top);
    }
}

module stadium2d(w, h) {
    r = h / 2;
    hull() {
        translate([-(w/2 - r), 0]) circle(r = r);
        translate([+(w/2 - r), 0]) circle(r = r);
    }
}

module front_cover_datum() {
    z_stem_tip = pcb_t + 0.02;
    z_stem_top = z_ceiling + 0.20;

    difference() {
        union() {
            difference() {
                // 1. Exterior seamless rounded cuboid shell
                rounded_top_cuboid(x_ext_min, x_ext_max, y_ext_min, y_ext_max,
                                   z_cover_rim, z_front, r_ext_xy, r_front, 0.40);

                // 2. Main interior cavity with 1.4mm x 45° ceiling corbel
                hull() {
                    translate([0, 0, z_cover_rim - 0.1])
                        linear_extrude(height = (z_ceiling - 1.40) - (z_cover_rim - 0.1))
                            rrect2d(x_int_min, x_int_max, y_int_min, y_int_max, r_int_xy);
                    translate([0, 0, z_ceiling - 0.01])
                        linear_extrude(height = 0.01)
                            rrect2d(x_int_min + 1.40, x_int_max - 1.40,
                                    y_int_min + 1.40, y_int_max - 1.40, r_int_xy - 1.0);
                }

                // 3. Rear base registration rabbet
                hull() {
                    translate([0, 0, z_cover_rim - 0.1])
                        linear_extrude(height = (-3.80) - (z_cover_rim - 0.1))
                            rrect2d(-2.65, 68.65, -2.50, 67.10, 4.30);
                    translate([0, 0, -3.05])
                        linear_extrude(height = 0.01)
                            rrect2d(-1.90, 67.90, -1.75, 66.35, 3.55);
                }

                // 4. Optional counterpoise wire groove on -X inner wall (Y = 12..54)
                translate([0, 54.0, 0])
                    rotate([90, 0, 0])
                        linear_extrude(height = 42.0)
                            polygon([[-1.45, 3.80], [-2.05, 4.40], [-2.05, 6.00], [-1.45, 6.60]]);
            }

            // 5. Self-centering PCB X-guide ribs (Y = 24..42)
            translate([0, 42.0, 0])
                rotate([90, 0, 0])
                    linear_extrude(height = 18.0)
                        polygon([[-1.55, -1.15], [-0.20, 0.20], [-0.20, 1.55], [-1.55, 2.90]]);
            translate([66.00, 42.0, 0])
                mirror([1, 0, 0])
                    rotate([90, 0, 0])
                        linear_extrude(height = 18.0)
                            polygon([[-1.55, -1.15], [-0.20, 0.20], [-0.20, 1.55], [-1.55, 2.90]]);

            // 6. Four Flared Thick-Base Screw Stems + Dual Corner Buttress Webs (H1-H4)
            for (pt = [[4.0, 4.0], [62.0, 4.0], [4.0, 62.0], [62.0, 62.0]]) {
                hx = pt[0];
                hy = pt[1];
                xw = (hx < 33.0) ? (x_int_min - 0.30) : (x_int_max + 0.30);
                yw = (hy < 33.0) ? (y_int_min - 0.30) : (y_int_max + 0.30);

                translate([hx, hy, z_stem_tip])
                    cylinder(d = stem_tip_od, h = 3.20 - z_stem_tip);
                translate([hx, hy, 3.20])
                    cylinder(d1 = stem_tip_od, d2 = stem_base_od, h = z_stem_top - 3.20);

                // X-wall buttress web
                translate([0, hy + 1.60, 0])
                    rotate([90, 0, 0])
                        linear_extrude(height = 3.20)
                            polygon([[hx, 3.60], [xw, 3.60 + abs(hx - xw)],
                                     [xw, z_stem_top], [hx, z_stem_top]]);
                // Y-wall buttress web
                translate([hx - 1.60, 0, 0])
                    rotate([90, 0, 90])
                        linear_extrude(height = 3.20)
                            polygon([[hy, 3.60], [yw, 3.60 + abs(hy - yw)],
                                     [yw, z_stem_top], [hy, z_stem_top]]);
            }

            // 7. Internal SMA flat backing boss (Y = 65.35..66.60)
            translate([27.50, 0, 0])
                rotate([90, 0, 90])
                    linear_extrude(height = 11.00)
                        polygon([[66.60, 1.95], [65.35, 3.20], [65.35, 13.00], [66.60, 13.00]]);
        }

        // 6c. Subtract Pre-Drilled Anti-Split PLA+ Pilot Holes in the 4 Stems
        for (pt = [[4.0, 4.0], [62.0, 4.0], [4.0, 62.0], [62.0, 62.0]]) {
            leadin_h = 0.75;
            cyl_h = pilot_depth - leadin_h - (pilot_bore_d / 2);
            translate([pt[0], pt[1], z_stem_tip - 0.05])
                cylinder(d1 = pilot_leadin_d, d2 = pilot_bore_d, h = leadin_h + 0.05);
            translate([pt[0], pt[1], z_stem_tip + leadin_h])
                cylinder(d = pilot_bore_d, h = cyl_h);
            translate([pt[0], pt[1], z_stem_tip + leadin_h + cyl_h])
                cylinder(d1 = pilot_bore_d, d2 = 0.04, h = pilot_bore_d / 2);
        }

        // 8. SMA D-hole (+X flat, 7.25mm vertical tilt-relief oval hidden under Ø10.2mm washer)
        intersection() {
            translate([sma_x, 65.10, sma_z])
                rotate([-90, 0, 0])
                    linear_extrude(height = 4.20)
                        rotate([0, 0, 90]) stadium2d(7.25, sma_dhole_d);
            translate([sma_x - 5.0, 65.00, sma_z - 5.0])
                cube([5.0 + (sma_dflat_w - sma_dhole_d/2), 4.50, 10.0]);
        }
        translate([sma_x, 65.20, sma_z - 0.55])
            rotate([-90, 0, 0])
                linear_extrude(height = 1.45)
                    rotate([0, 0, 90]) stadium2d(8.60, 6.85);

        // 9. USB-C stadium cutout + internal tilt-in pullback pocket + 45° outer boot chamfer
        translate([usbc_x, y_ext_min - 0.2, usbc_z])
            rotate([-90, 0, 0])
                linear_extrude(height = (y_int_min - y_ext_min) + 0.6)
                    stadium2d(usbc_w, usbc_h);
        translate([usbc_x - 5.40, 0, 0])
            rotate([90, 0, 90])
                linear_extrude(height = 10.80)
                    polygon([[-1.80, z_cover_rim - 0.1], [-3.25, z_cover_rim - 0.1],
                             [-3.25, usbc_z - 2.0], [-1.80, usbc_z - 0.55]]);
        hull() {
            translate([usbc_x, y_ext_min - 0.01, usbc_z])
                rotate([-90, 0, 0])
                    linear_extrude(height = 0.01)
                        stadium2d(usbc_w + 2*usbc_chamfer, usbc_h + 2*usbc_chamfer);
            translate([usbc_x, y_ext_min + usbc_chamfer, usbc_z])
                rotate([-90, 0, 0])
                    linear_extrude(height = 0.01)
                        stadium2d(usbc_w, usbc_h);
        }
    }
}

module wall_base_datum() {
    z_seat = z_wall + cbore_depth; // -2.60 mm

    difference() {
        union() {
            // 1. Solid continuous base floor plate + registration rim
            hull() {
                translate([0, 0, z_wall])
                    linear_extrude(height = 0.01)
                        rrect2d(-2.50 + 0.35, 68.50 - 0.35, -2.35 + 0.35, 66.95 - 0.35, 3.80);
                translate([0, 0, z_wall + 0.35])
                    linear_extrude(height = (z_base_floor - z_wall) - 0.35)
                        rrect2d(-2.50, 68.50, -2.35, 66.95, 4.15);
            }
            // 1b. Registration rim, 1.8 mm wide, nesting inside the cover's rabbet
            difference() {
                hull() {
                    translate([0, 0, z_base_floor - 0.01])
                        linear_extrude(height = 0.46) rrect2d(-2.50, 68.50, -2.35, 66.95, 4.15);
                    translate([0, 0, z_base_floor + 0.84])
                        linear_extrude(height = 0.01) rrect2d(-2.10, 68.10, -1.95, 66.55, 3.75);
                }
                translate([0, 0, z_base_floor])
                    linear_extrude(height = 1) rrect2d(-0.70, 66.70, -0.55, 65.15, 2.50);
                hull() {
                    translate([0, 0, z_base_floor + 0.45])
                        linear_extrude(height = 0.01) rrect2d(-0.70, 66.70, -0.55, 65.15, 2.50);
                    translate([0, 0, z_base_floor + 0.85])
                        linear_extrude(height = 0.01) rrect2d(-1.10, 67.10, -0.95, 65.55, 2.90);
                }
            }
            // 1c. Arrow on the inner floor, pointing to the SMA end
            translate([0, 0, z_base_floor - 0.01])
                linear_extrude(height = 0.46)
                    polygon([[33, 56], [29, 50], [31.3, 50], [31.3, 44], [34.7, 44], [34.7, 50], [37, 50]]);
            // 2. Four reinforced corner standoff columns (Ø8.80 base -> Ø5.80 top at B.Cu = 0.00)
            for (pt = [[4.0, 4.0], [62.0, 4.0], [4.0, 62.0], [62.0, 62.0]]) {
                translate([pt[0], pt[1], z_base_floor]) cylinder(d = 8.80, h = 1.80);
                translate([pt[0], pt[1], -2.40]) cylinder(d1 = 8.80, d2 = stem_tip_od, h = 1.60);
                translate([pt[0], pt[1], -0.80]) cylinder(d = stem_tip_od, h = 0.80);
            }
        }
        // 3. Sunk-Screw Counterbores + 2-Layer Support-Free Sequential Bridge + Ø2.65mm Clearance Holes
        for (pt = [[4.0, 4.0], [62.0, 4.0], [4.0, 62.0], [62.0, 62.0]]) {
            translate([pt[0], pt[1], z_wall - 0.05])
                cylinder(d1 = cbore_d + 0.90, d2 = cbore_d, h = 0.50);
            translate([pt[0], pt[1], z_wall])
                cylinder(d = cbore_d, h = cbore_depth);
            translate([pt[0] - cbore_d/2, pt[1] - base_clear_d/2, z_seat])
                cube([cbore_d, base_clear_d, 0.22]);
            translate([pt[0] - base_clear_d/2, pt[1] - base_clear_d/2, z_seat + 0.20])
                cube([base_clear_d, base_clear_d, 0.22]);
            translate([pt[0], pt[1], z_seat])
                cylinder(d = base_clear_d, h = 0.10 - z_seat);
        }
    }
}

if (render_mode == "cover_print") {
    translate([0, 0, -z_cover_rim]) front_cover_datum();
} else if (render_mode == "base_print") {
    translate([0, 0, -z_wall]) wall_base_datum();
} else if (render_mode == "section_yz") {
    difference() {
        union() {
            color("SlateGray", 0.85) front_cover_datum();
            color("DarkSeaGreen", 0.95) wall_base_datum();
        }
        translate([33.0, -20, -20]) cube([60, 120, 60]);
    }
} else if (render_mode == "section_xz_screw") {
    difference() {
        union() {
            color("SlateGray", 0.85) front_cover_datum();
            color("DarkSeaGreen", 0.95) wall_base_datum();
        }
        translate([-20, -20, -20]) cube([120, 24.0, 60]);
    }
} else {
    color("SlateGray", 0.85) front_cover_datum();
    color("DarkSeaGreen", 0.95) wall_base_datum();
}
