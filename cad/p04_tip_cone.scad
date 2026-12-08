// P04  Tip cone — print on SLA (Tough/Rigid resin, 50 um) or turn in POM/PEEK.
// Universal 1000 uL tip seal geometry is BRAND-SPECIFIC: print 3 variants with
// cone_top_d +/-0.1 mm and pick the one with reliable seal + clean strip.
// Seal test: aspirate 1000 uL water, hold 60 s, no drip; pressure decay < 50 Pa/10 s.
include <params.scad>;

module tip_cone(dtop=cone_top_d) {
    difference() {
        union() {
            cylinder(d1=cone_tip_d, d2=dtop, h=cone_len);              // sealing taper
            translate([0,0,cone_len]) cylinder(d=dtop+0.6, h=1.5);     // shoulder / tip stop
            translate([0,0,cone_len+1.5]) cylinder(d=8, h=10);         // shank
            translate([0,0,cone_len+11.5]) cylinder(d=4, h=6);         // M4 thread stub (die-cut) into P03d
        }
        translate([0,0,-1]) cylinder(d=1.4, h=40);                     // air channel
        translate([0,0,cone_len+14]) cylinder(d=1.9, h=10);            // 1/16" OD PTFE tubing socket
    }
}
for (i=[0:2]) translate([i*14, 0, 0]) tip_cone(cone_top_d - 0.1 + i*0.1);
