// P06  Waste module — SBS footprint, print PETG (chemically OK with ethanol,
// guanidinium buffers; do NOT bleach guanidinium waste — see doc §Safety).
// Left: tip chute -> under-deck tip bin.  Right: liquid trough -> 1 L bottle.
// Rear: tip-stripper fork (gantry pulls cone up through the slot).
include <params.scad>;
H = 70;
module waste_module() {
    difference() {
        rcube([sbs_L, sbs_W, H], 4);
        // tip chute (funnel, through floor)
        translate([32, sbs_W/2, -1]) cylinder(d1=34, d2=52, h=H+2);
        // liquid trough with sloped floor to drain port
        translate([70, 8, 12]) rcube([50, sbs_W-16, H], 4);
        translate([95, sbs_W/2, -1]) cylinder(d=8, h=20);           // 1/4" barb drain
    }
    // stripper fork plate, cantilevered above chute
    translate([10, sbs_W/2-2, H]) difference() {
        cube([44, 26, 4]);
        translate([22-strip_slot_w/2, 6, -1]) cube([strip_slot_w, 30, 6]);
        translate([22, 6, -1]) cylinder(d=strip_slot_w, h=6);
    }
}
waste_module();
