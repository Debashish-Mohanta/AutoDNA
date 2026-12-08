// AutoDNA-Nano — full assembly (visual / interference check, not for printing)
// Frame origin = front-left-bottom corner. X = width, Y = depth (front->back), Z = up.
include <params.scad>;
use <m01_heater_block.scad>;
use <p02_magnet_carrier.scad>;
use <p01_thermomag_housing.scad>;
use <m02_cold_block.scad>;
use <p05_cold_housing.scad>;
use <p06_waste_module.scad>;
use <p07_minion_cradle.scad>;
use <p03_pipette_head.scad>;
use <p04_tip_cone.scad>;
use <p09_x_carriage.scad>;

head_x = 300; head_y = 205; tip_z = deck_z + 110;   // pose for the render
show_panels = false;

function slot(c, r) = [ext + slot_x0 + c*slot_pitch_x, ext + slot_y0 + r*slot_pitch_y, deck_z];

module extr(l, axis="x") {
    color("silver") if (axis=="x") cube([l, ext, ext]); else if (axis=="y") cube([ext, l, ext]); else cube([ext, ext, l]);
}
module frame() {
    for (x=[0, frame_W-ext], y=[0, frame_D-ext]) translate([x, y, 0]) extr(frame_H, "z");
    for (z=[0, deck_z-deck_t-ext, frame_H-ext]) {
        for (y=[0, frame_D-ext]) translate([ext, y, z]) extr(frame_W-2*ext, "x");
        for (x=[0, frame_W-ext]) translate([x, ext, z]) extr(frame_D-2*ext, "y");
    }
}
module deck() {
    color("LightSteelBlue") difference() {
        translate([ext, ext, deck_z-deck_t]) cube([deck_W, deck_D, deck_t]);
        translate(slot(1,0) + [sbs_L/2-22, sbs_W/2-22, -10]) cube([44, 44, 20]);   // NEMA17 cut-out under thermo-mag
        translate(slot(1,0) + [sbs_L/2-21, sbs_W/2-21, -10]) cube([42, 42, 20]);
        translate(slot(0,0) + [32-27, sbs_W/2-27, -10]) cube([54, 54, 20]);         // tip chute through deck
        translate(slot(2,0) + [sbs_L/2-22, sbs_W/2-22, -10]) cube([44, 44, 20]);   // cold-block airflow
    }
    // splash wall between wet deck and dry MinION zone
    color("LightSkyBlue", 0.5) translate([ext + 432, ext, deck_z]) cube([3, deck_D, 120]);
}
module tiprack(wide=false) {
    color(wide ? "Gold" : "LightYellow") cube([sbs_L, sbs_W, 60]);
    color(wide ? "Khaki" : "WhiteSmoke") for (i=[0:11], j=[0:7]) translate([14.38+i*9, 11.24+j*9, 60]) cylinder(d=7, h=28, $fn=12);
}
module reservoir12() {
    color("LightCyan", 0.9) difference() {
        cube([sbs_L, sbs_W, 44]);
        for (i=[0:11]) translate([14.38+i*9-4, 8, 3]) cube([8, sbs_W-16, 42]);
    }
    // reagent colours: lysis, ProtK, beads, wash1, wash2, EtOH, EB
    cols = ["Tomato","Orange","SaddleBrown","MediumSeaGreen","SeaGreen","SkyBlue","Plum"];
    for (i=[0:6]) color(cols[i]) translate([14.38+i*9-4, 8, 3]) cube([8, sbs_W-16, 20]);
}
module tubes(n=4, x0, pitch=20, od=10.9, h=40, col="White") {
    for (i=[0:n-1]) color(col, 0.85) translate([x0 + i*pitch, 0, 0]) { cylinder(d=od, h=h); translate([0,0,h]) cylinder(d=od+1.5, h=2); }
}
module gantry() {
    yb = head_y;                                     // X beam Y position
    // Y rails (MGN12) on top side rails
    for (x=[0, frame_W-ext]) color("DimGray") translate([x+4, ext, frame_H]) cube([12, frame_D-2*ext, 8]);
    // X beam (2040) riding on two Y carriages
    color("Silver") translate([ext, yb, frame_H+8]) cube([frame_W-2*ext, ext, 2*ext]);
    color("DimGray") translate([ext, yb-8, frame_H+8+14]) cube([frame_W-2*ext, 8, 12]);   // MGN12 X rail on front face
    // Y motors (2x NEMA17, dual-Y) at the back corners
    color("Black") for (x=[0, frame_W-ext-22]) translate([x, frame_D-ext-42, frame_H+8]) cube([42, 42, 40]);
    // X motor
    color("Black") translate([frame_W-ext-42, yb+ext, frame_H+8]) cube([42, 42, 40]);
    // X carriage (on MGN12, front face of beam) + Z backbone hanging down
    color("DarkOrange") translate([head_x-35, yb-24, frame_H-40]) cube([70, 8, 90]);        // P09 X-carriage
    color("DarkOrange") translate([head_x-35, yb-32, tip_z+80]) cube([70, 8, frame_H+50-(tip_z+80)]); // Z backbone plate
    color("DimGray") translate([head_x-4.5, yb-38, tip_z+90]) cube([9, 6, frame_H+40-(tip_z+90)]);   // MGN9 Z rail
    color("Black") translate([head_x+14, yb-74, frame_H+10]) cube([42, 42, 40]);                    // Z NEMA17 (T8 down)
    color("Silver") translate([head_x+35, yb-53, tip_z+150]) cylinder(d=8, h=frame_H+10-(tip_z+150)); // Z lead screw
    // pipette head (P03a) riding on the Z rail
    translate([head_x+30, yb-38, tip_z+104]) rotate([0,0,180]) color("Coral") head_plate();
    color("SlateGray") translate([head_x, yb-67, tip_z+150]) cylinder(d=10.3, h=95);                // 1 mL syringe
    color("Black") translate([head_x-21, yb-88, tip_z+104+190]) cube([42,42,48]);                   // plunger NEMA17
    translate([head_x, yb-67, tip_z+88]) { color("CadetBlue") cylinder(d=8, h=16);
        color("WhiteSmoke", 0.9) mirror([0,0,1]) cylinder(d1=9.6, d2=1.2, h=88, $fn=24); }          // 1000 uL tip
}
module electronics() {
    color("DarkGreen")   translate([60, 60, 8])  cube([160, 100, 20]);   // BTT Octopus Pro
    color("ForestGreen") translate([240, 60, 8]) cube([85, 56, 18]);     // Raspberry Pi 5
    color("Gray")        translate([60, 190, 8]) cube([159, 97, 30]);    // Meanwell LRS-150-24
    color("Gray")        translate([240, 190, 8]) cube([129, 97, 30]);   // Meanwell LRS-100-12
    color("Navy")        translate([400, 60, 8])  cube([90, 140, 60]);   // waste bottle (1 L) + tip bin
    color("Red")         translate([frame_W-ext-30, -12, deck_z+30]) cylinder(d=30, h=14); // E-stop (front panel)
}

frame(); deck(); electronics(); gantry();
// ---- deck ----
translate(slot(0,0)) color("Teal") waste_module();
translate(slot(1,0)) { color("SteelBlue") thermomag_housing();
    translate([(sbs_L-blk_L)/2, (sbs_W-blk_W)/2, 95-blk_H+2]) { color("Gainsboro") heater_block();
        translate([0, 10, blk_H-30]) tubes(4, 18, 20, 10.9, 40, "MistyRose"); }
    translate([sbs_L/2, sbs_W/2, 6+2]) color("Orange") magnet_carrier(); }
translate(slot(2,0)) { color("CornflowerBlue") cold_housing();
    translate([(sbs_L-cold_L)/2, (sbs_W-cold_W)/2, 10+20+3.9]) { color("LightBlue") cold_block();
        translate([0, cold_W/2, cold_H-22]) tubes(4, 18, 20, 10.8, 38, "Lavender"); } }
translate(slot(0,1)) tiprack(true);
translate(slot(1,1)) reservoir12();
translate(slot(2,1)) tiprack(false);
translate([ext + 445, ext + 60, deck_z]) { color("MediumPurple") minion_cradle();
    color("#3a3a3a") translate([3.6, 3.6, 3]) cube([mk1d_W, mk1d_D, mk1d_H]); }
if (show_panels) color("LightBlue", 0.15) translate([-2,-2,0]) cube([frame_W+4, frame_D+4, frame_H+60]);
