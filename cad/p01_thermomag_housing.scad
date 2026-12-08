// P01  Thermo-magnetic module housing — SBS footprint, print ASA (or PETG-CF)
// 0.2 mm, 5 walls, 30 % gyroid. Carries M01 block on 4 PEEK/printed
// standoffs (2.5 mm air gap = insulation), magnet carrier P02 below it,
// NEMA17 lead-screw motor bolted under the floor (through a deck cut-out).
include <params.scad>;
use <m01_heater_block.scad>;
use <p02_magnet_carrier.scad>;

H_tot  = 95;          // housing height
floor_t= 6;
blk_z  = H_tot - blk_H + 2;   // block stands 2 mm proud of housing top
gap    = 2.5;

module thermomag_housing() {
    bx = (sbs_L - blk_L)/2;  by = (sbs_W - blk_W)/2;
    difference() {
        rcube([sbs_L, sbs_W, H_tot], 4);
        // block pocket (with insulating air gap)
        translate([bx-gap, by-gap, blk_z]) cube([blk_L+2*gap, blk_W+2*gap, H_tot]);
        // magnet-carrier cavity
        translate([(sbs_L-116)/2, sbs_W/2-15, floor_t]) cube([116, 30, blk_z-floor_t+0.01]);
        // NEMA17 face + lead-screw pass-through in floor (centred under block)
        translate([sbs_L/2, sbs_W/2, -1]) nema17_face(floor_t+2);
        // 6 mm guide-rod sockets in floor
        for (s=[-1,1]) translate([sbs_L/2 + s*48, sbs_W/2, 2]) cylinder(d=6.15, h=floor_t);
        // wiring channel (heater, NTC, fuse) to rear
        translate([bx+2, sbs_W-10, blk_z-8]) cube([14, 11, 9]);
        // front window to read tube labels
        translate([sbs_L/2-30, -1, H_tot-14]) cube([60, 6, 10]);
        // tube-lid relief slots (Safe-Lock lids hinge to the back)
        for (i=[0:n_samples-1]) translate([bx + tube_x(i) - 6, by+blk_W, H_tot-6]) cube([12, 30, 7]);
        // SBS skirt registration chamfer at bottom
        translate([-1,-1,-1]) difference(){ cube([sbs_L+2, sbs_W+2, 3]); translate([2,2,-1]) cube([sbs_L-2, sbs_W-2, 5]);}
    }
    // block standoffs (M3 through) — print separately in PEEK or GF-nylon ideally
    for (x=[5, blk_L-5], y=[8, 22])
        translate([bx+x, by+y, blk_z-4]) difference(){ cylinder(d=7, h=4); m3_hole(5);}
    // standoff support ribs
    for (x=[bx-gap-0.01, bx+blk_L-10+gap])
        translate([x, by-gap, blk_z-8]) cube([10, blk_W+2*gap, 4]);
}
thermomag_housing();
