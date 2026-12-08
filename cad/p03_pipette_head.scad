// P03  Pipette head — air-displacement single channel, 1 mL gastight syringe
// driven by NEMA17 with integrated non-captive T8x2 lead screw.
// Mounts on the Z carriage (MGN9H). Print PETG-CF, 0.2 mm, 6 walls, 50 %.
//   P03a  head_plate        (backbone; bolts to MGN9H carriage)
//   P03b  syringe_clamp     (barrel + finger-flange clamp)
//   P03c  plunger_coupler   (T8 anti-backlash nut -> plunger button)
//   P03d  cone_mount        (holds SLA tip cone P04; 1/16" tubing to syringe Luer)
include <params.scad>;

plate_W = 60; plate_H = 190; plate_T = 8;

module head_plate() {
    difference() {
        union() {
            rcube([plate_W, plate_T, plate_H], 2);                     // vertical backbone (X-Z)
            translate([0, 0, plate_H-8]) cube([plate_W, 50, 8]);       // motor shelf (top)
            translate([0, 0, 0]) cube([plate_W, 50, 8]);               // cone-mount shelf (bottom)
            for (x=[0, plate_W-5]) translate([x, 0, 8]) cube([5, 50, plate_H-16]); // side webs
        }
        // MGN9H carriage holes (on back face): 4x M3
        for (x=[-mgn9_hole/2, mgn9_hole/2], z=[-5, 5]) translate([plate_W/2+x, -1, plate_H/2+z]) rotate([-90,0,0]) m3_hole(plate_T+2);
        // NEMA17 face, motor sits on top shelf pointing down, lead screw passes through
        translate([plate_W/2, 29, plate_H-9]) nema17_face(12);
        // bottom shelf: cone-mount bore + 2x M3
        translate([plate_W/2, 29, -1]) cylinder(d=12.2, h=10);
        for (x=[-12, 12]) translate([plate_W/2+x, 29, -1]) m3_hole(10);
        // weight-saving / cable windows in backbone
        for (z=[40, 95]) translate([plate_W/2-14, -1, z]) cube([28, plate_T+2, 40]);
        // pressure-sensor (MPRLS breakout) mount holes on side web
        for (z=[30, 50]) translate([-1, 20, z]) rotate([0,90,0]) cylinder(d=2.8, h=8);
    }
}

module syringe_clamp() {          // bolts across the side webs, mid-height
    difference() {
        rcube([plate_W, 22, 14], 3);
        translate([plate_W/2, 11, -1]) cylinder(d=syr_barrel_d+0.3, h=16);
        translate([plate_W/2-syr_flange_w/2-0.3, 11-6, 14-syr_flange_t-0.3]) cube([syr_flange_w+0.6, 12, 5]);
        translate([plate_W/2-0.75, -1, -1]) cube([1.5, 12, 16]);   // flex slot
        for (x=[2.5, plate_W-2.5]) translate([x, 11, -1]) m3_hole(16);
        translate([-1, 4, 7]) rotate([0,90,0]) m3_hole(plate_W+2);  // pinch bolt
    }
}

module plunger_coupler() {
    difference() {
        cylinder(d=24, h=14);
        translate([0,0,-1]) cylinder(d=10.5, h=16);                  // T8 screw clearance
        for (a=[45:90:360]) rotate(a) translate([8,0,-1]) m3_hole(16); // anti-backlash nut flange
        translate([-6.5, -20, 2]) cube([13, 20, 3.2]);                // slot for plunger button  // MEASURE
        translate([-2.25, -20, -1]) cube([4.5, 20, 5]);              // slot for plunger rod
    }
}

module cone_mount() {
    difference() {
        union() { cylinder(d=12, h=16); translate([0,0,12]) cylinder(d=34, h=4); }
        translate([0,0,-1]) cylinder(d=4.2, h=20);                    // M4 thread for cone (tap) or 1/16" barb
        for (x=[-12, 12]) translate([x,0,10]) m3_hole(8);
    }
}

// layout for printing
head_plate();
translate([80, 0, 0]) syringe_clamp();
translate([80, 40, 0]) plunger_coupler();
translate([120, 40, 0]) cone_mount();
